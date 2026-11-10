"""
BO2 Phase 5.1 — Apply Qwen Visual Corrections to dressme_garments_pilot_v3_bo2

Sources:
  - dataset_benchmark_bo2/pilot_v3_qwen_predictions_bo2.json  (primary)

Fields updated per garment (payload-only, no vector changes):
  - color               : canonical dominant color (Qwen canonical_color)
  - colors              : [dominant] + secondary_colors, deduplicated, normalized
  - pattern             : NEW field — normalized pattern label
  - article_type        : normalized to existing taxonomy (lowercase, singular)
  - category            : corrected if Qwen mapping is confident and valid
  - is_clearly_children_garment : NEW boolean field
  - age_group           : set to 'Children' when is_clearly_children_garment=True
  - metadata_provenance : updated to 'qwen_visual_audit'
  - updated_at          : ISO timestamp

Safety:
  - Never overwrites with null, empty, or unmappable values
  - Skips any garment not found in V3 (should be 0)
  - DRY RUN by default; use --apply to write to Qdrant
  - Idempotent: safe to re-run

Usage:
  python ai/stylist_bo2/apply_qwen_corrections_bo2.py            # dry run
  python ai/stylist_bo2/apply_qwen_corrections_bo2.py --apply    # write to Qdrant
"""

import argparse
import json
import logging
import os
import re
import sys
from collections import Counter
from datetime import datetime, timezone
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from dotenv import load_dotenv
load_dotenv(".env.bo2")
load_dotenv(".env")

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(message)s",
    handlers=[logging.StreamHandler(sys.stdout)],
)
log = logging.getLogger(__name__)

# ---------------------------------------------------------------------------
# Constants
# ---------------------------------------------------------------------------

COLLECTION = "dressme_garments_pilot_v3_bo2"
PREDICTIONS_PATH = "dataset_benchmark_bo2/pilot_v3_qwen_predictions_bo2.json"
LOG_PATH = "dataset_benchmark_bo2/apply_qwen_corrections_log_bo2.jsonl"

# Valid V3 categories (lowercase, as stored and filtered by retrieval_bo2.py)
VALID_CATEGORIES = {"tops", "bottoms", "outerwear", "accessories", "footwear"}

# --- Category mapping for Qwen values ---
CATEGORY_MAP = {
    # Exact Qwen values (after lower)
    "tops": "tops",
    "bottoms": "bottoms",
    "outerwear": "outerwear",
    "accessories": "accessories",
    "footwear": "footwear",
    # Edge cases from Qwen
    "bikini": "accessories",   # swimwear → accessories (no swimwear category)
    "travel": "accessories",   # luggage/bags → accessories
    "dresses": "tops",         # dresses map to tops (closest V3 category)
    "dress": "tops",
    "swimwear": "accessories",
    "bags": "accessories",
    "luggage": "accessories",
}

# --- Pattern normalization (title-case canonical forms) ---
PATTERN_NORM = {
    "solid": "Solid",
    "graphic": "Graphic",
    "textured": "Textured",
    "striped": "Striped",
    "floral": "Floral",
    "plaid": "Plaid",
    "animal print": "Animal Print",
    "animal_print": "Animal Print",
    "quilted": "Quilted",
    "studded": "Studded",
    "checkerboard": "Checkerboard",
    "sequined": "Sequined",
    "sequins": "Sequined",
    "floral lace": "Floral Lace",
    "paisley": "Paisley",
    "tie-dye": "Tie-Dye",
    "geometric": "Geometric",
    "panelled": "Panelled",
    "embroidered": "Embroidered",
    "stud": "Studded",
    "ripped": "Ripped",
    "grained": "Textured",
    "check-print": "Plaid",
    "houndstooth": "Houndstooth",
    "shirred": "Textured",
}

