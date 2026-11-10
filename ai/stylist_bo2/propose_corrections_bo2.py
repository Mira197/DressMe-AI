"""BO2 — Phase 5.1: Deterministic Metadata Corrections Proposer.

Reads the audit manifest (pilot_v3_audit_manifest_bo2.json) and proposes
rule-based corrections WITHOUT touching Qdrant.

Corrections proposed:
  1. Color: 5 items whose stored color contradicts the garment title.
  2. Age group: 39 children items → flag age_group="Children", exclude from adult recs.
  3. Season: 30 items with doubtful "All season" → propose more specific season.
  4. Usage: ALL 1,000 items → re-infer from article_type (overrides hardcoded "Casual").
  5. Occasions: ALL 1,000 items → re-run improved infer_occasions_and_styles_bo2().

Output: dataset_benchmark_bo2/pilot_v3_proposed_corrections_bo2.json
Each entry: {garment_id, field, old_value, new_value, confidence, method, name, source_dataset}

DRY RUN ONLY — does not write to Qdrant.
"""

import sys
import json
import re
from pathlib import Path
from datetime import datetime, timezone
from typing import Any, Dict, List, Tuple

sys.path.insert(0, str(Path(__file__).resolve().parent.parent.parent))

from dotenv import load_dotenv
load_dotenv(".env")
load_dotenv(".env.bo2")

from ai.stylist_bo2.metadata_validator_bo2 import (
    infer_occasions_and_styles_bo2,
    normalize_season_bo2,
    CANONICAL_COLORS,
)

MANIFEST_PATH = Path("dataset_benchmark_bo2/pilot_v3_audit_manifest_bo2.json")
OUTPUT_PATH = Path("dataset_benchmark_bo2/pilot_v3_proposed_corrections_bo2.json")

# Article-type → inferred usage mapping (overrides hardcoded "Casual")
ARTICLE_USAGE_MAP: Dict[str, str] = {
    # Work / Formal
    "blazer": "Work",
    "suit": "Work",
    "dress pants": "Work",
    "trousers": "Work",
    "dress shirt": "Work",
    "blouse": "Work",
    "tie": "Formal",
    "oxford": "Work",
    "loafers": "Work",
    "heels": "Work",
    "wedge": "Work",
    # Casual / University
    "t-shirt": "Casual",
    "tshirt": "Casual",
    "tank top": "Casual",
    "crop top": "Casual",
    "hoodie": "Casual",
    "sweatshirt": "Casual",
    "sweater": "University",
    "cardigan": "University",
    "jeans": "Casual",
    "shorts": "Casual",
    "jogger": "Casual",
    "sweatpants": "Casual",
    "track pants": "Casual",
    "sneakers": "Casual",
    "boots": "University",
    "jacket": "University",
    "coat": "University",
    # Evening / Party
    "evening dress": "Evening",
    "cocktail dress": "Evening",
    "clutch": "Evening",
    "silk top": "Evening",
}

# Keyword → season for "All season" correction
SEASON_ARTICLE_MAP: Dict[str, str] = {
    # Heavy winter → Winter
    "puffer": "Winter",
    "parka": "Winter",
    "down jacket": "Winter",
    "ski": "Winter",
    "snowsuit": "Winter",
    "fleece": "Fall/Winter",
    "wool coat": "Winter",
    "heavy coat": "Winter",
    # Summer
    "bikini": "Summer",
    "swimsuit": "Summer",
    "swim shorts": "Summer",
    "sundress": "Summer",
    "linen short": "Summer",
    "shorts": "Summer",
    # Spring/Summer
    "linen": "Spring/Summer",
    "cotton dress": "Spring/Summer",
    "lightweight": "Spring/Summer",
}


