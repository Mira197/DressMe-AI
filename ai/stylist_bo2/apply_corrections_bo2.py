"""BO2 — Phase 5.1: Safe Qdrant Payload Corrections Applicator.

Loads pilot_v3_proposed_corrections_bo2.json and applies or previews
metadata corrections to 'dressme_garments_pilot_v3_bo2'.

SAFETY RULES:
  - Runs in --dry-run mode by default (no Qdrant writes).
  - With --apply flag: writes ONLY the specified payload fields per point.
  - Verifies V3 still has 1,000 items before proceeding.
  - Preserves: garment_id, source_dataset, original_id, image_url, CLIP vectors.
  - Logs every change with timestamp.
  - Never deletes points or touches other collections.

Usage:
    python apply_corrections_bo2.py              # dry-run preview
    python apply_corrections_bo2.py --apply      # write to Qdrant
    python apply_corrections_bo2.py --apply --only-field color  # single field
"""

import sys
import json
import argparse
import logging
from pathlib import Path
from datetime import datetime, timezone
from collections import defaultdict
from typing import Any, Dict, List, Optional

sys.path.insert(0, str(Path(__file__).resolve().parent.parent.parent))

from dotenv import load_dotenv
load_dotenv(".env")
load_dotenv(".env.bo2")

from ai.rag.qdrant_client import qdrant_client

COLLECTION_V3 = "dressme_garments_pilot_v3_bo2"
CORRECTIONS_PATH = Path("dataset_benchmark_bo2/pilot_v3_proposed_corrections_bo2.json")
LOG_PATH = Path("dataset_benchmark_bo2/apply_corrections_log_bo2.jsonl")

# Fields that must NEVER be overwritten
PROTECTED_FIELDS = {
    "garment_id", "source_dataset", "original_id", "image_url",
    "content_hash", "phash", "dhash", "ingestion_version", "source_collection",
}

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(message)s",
)
logger = logging.getLogger("apply_corrections_bo2")


def verify_collection(expected_count: int = 1000) -> int:
    """Verify V3 collection integrity before any writes."""
    actual = qdrant_client.count(COLLECTION_V3).count
    if actual != expected_count:
        raise RuntimeError(
            f"V3 collection has {actual} points, expected {expected_count}. "
            "Aborting to prevent corruption."
        )
    logger.info("[OK] V3 collection verified: %d points (expected %d)", actual, expected_count)
    return actual


def load_corrections(input_path: Optional[Path] = None, only_field: Optional[str] = None) -> Dict[int, Dict[str, Any]]:
    """Load corrections JSON, grouped by garment_id.

    Returns dict: {garment_id: {field: new_value, ...}}
    """
    path = input_path or CORRECTIONS_PATH
    if not path.exists():
        raise FileNotFoundError(
            f"Corrections file not found: {path}\n"
            "Run propose_corrections_bo2.py or merge_corrections_bo2.py first."
        )

    with open(path, encoding="utf-8") as f:
        corrections_list = json.load(f)

    grouped: Dict[int, Dict[str, Any]] = defaultdict(dict)
    skipped_protected = 0
    skipped_field_filter = 0

    for entry in corrections_list:
        gid = entry["garment_id"]
        field = entry["field"]
        new_val = entry["new_value"]

        # Safety: never overwrite protected fields
        if field in PROTECTED_FIELDS:
            logger.warning("Skipping protected field '%s' for garment %s", field, gid)
            skipped_protected += 1
            continue

        # Field filter
        if only_field and field != only_field:
            skipped_field_filter += 1
            continue

        grouped[gid][field] = new_val

    logger.info(
        "Loaded corrections from '%s' for %d unique garments (%d entries total, "
        "%d protected skipped, %d field-filtered skipped)",
        path.name, len(grouped), len(corrections_list), skipped_protected, skipped_field_filter,
    )
    return dict(grouped)