# --- Article type normalization ---
# Map Qwen PascalCase/mixed → lowercase singular (consistent with existing taxonomy)
ARTICLE_TYPE_NORM = {
    # Tops
    "t-shirt": "t-shirt",
    "tshirt": "t-shirt",
    "top": "top",
    "tops": "top",
    "tank top": "tank top",
    "crop top": "crop top",
    "blouse": "blouse",
    "shirt": "shirt",
    "shirts": "shirt",
    "hoodie": "hoodie",
    "sweatshirt": "sweatshirt",
    "sweater": "sweater",
    "sweaters": "sweater",
    "cardigan": "cardigan",
    "vest": "vest",
    "polo": "polo",
    "polo shirt": "polo shirt",
    # Bottoms
    "trousers": "trousers",
    "jeans": "jeans",
    "shorts": "shorts",
    "skirt": "skirt",
    "leggings": "leggings",
    "joggers": "track pants",
    "jogger": "track pants",
    "track pants": "track pants",
    "sweatpants": "track pants",
    "bikini bottoms": "shorts",  # map to shorts within bottoms
    "swim trunks": "shorts",
    # Outerwear
    "jacket": "jacket",
    "jackets": "jacket",
    "coat": "coat",
    "coats": "coat",
    "blazer": "blazer",
    "blazers": "blazer",
    "parka": "parka",
    "denim jacket": "jacket",
    "raincoat": "coat",
    "windbreaker": "jacket",
    "gilet": "vest",
    # Footwear
    "heels": "heels",
    "wedge": "wedge",
    "boots": "boots",
    "sandals": "sandals",
    "flats": "flats",
    "formal shoes": "formal shoes",
    "sneakers": "sneakers",
    "loafers": "loafers",
    # More specific outerwear
    "biker jacket": "biker jacket",
    "bomber jacket": "bomber jacket",
    "puffer coat": "puffer coat",
    "duster coat": "duster coat",
    "anorak": "anorak",
    "raincoat": "coat",
    "windbreaker": "jacket",
    "hood jacket": "jacket",
    "gilet": "vest",
    "waistcoat": "vest",
    "kimono": "jacket",
    # Swimwear / bottoms
    "bikini top": "bikini top",
    "bikini bottoms": "bikini bottoms",
    "swim shorts": "shorts",
    "tights": "leggings",
    "bra top": "crop top",
    "bralette top": "crop top",
    "cropped top": "crop top",
    # More tops
    "wedge heels": "wedge",
    "wedge heel": "wedge",
    "jumper": "sweater",
    "pants": "trousers",
    "mini skirt": "skirt",
    "mini dress": "dress",
    "maxi dress": "dress",
    "wrap dress": "dress",
    "midi dress": "dress",
    "dress shirt": "shirt",
    "polo shirt": "polo shirt",
    "button-up shirt": "shirt",
    "short-sleeved polo shirt": "polo shirt",
    "cotton polo shirt": "polo shirt",
    "hooded cotton cardigan": "cardigan",
    "sweatshirt dress": "dress",
    "tracksuit": "tracksuit",
    # More bags
    "belt bag": "bag",
    "satchel bag": "bag",
    "crossbody bag": "shoulder bag",
    "travel tote": "tote bag",
    "makeup bag": "pouch",
    "wash bag": "pouch",
    "laptop case": "bag",
    # Misc accessories
    "slipper socks": "socks",
    # Accessories/bags
    "bag": "bag",
    "shoulder bag": "shoulder bag",
    "tote bag": "tote bag",
    "handbag": "handbag",
    "handbags": "handbag",
    "backpack": "backpack",
    "clutch": "clutch",
    "clutch bag": "clutch",
    "pouch": "pouch",
    "wallet": "wallet",
    "belt": "belt",
    "scarf": "scarf",
    "hat": "hat",
    "cap": "cap",
    "sunglasses": "sunglasses",
    "jewellery": "jewellery",
    "watches": "watches",
}

# --- Color normalization for secondary colors ---
def normalize_color(c: str) -> str:
    """Normalize a color string: strip, title-case, fix known issues."""
    if not c:
        return ""
    c = c.strip()
    # Fix case inconsistencies from Qwen
    fixes = {
        "black": "Black",
        "white": "White",
        "navy blue": "Navy Blue",
        "light blue": "Light Blue",
        "light gray": "Light Gray",
        "olive green": "Olive Green",
        "mint green": "Mint Green",
        "lime green": "Lime Green",
    }
    lower = c.lower()
    if lower in fixes:
        return fixes[lower]
    return c.title() if c[0].islower() else c


def normalize_pattern(raw: str) -> str:
    """Return canonical pattern label, or the title-cased raw if unknown."""
    if not raw:
        return ""
    key = raw.strip().lower()
    return PATTERN_NORM.get(key, raw.strip().title())


def normalize_article_type(raw: str) -> str:
    """Return lowercase singular article type, or best-effort lowercase."""
    if not raw:
        return ""
    key = raw.strip().lower()
    return ARTICLE_TYPE_NORM.get(key, key)


def normalize_category(raw: str) -> str:
    """Map Qwen category to valid V3 category (lowercase), or '' if unmappable."""
    if not raw:
        return ""
    key = raw.strip().lower()
    return CATEGORY_MAP.get(key, "")


def build_colors_list(dominant: str, secondary: list) -> list:
    """Deduplicated [dominant] + secondary, all normalized, max 5."""
    seen = set()
    result = []
    for c in [dominant] + (secondary or []):
        nc = normalize_color(c)
        if nc and nc not in seen:
            seen.add(nc)
            result.append(nc)
    return result[:5]