def infer_usage_from_article(article_type: str, name: str) -> Tuple[str, str]:
    """Infer usage from article_type and name with strict precedence.
    
    Casual staples (joggers, sweatpants, t-shirts, hoodies, track pants) ALWAYS
    take precedence over generic article types like 'trousers', preventing casual
    items from being misclassified as Work or Formal.
    """
    text = f"{article_type} {name}".lower()

    # 1. Casual staples take precedence over everything else
    casual_staple_patterns = [
        r"\b(jogger|joggers|sweatpants|track pants|track-pants|fleece pants)\b",
        r"\b(hoodie|hoodies|sweatshirt|sweatshirts)\b",
        r"\b(t-shirt|t-shirts|tshirt|tshirts|tee|tees|tank top|tank tops|crop top)\b",
        r"\b(shorts|bermudas|boardshorts|swim shorts|swimwear|bikini)\b",
        r"\b(flip flops|slides|slippers|sandals)\b",
    ]
    if any(re.search(pat, text) for pat in casual_staple_patterns):
        if any(re.search(r"\b" + re.escape(w) + r"\b", text) for w in ("fitness", "gym", "running", "workout", "active", "swim")):
            return "Sports", "rule_based"
        return "Casual", "rule_based"

    # 2. Sports / Active
    if any(re.search(r"\b" + re.escape(w) + r"\b", text) for w in ("fitness", "running", "active", "trainer", "gym", "swim")):
        return "Sports", "rule_based"

    # 3. Evening / Formal gowns
    for kw in ("evening dress", "cocktail dress", "clutch", "silk top", "gown", "heels", "wedge"):
        if re.search(r"\b" + re.escape(kw) + r"\b", text):
            return "Evening", "rule_based"

    # 4. Formal (standalone 'tie' only, NOT 'tie-dye')
    if re.search(r"\btie\b", text) and "tie-dye" not in text:
        return "Formal", "rule_based"

    # 5. Work / Tailored
    for kw in ("blazer", "suit", "dress pants", "dress trousers", "dress shirt", "blouse", "oxford", "loafers"):
        if re.search(r"\b" + re.escape(kw) + r"\b", text):
            return "Work", "rule_based"

    if re.search(r"\btrousers\b", text):
        return "Work", "rule_based"

    # 6. University / Everyday knitwear & jackets
    for kw in ("sweater", "cardigan", "jeans", "denim", "jacket", "coat"):
        if re.search(r"\b" + re.escape(kw) + r"\b", text):
            return "University", "rule_based"

    return "Casual", "default"


def infer_season_from_article(article_type: str, name: str, current_season: str) -> Tuple[str, str]:
    """Propose a more specific season for doubtful 'All season' items."""
    if current_season != "All season":
        return current_season, "unchanged"
    text = f"{article_type} {name}".lower()
    for kw, season in SEASON_ARTICLE_MAP.items():
        if kw in text:
            return season, "rule_based"
    return current_season, "unchanged"