def apply_corrections(dry_run: bool = True, input_path: Optional[Path] = None, only_field: Optional[str] = None) -> None:
    """Apply or preview metadata corrections."""
    mode_label = "DRY RUN" if dry_run else "LIVE APPLY"
    print(f"\n{'=' * 60}")
    print(f"BO2 Phase 5.1 - Apply Corrections ({mode_label})")
    print(f"{'=' * 60}")

    if not dry_run:
        # Hard safety check before any writes
        verify_collection(expected_count=1000)

    corrections = load_corrections(input_path=input_path, only_field=only_field)
    total_garments = len(corrections)
    total_field_changes = sum(len(fields) for fields in corrections.values())

    print(f"\nCorrections to apply: {total_garments} garments, {total_field_changes} field changes")
    if only_field:
        print(f"Filtered to field: '{only_field}'")
    if dry_run:
        print("[DRY RUN] No changes will be written to Qdrant.\n")
    else:
        print("[LIVE MODE] Changes WILL be written to Qdrant.\n")

    log_entries = []
    applied = 0
    errors = 0

    for garment_id, payload_patch in corrections.items():
        entry_log = {
            "garment_id": garment_id,
            "timestamp": datetime.now(timezone.utc).isoformat(),
            "mode": mode_label,
            "changes": payload_patch,
            "status": "pending",
            "error": None,
        }

        # Preview
        changes_str = ", ".join(f"{k}={repr(v)[:60]}" for k, v in payload_patch.items())
        if dry_run:
            print(f"  [DRY] {garment_id}: {changes_str}")
            entry_log["status"] = "dry_run_preview"
        else:
            try:
                # Add update timestamp to patch
                payload_patch["updated_at"] = datetime.now(timezone.utc).isoformat()
                payload_patch["metadata_provenance"] = "phase51_corrected"

                qdrant_client.set_payload(
                    collection_name=COLLECTION_V3,
                    payload=payload_patch,
                    points=[garment_id],
                )
                applied += 1
                entry_log["status"] = "applied"
                logger.info("Applied: %d -> %s", garment_id, changes_str)
            except Exception as exc:
                errors += 1
                entry_log["status"] = "error"
                entry_log["error"] = str(exc)
                logger.error("Error on garment %d: %s", garment_id, exc)

        log_entries.append(entry_log)

    # Write log
    LOG_PATH.parent.mkdir(parents=True, exist_ok=True)
    with open(LOG_PATH, "a", encoding="utf-8") as lf:
        for entry in log_entries:
            lf.write(json.dumps(entry, ensure_ascii=False) + "\n")

    print(f"\n-- Results ----------------------------------------------")
    if dry_run:
        print(f"  Previewed: {total_garments} garments, {total_field_changes} field changes")
        print("  No Qdrant records were modified.")
    else:
        print(f"  Applied:   {applied} garments successfully updated")
        print(f"  Errors:    {errors}")
        if errors == 0:
            print("  [OK] All corrections applied cleanly.")
        else:
            print(f"  [ERROR] {errors} errors - check log for details.")

    print(f"  Log written to: {LOG_PATH}")
    print()


def main():
    parser = argparse.ArgumentParser(
        description="Apply metadata corrections to Pilot V3 (BO2 Phase 5.1)"
    )
    parser.add_argument(
        "--apply",
        action="store_true",
        default=False,
        help="Actually write corrections to Qdrant (default: dry-run preview only)",
    )
    parser.add_argument(
        "--input",
        type=str,
        default=None,
        metavar="PATH",
        help="Custom corrections JSON path (e.g., dataset_benchmark_bo2/pilot_v3_unified_corrections_bo2.json)",
    )
    parser.add_argument(
        "--only-field",
        type=str,
        default=None,
        metavar="FIELD",
        help="Apply corrections only for a specific field (e.g. 'color', 'age_group')",
    )
    args = parser.parse_args()

    input_path = Path(args.input) if args.input else None
    apply_corrections(dry_run=not args.apply, input_path=input_path, only_field=args.only_field)


if __name__ == "__main__":
    main()