def compute_patch(garment_id: int, qp: dict, existing: dict) -> dict:
    """
    Compute the payload patch dict for one garment.
    Returns {} if no meaningful changes are needed.
    Rules:
      - Never overwrite with None/empty
      - category: only update when confident mapping exists AND differs
      - article_type: normalize; keep existing if Qwen is empty/unmappable
      - age_group: set to 'Children' only when is_clearly_children_garment is True;
                   do NOT demote existing Children back to Adult
    """
    patch = {}

    # 1. color (string)
    new_color = normalize_color(qp.get("canonical_color") or qp.get("dominant_color") or "")
    if new_color and new_color != existing.get("color", ""):
        patch["color"] = new_color

    # 2. colors (list)
    new_colors = build_colors_list(
        new_color or existing.get("color", ""),
        qp.get("secondary_colors") or []
    )
    if new_colors and new_colors != existing.get("colors", []):
        patch["colors"] = new_colors

    # 3. pattern (new field — always set if non-empty)
    new_pattern = normalize_pattern(qp.get("pattern") or "")
    if new_pattern:
        # Only update if different from existing (or new field)
        if new_pattern != existing.get("pattern", ""):
            patch["pattern"] = new_pattern

    # 4. article_type (normalize, never blank out)
    raw_at = qp.get("article_type") or ""
    new_at = normalize_article_type(raw_at)
    if new_at and new_at != existing.get("article_type", ""):
        patch["article_type"] = new_at

    # 5. category (only update when confident and valid)
    raw_cat = qp.get("category") or ""
    new_cat = normalize_category(raw_cat)
    existing_cat = existing.get("category", "")
    if new_cat and new_cat in VALID_CATEGORIES and new_cat != existing_cat:
        patch["category"] = new_cat

    # 6. is_clearly_children_garment (new boolean field)
    icg = qp.get("is_clearly_children_garment")
    if icg is not None:
        icg_bool = bool(icg)
        if icg_bool != existing.get("is_clearly_children_garment", None):
            patch["is_clearly_children_garment"] = icg_bool

    # 7. age_group — only promote to Children, never demote
    existing_ag = existing.get("age_group")
    if qp.get("is_clearly_children_garment") is True:
        if existing_ag != "Children":
            patch["age_group"] = "Children"
    # Do NOT set age_group=Adults here — that may conflict with existing data

    # Provenance / timestamp
    if patch:
        patch["metadata_provenance"] = "qwen_visual_audit"
        patch["updated_at"] = datetime.now(timezone.utc).isoformat()

    return patch


# ---------------------------------------------------------------------------
# Main
# ---------------------------------------------------------------------------

