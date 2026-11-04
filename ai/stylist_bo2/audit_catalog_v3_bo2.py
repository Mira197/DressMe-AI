"""BO2 — Phase 5.1: Deterministic 1,000-Garment Metadata Auditor.

Performs Stage A of the two-stage validation pipeline:
  1. Audits all 1,000 garments in 'dressme_garments_pilot_v3_bo2'.
  2. Detects color defaults, suspicious black assignments, and title-color discrepancies.
  3. Detects children/infant/teen garments via keywords, brands, and size indicators.
  4. Identifies season over-generalization (generic 'All season' on specific garments).
  5. Identifies occasion flatness (100% hardcoded 'Casual' usage).
  6. Exports structured audit manifest ready for Qwen2.5-VL Colab analysis.
"""

import sys
import json
import re
from pathlib import Path
from collections import Counter
from datetime import datetime, timezone
from typing import Any, Dict, List, Set, Tuple

# Ensure project root is in sys.path
sys.path.insert(0, str(Path(__file__).resolve().parent.parent.parent))

from dotenv import load_dotenv
load_dotenv(".env")
load_dotenv(".env.bo2")

from ai.rag.qdrant_client import qdrant_client
from ai.stylist_bo2.metadata_validator_bo2 import CANONICAL_COLORS

COLLECTION_V3 = "dressme_garments_pilot_v3_bo2"
OUTPUT_MANIFEST = Path("dataset_benchmark_bo2/pilot_v3_audit_manifest_bo2.json")
OUTPUT_REPORT = Path("catalog_v3_metadata_audit_bo2.md")

# Strict children keywords in name, article_type, or demographic
CHILD_KEYWORDS = [
    r"\bkids?\b", r"\bchildren\b", r"\bbaby\b", r"\bgirls?\b", r"\bboys?\b",
    r"\btoddler\b", r"\byrs\b", r"\byears?\b", r"\bjunior\b", r"\bteen\b",
    r"\bpre-school\b", r"\blittle kid\b", r"\bbig kid\b", r"\binfant\b",
    r"\b12-24m\b", r"\b2t-4t\b", r"\bsize \d+ - \d+ years\b", r"\byouth\b"
]

# Dedicated children/youth fashion brands
CHILD_BRANDS = {
    "molo", "mini rodini", "janie and jack", "patachou", "kissy kissy",
    "deux par deux", "appaman", "iscream"
}

# Color keywords to detect discrepancies against 'Black' default
COLOR_LEXICON = {
    "beige": "Beige", "camel": "Beige", "ecru": "Beige", "cream": "Cream",
    "ivory": "Cream", "taupe": "Taupe", "nude": "Nude", "mauve": "Mauve",
    "blush": "Pink", "sand": "Sand", "tan": "Tan", "brown": "Brown",
    "chocolate": "Brown", "rust": "Rust", "terracotta": "Rust", "khaki": "Khaki",
    "olive": "Olive Green", "white": "White", "grey": "Grey", "gray": "Grey",
    "pink": "Pink", "red": "Red", "blue": "Blue", "green": "Green",
    "yellow": "Yellow", "orange": "Orange", "purple": "Purple", "lilac": "Purple",
    "lavender": "Purple", "navy": "Navy Blue", "sage": "Olive Green", "teal": "Teal",
    "gold": "Gold", "silver": "Silver", "coral": "Coral", "black": "Black",
    "multi": "Multi", "charcoal": "Charcoal Grey", "burgundy": "Burgundy",
    "maroon": "Maroon", "wine": "Burgundy"
}