def propose_corrections() -> List[Dict[str, Any]]:
    """Generate all deterministic correction proposals from the audit manifest."""
    if not MANIFEST_PATH.exists():
        raise FileNotFoundError(f"Audit manifest not found: {MANIFEST_PATH}")

    with open(MANIFEST_PATH, encoding="utf-8") as f:
        manifest = json.load(f)

    corrections: List[Dict[str, Any]] = []
    stats = {
        "color_title_fix": 0,
        "age_group_children": 0,
        "season_fix": 0,
        "usage_fix": 0,
        "occasions_fix": 0,
    }

    for garment in manifest:
        gid = garment["garment_id"]
        name = garment.get("name", "")
        source = garment.get("source_dataset", "")
        audit = garment.get("audit", {})

        def make_correction(field, old_val, new_val, confidence, method):
            return {
                "garment_id": gid,
                "name": name,
                "source_dataset": source,
                "field": field,
                "old_value": old_val,
                "new_value": new_val,
                "confidence": confidence,
                "method": method,
                "proposed_at": datetime.now(timezone.utc).isoformat(),
            }

        # ── 1. COLOR: Title-detected mismatch (5 items) ───────────────────────
        color_status = audit.get("color_status", "")
        title_colors = audit.get("title_detected_colors", [])
        if color_status == "inconsistent_with_title" and title_colors:
            new_color = title_colors[0]
            corrections.append(make_correction(
                field="color",
                old_val=garment["color"],
                new_val=new_color,
                confidence="high",
                method="title_keyword_extraction",
            ))
            # Also update colors list
            corrections.append(make_correction(
                field="colors",
                old_val=garment.get("colors", ["Black"]),
                new_val=[new_color],
                confidence="high",
                method="title_keyword_extraction",
            ))
            stats["color_title_fix"] += 1

        # ── 2. AGE GROUP: Children items (39 items) ────────────────────────────
        if audit.get("is_child", False):
            old_age = garment.get("age_group", "Adult")
            if old_age != "Children":
                corrections.append(make_correction(
                    field="age_group",
                    old_val=old_age,
                    new_val="Children",
                    confidence="high",
                    method="child_keyword_or_brand_detection",
                ))
                stats["age_group_children"] += 1

        # ── 3. SEASON: Doubtful "All season" (30 items) ───────────────────────
        if audit.get("is_season_doubtful", False):
            article_type = garment.get("article_type", "")
            current_season = garment.get("season", "All season")
            new_season, method = infer_season_from_article(article_type, name, current_season)
            if new_season != current_season and method == "rule_based":
                _, new_seasons = normalize_season_bo2(new_season)
                corrections.append(make_correction(
                    field="season",
                    old_val=current_season,
                    new_val=new_season,
                    confidence="medium",
                    method="article_type_season_rule",
                ))
                corrections.append(make_correction(
                    field="seasons",
                    old_val=garment.get("seasons", []),
                    new_val=new_seasons,
                    confidence="medium",
                    method="article_type_season_rule",
                ))
                stats["season_fix"] += 1

        # ── 4. USAGE: Re-infer for all 1,000 items (all were "Casual") ─────────
        article_type = garment.get("article_type", "")
        current_usage = garment.get("usage", "Casual")
        new_usage, usage_method = infer_usage_from_article(article_type, name)
        if new_usage != current_usage:
            corrections.append(make_correction(
                field="usage",
                old_val=current_usage,
                new_val=new_usage,
                confidence="medium",
                method=usage_method,
            ))
            stats["usage_fix"] += 1

        # ── 5. OCCASIONS: Re-run improved inference for all 1,000 ─────────────
        category = garment.get("category", "")
        effective_usage = new_usage if new_usage != current_usage else current_usage
        new_occasions, new_styles = infer_occasions_and_styles_bo2(
            category, article_type, effective_usage, name
        )
        old_occasions = garment.get("occasions", [])
        if sorted(new_occasions) != sorted(old_occasions):
            corrections.append(make_correction(
                field="occasions",
                old_val=old_occasions,
                new_val=new_occasions,
                confidence="medium",
                method="improved_occasion_inference",
            ))
            corrections.append(make_correction(
                field="style_tags",
                old_val=garment.get("style_tags", []),
                new_val=new_styles,
                confidence="medium",
                method="improved_style_inference",
            ))
            stats["occasions_fix"] += 1

    return corrections, stats


def main():
    print("=" * 60)
    print("BO2 Phase 5.1 — Propose Metadata Corrections (DRY RUN)")
    print("=" * 60)

    corrections, stats = propose_corrections()

    # Save JSON
    OUTPUT_PATH.parent.mkdir(parents=True, exist_ok=True)
    with open(OUTPUT_PATH, "w", encoding="utf-8") as f:
        json.dump(corrections, f, indent=2, ensure_ascii=False)

    print(f"\n[OK] Wrote {len(corrections)} correction entries to:")
    print(f"   {OUTPUT_PATH}")
    print("\n-- Summary by category ----------------------------------------------")
    print(f"  Color (title mismatch):  {stats['color_title_fix']} garments")
    print(f"  Age group (Children):    {stats['age_group_children']} garments")
    print(f"  Season re-inference:     {stats['season_fix']} garments")
    print(f"  Usage re-inference:      {stats['usage_fix']} garments")
    print(f"  Occasions re-inference:  {stats['occasions_fix']} garments")
    print()
    print("[DRY RUN] No Qdrant records were modified.")
    print("    Run apply_corrections_bo2.py --apply after reviewing corrections.")


if __name__ == "__main__":
    main()