def main():
    parser = argparse.ArgumentParser(description="Apply Qwen visual corrections to Qdrant V3")
    parser.add_argument("--apply", action="store_true", help="Write to Qdrant (default: dry run)")
    parser.add_argument("--batch-size", type=int, default=50, help="Points per batch update")
    args = parser.parse_args()

    dry_run = not args.apply

    if dry_run:
        log.info("=== DRY RUN — no Qdrant writes ===")
    else:
        log.info("=== LIVE RUN — writing to Qdrant Cloud ===")

    # Load predictions
    preds = json.loads(Path(PREDICTIONS_PATH).read_text(encoding="utf-8"))
    log.info(f"Loaded {len(preds)} Qwen predictions")

    # Connect to Qdrant
    from qdrant_client import QdrantClient
    from qdrant_client.models import PointIdsList, SetPayload

    QDRANT_URL = os.environ["QDRANT_URL"]
    QDRANT_API_KEY = os.environ["QDRANT_API_KEY"]
    client = QdrantClient(url=QDRANT_URL, api_key=QDRANT_API_KEY, timeout=60)

    # Fetch all existing payloads
    log.info("Fetching all V3 payloads from Qdrant...")
    all_payloads = {}
    offset = None
    while True:
        results, offset = client.scroll(
            COLLECTION, limit=250, offset=offset,
            with_payload=True, with_vectors=False
        )
        for p in results:
            all_payloads[int(p.id)] = p.payload
        if offset is None:
            break
    log.info(f"Fetched {len(all_payloads)} existing payloads")

    # --- Compute patches ---
    patches = {}       # garment_id -> patch dict
    skipped = []       # (garment_id, reason)
    missing = []       # IDs in predictions but not in V3

    cat_mapping_exceptions = []
    article_exceptions = []
    children_count = 0
    color_changed_count = 0
    no_change_count = 0

    for entry in preds:
        gid = int(entry["garment_id"])
        qp = entry.get("qwen_prediction") or {}
        status = entry.get("status", "?")

        if gid not in all_payloads:
            missing.append(gid)
            continue

        if status != "ok":
            skipped.append((gid, f"status={status}"))
            continue

        existing = all_payloads[gid]
        patch = compute_patch(gid, qp, existing)

        # Log category mapping exceptions
        raw_cat = (qp.get("category") or "").strip()
        mapped_cat = normalize_category(raw_cat)
        if raw_cat.lower() not in CATEGORY_MAP and raw_cat:
            cat_mapping_exceptions.append((gid, raw_cat))

        # Log article type exceptions (not in ARTICLE_TYPE_NORM)
        raw_at = (qp.get("article_type") or "").strip().lower()
        if raw_at and raw_at not in ARTICLE_TYPE_NORM:
            article_exceptions.append((gid, qp.get("article_type"), entry.get("name", "?")))

        if not patch:
            no_change_count += 1
            continue

        if "color" in patch:
            color_changed_count += 1
        if patch.get("age_group") == "Children":
            children_count += 1

        patches[gid] = patch

    # --- Summary before applying ---
    print("\n" + "="*60)
    print("BO2 Phase 5.1 — Qwen Correction Summary")
    print("="*60)
    print(f"Total predictions:        {len(preds)}")
    print(f"Missing from V3:          {len(missing)}")
    print(f"Skipped (non-ok status):  {len(skipped)}")
    print(f"No change needed:         {no_change_count}")
    print(f"Patches to apply:         {len(patches)}")
    print(f"  Color changes:          {color_changed_count}")
    print(f"  Children flag/age_group:{children_count}")

    # Field change breakdown
    field_counts = Counter()
    for patch in patches.values():
        for f in patch:
            if f not in ("metadata_provenance", "updated_at"):
                field_counts[f] += 1
    print(f"\nField change breakdown:")
    for f, n in sorted(field_counts.items()):
        print(f"  {f}: {n}")

    # Category mapping exceptions
    if cat_mapping_exceptions:
        print(f"\nCategory mapping exceptions ({len(cat_mapping_exceptions)}) [not in CATEGORY_MAP]:")
        for gid, raw in cat_mapping_exceptions[:20]:
            print(f"  ID={gid}: Qwen category={raw!r} -> SKIPPED (keeping existing)")

    # Article type exceptions (passed through as-is after lower)
    if article_exceptions:
        print(f"\nArticle type fallbacks ({len(article_exceptions)}) [not in ARTICLE_TYPE_NORM, lowercased]:")
        for gid, raw, name in article_exceptions[:30]:
            print(f"  ID={gid} ({name!r}): {raw!r} -> {(raw or '').strip().lower()!r}")

    if missing:
        print(f"\nMissing IDs: {missing}")

    # Sample patches
    print(f"\n--- Sample patches (first 5) ---")
    for gid, patch in list(patches.items())[:5]:
        existing = all_payloads[gid]
        name = existing.get("name", "?")
        print(f"\n  ID={gid} ({name!r})")
        for f, v in patch.items():
            if f in ("metadata_provenance", "updated_at"):
                continue
            old = existing.get(f, "<MISSING>")
            print(f"    {f}: {old!r} -> {v!r}")

    if dry_run:
        print(f"\n[DRY RUN] Would update {len(patches)} garments. Run with --apply to write.")
        return

    # --- Apply in batches ---
    print(f"\nApplying {len(patches)} patches in batches of {args.batch_size}...")
    ids_list = list(patches.keys())
    applied = 0
    errors = []

    for i in range(0, len(ids_list), args.batch_size):
        batch_ids = ids_list[i:i + args.batch_size]
        for gid in batch_ids:
            try:
                client.set_payload(
                    collection_name=COLLECTION,
                    payload=patches[gid],
                    points=[gid],
                    wait=True,
                )
                applied += 1
            except Exception as e:
                log.error(f"Error updating {gid}: {e}")
                errors.append({"garment_id": gid, "error": str(e)})
        log.info(f"  Batch {i//args.batch_size + 1}: applied {len(batch_ids)} patches (total {applied})")

    print(f"\nApplied: {applied}/{len(patches)}")
    print(f"Errors:  {len(errors)}")

    # Write log
    log_entries = []
    for gid, patch in patches.items():
        existing = all_payloads[gid]
        log_entries.append({
            "garment_id": gid,
            "name": existing.get("name", "?"),
            "source_dataset": existing.get("source_dataset", "?"),
            "patch": {k: v for k, v in patch.items()
                      if k not in ("metadata_provenance", "updated_at")},
            "status": "applied" if gid not in [e["garment_id"] for e in errors] else "error",
        })
    for entry in skipped:
        log_entries.append({"garment_id": entry[0], "status": "skipped", "reason": entry[1]})
    for entry in errors:
        log_entries.append({"garment_id": entry["garment_id"], "status": "error",
                            "error": entry["error"]})

    with open(LOG_PATH, "w", encoding="utf-8") as f:
        for entry in log_entries:
            f.write(json.dumps(entry, ensure_ascii=False) + "\n")
    log.info(f"Log written: {LOG_PATH} ({len(log_entries)} entries)")
    print(f"\nLog written to: {LOG_PATH}")


if __name__ == "__main__":
    main()