def audit_catalog_v3() -> Dict[str, Any]:
    """Execute complete deterministic audit of all 1,000 Pilot V3 records."""
    print("Fetching all points from Qdrant collection:", COLLECTION_V3)
    all_records = []
    offset = None
    while True:
        records, next_offset = qdrant_client.scroll(
            collection_name=COLLECTION_V3,
            offset=offset,
            limit=250,
            with_payload=True,
            with_vectors=False,
        )
        all_records.extend(records)
        if next_offset is None or not records:
            break
        offset = next_offset

    total_count = len(all_records)
    print(f"Total garments retrieved: {total_count}")
    assert total_count == 1000, f"Expected 1000 garments, found {total_count}"

    # Audit containers
    audited_manifest: List[Dict[str, Any]] = []
    children_items: List[Dict[str, Any]] = []
    color_inconsistencies: List[Dict[str, Any]] = []
    defaulted_black_items: List[Dict[str, Any]] = []
    season_overgeneralized: List[Dict[str, Any]] = []
    occasion_casual_only: List[Dict[str, Any]] = []

    color_counts_before = Counter()
    dataset_counts = Counter()
    gender_counts_before = Counter()
    season_counts_before = Counter()
    category_counts = Counter()

    for rec in all_records:
        gid = rec.id
        p = rec.payload or {}
        name = str(p.get("name", "")).strip()
        brand = str(p.get("brand", "")).strip().lower()
        color = str(p.get("color", "Unknown")).strip()
        category = str(p.get("category", "")).strip().lower()
        article_type = str(p.get("article_type", "")).strip().lower()
        gender = str(p.get("gender", "")).strip()
        season = str(p.get("season", "")).strip()
        seasons = p.get("seasons", [])
        usage = str(p.get("usage", "")).strip()
        occasions = p.get("occasions", [])
        source_dataset = str(p.get("source_dataset", "")).strip().lower()
        original_id = p.get("original_id")
        image_url = str(p.get("image_url", "")).strip()

        color_counts_before[color] += 1
        dataset_counts[source_dataset] += 1
        gender_counts_before[gender] += 1
        season_counts_before[season] += 1
        category_counts[category] += 1

        name_lower = name.lower()

        # 1. Detect Children Garments
        is_child = False
        child_reason = []
        for pat in CHILD_KEYWORDS:
            if re.search(pat, name_lower):
                is_child = True
                child_reason.append(f"matched_keyword:{pat}")
        if brand in CHILD_BRANDS:
            is_child = True
            child_reason.append(f"children_brand:{brand}")

        # 2. Detect Color Inconsistencies & Default Fallbacks
        color_status = "verified"
        detected_title_colors = []
        for word, canonical in COLOR_LEXICON.items():
            if re.search(r"\b" + re.escape(word) + r"\b", name_lower):
                if canonical not in detected_title_colors:
                    detected_title_colors.append(canonical)

        if color == "Black":
            if "black" in name_lower:
                color_status = "black_confirmed_in_title"
            elif detected_title_colors:
                # Name says e.g. 'desert taupe' or 'mauve' but color was labeled Black!
                color_status = "inconsistent_with_title"
                color_inconsistencies.append({
                    "garment_id": gid,
                    "name": name,
                    "assigned_color": color,
                    "title_detected_colors": detected_title_colors,
                    "image_url": image_url,
                })
            else:
                # No color information in title; purely defaulted by extract_color_from_text fallback
                color_status = "defaulted_black"
                defaulted_black_items.append({
                    "garment_id": gid,
                    "name": name,
                    "source_dataset": source_dataset,
                    "category": category,
                    "image_url": image_url,
                })

        # 3. Detect Season Overgeneralization
        # Heavy outerwear / wool / velvet marked as "All season"
        is_season_doubtful = False
        if season == "All season":
            if any(w in name_lower or w in article_type for w in ("wool", "coat", "parka", "puffer", "cashmere", "fleece", "heavy knit")):
                is_season_doubtful = True
                season_overgeneralized.append({
                    "garment_id": gid,
                    "name": name,
                    "category": category,
                    "current_season": season,
                    "suspected_season": "Fall/Winter",
                })
            elif any(w in name_lower or w in article_type for w in ("linen", "sandals", "bikini", "swim", "shorts", "straw", "tank top")):
                is_season_doubtful = True
                season_overgeneralized.append({
                    "garment_id": gid,
                    "name": name,
                    "category": category,
                    "current_season": season,
                    "suspected_season": "Spring/Summer",
                })

        # 4. Occasion Suitability Assessment
        # E.g. basic t-shirts currently getting Formal/Work/Evening or evening pieces getting only Casual
        suspected_occasions = set()
        if any(w in name_lower or w in article_type for w in ("suit", "blazer", "trousers", "oxford", "tailored")):
            suspected_occasions.update(["Work", "Formal"])
        if any(w in name_lower or w in article_type for w in ("silk", "satin", "clutch", "evening", "cocktail", "velvet", "wedge", "heel", "blazer")):
            suspected_occasions.update(["Evening", "Formal"])
        if any(w in name_lower or w in article_type for w in ("t-shirt", "tshirt", "sweatshirt", "hoodie", "jeans", "shorts", "jogger", "track pants")):
            suspected_occasions.update(["Casual", "University"])
        if not suspected_occasions:
            suspected_occasions.update(["Casual"])

        # Visual Audit Priority Score (0 to 3)
        priority = 1
        if is_child:
            priority = 3  # Must filter out children garments immediately
        elif color_status in ("inconsistent_with_title", "defaulted_black"):
            priority = 3  # Needs visual verification to determine true color
        elif is_season_doubtful:
            priority = 2

        entry = {
            "garment_id": gid,
            "name": name,
            "category": category,
            "article_type": article_type,
            "brand": p.get("brand", ""),
            "color": color,
            "colors": p.get("colors", [color]),
            "gender": gender,
            "season": season,
            "seasons": seasons,
            "usage": usage,
            "occasions": occasions,
            "source_dataset": source_dataset,
            "original_id": original_id,
            "image_url": image_url,
            "audit": {
                "is_child": is_child,
                "child_reasons": child_reason,
                "color_status": color_status,
                "title_detected_colors": detected_title_colors,
                "is_season_doubtful": is_season_doubtful,
                "suggested_occasions": sorted(list(suspected_occasions)),
                "visual_audit_priority": priority,
            }
        }
        audited_manifest.append(entry)
        if is_child:
            children_items.append(entry)

    # Save audited manifest to JSON
    OUTPUT_MANIFEST.parent.mkdir(parents=True, exist_ok=True)
    with open(OUTPUT_MANIFEST, "w", encoding="utf-8") as f:
        json.dump(audited_manifest, f, indent=2, ensure_ascii=False)
    print(f"Saved audit manifest of 1,000 garments to: {OUTPUT_MANIFEST}")

    # Compile Summary
    summary = {
        "total_audited": total_count,
        "source_breakdown": dict(dataset_counts),
        "category_breakdown": dict(category_counts),
        "color_counts_current": dict(color_counts_before.most_common(15)),
        "black_total": color_counts_before.get("Black", 0),
        "black_percent": round(color_counts_before.get("Black", 0) / total_count * 100, 2),
        "children_garments_detected": len(children_items),
        "color_inconsistencies_detected": len(color_inconsistencies),
        "defaulted_black_unverified": len(defaulted_black_items),
        "season_overgeneralized": len(season_overgeneralized),
        "priority_3_visual_audit_needed": sum(1 for e in audited_manifest if e["audit"]["visual_audit_priority"] == 3),
    }

    print("\n=== AUDIT SUMMARY ===")
    for k, v in summary.items():
        print(f"  {k}: {v}")

    return {
        "summary": summary,
        "manifest": audited_manifest,
        "children": children_items,
        "color_inconsistencies": color_inconsistencies,
        "defaulted_black": defaulted_black_items,
    }


if __name__ == "__main__":
    audit_catalog_v3()

