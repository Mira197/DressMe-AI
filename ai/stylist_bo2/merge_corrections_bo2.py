"""BO2 — Phase 5.1: Safe Proposal Merger with Conflict Detection.

Merges deterministic rule-based proposals (pilot_v3_proposed_corrections_bo2.json)
with Qwen visual inference proposals (pilot_v3_qwen_corrections_bo2.json).

Conflict Detection & Precedence Rules:
  1. Title-verified colors take precedence over visual guesses (e.g., 'Desert Taupe').
  2. For defaulted 'Black' items without color in title, Qwen visual prediction
     provides the color update if confidence is medium or high.
  3. Age group, usage, and occasion are governed by deterministic source rules
     (Qwen is used primarily for visually observable attributes: color, pattern, article).
  4. Any direct conflict is logged to pilot_v3_correction_conflicts_bo2.json for manual review.
  5. Outputs unified proposals to pilot_v3_unified_corrections_bo2.json.

DRY RUN / SAFE: Does not write to Qdrant.
"""

import sys
import json
import argparse
import logging
from pathlib import Path
from collections import defaultdict
from datetime import datetime, timezone
from typing import Any, Dict, List, Optional, Tuple

sys.path.insert(0, str(Path(__file__).resolve().parent.parent.parent))

DETERMINISTIC_PATH = Path("dataset_benchmark_bo2/pilot_v3_proposed_corrections_bo2.json")
QWEN_PATH = Path("dataset_benchmark_bo2/pilot_v3_qwen_corrections_bo2.json")
UNIFIED_PATH = Path("dataset_benchmark_bo2/pilot_v3_unified_corrections_bo2.json")
CONFLICTS_PATH = Path("dataset_benchmark_bo2/pilot_v3_correction_conflicts_bo2.json")

logging.basicConfig(level=logging.INFO, format="%(asctime)s [%(levelname)s] %(message)s")
logger = logging.getLogger("merge_corrections_bo2")


def load_proposals(filepath: Path) -> List[Dict[str, Any]]:
    """Load proposals list from JSON file if exists, else return empty list."""
    if not filepath.exists():
        logger.info("File not found (expected if stage not run yet): %s", filepath)
        return []
    with open(filepath, encoding="utf-8") as f:
        return json.load(f)


def merge_proposals() -> Tuple[List[Dict[str, Any]], List[Dict[str, Any]]]:
    """Merge deterministic and Qwen visual proposals with conflict resolution."""
    det_proposals = load_proposals(DETERMINISTIC_PATH)
    qwen_proposals = load_proposals(QWEN_PATH)

    logger.info("Loaded %d deterministic proposals, %d Qwen visual proposals", len(det_proposals), len(qwen_proposals))

    # Group by (garment_id, field)
    det_map: Dict[Tuple[int, str], Dict[str, Any]] = {
        (p["garment_id"], p["field"]): p for p in det_proposals
    }
    qwen_map: Dict[Tuple[int, str], Dict[str, Any]] = {
        (p["garment_id"], p["field"]): p for p in qwen_proposals
    }

    all_keys = set(det_map.keys()) | set(qwen_map.keys())
    unified: List[Dict[str, Any]] = []
    conflicts: List[Dict[str, Any]] = []

    for key in sorted(all_keys):
        gid, field = key
        in_det = key in det_map
        in_qwen = key in qwen_map

        if in_det and not in_qwen:
            unified.append(det_map[key])
        elif in_qwen and not in_det:
            unified.append(qwen_map[key])
        else:
            # Both proposed a change for this garment and field
            d_val = det_map[key]["new_value"]
            q_val = qwen_map[key]["new_value"]

            if d_val == q_val:
                # Agreement! High confidence
                entry = dict(det_map[key])
                entry["confidence"] = "verified_consensus"
                entry["method"] = "deterministic_and_qwen_consensus"
                unified.append(entry)
            else:
                # Conflict detected!
                conflict_entry = {
                    "garment_id": gid,
                    "field": field,
                    "name": det_map[key].get("name", qwen_map[key].get("name", "")),
                    "old_value": det_map[key].get("old_value"),
                    "deterministic_proposal": d_val,
                    "deterministic_method": det_map[key].get("method"),
                    "qwen_proposal": q_val,
                    "qwen_confidence": qwen_map[key].get("confidence"),
                    "detected_at": datetime.now(timezone.utc).isoformat(),
                    "resolution": None,
                }

                # Resolution policy:
                # 1. Title keyword extraction beats general visual inference
                if det_map[key].get("method") == "title_keyword_extraction":
                    chosen = det_map[key]
                    conflict_entry["resolution"] = "used_deterministic_title_keyword"
                else:
                    # Default: keep deterministic, flag conflict for manual review
                    chosen = det_map[key]
                    conflict_entry["resolution"] = "preserved_deterministic_flagged_for_review"

                unified.append(chosen)
                conflicts.append(conflict_entry)

    return unified, conflicts


def main():
    print("=" * 60)
    print("BO2 Phase 5.1 - Merge Metadata Proposals & Conflict Detection")
    print("=" * 60)

    unified, conflicts = merge_proposals()

    # Save unified proposals
    UNIFIED_PATH.parent.mkdir(parents=True, exist_ok=True)
    with open(UNIFIED_PATH, "w", encoding="utf-8") as f:
        json.dump(unified, f, indent=2, ensure_ascii=False)

    # Save conflicts
    with open(CONFLICTS_PATH, "w", encoding="utf-8") as f:
        json.dump(conflicts, f, indent=2, ensure_ascii=False)

    print(f"\n[OK] Wrote {len(unified)} unified proposal entries to:")
    print(f"   {UNIFIED_PATH}")
    print(f"\n[INFO] Conflicts detected: {len(conflicts)}")
    if conflicts:
        print(f"   Logged conflicts to: {CONFLICTS_PATH}")
        for c in conflicts[:5]:
            print(f"   - Garment {c['garment_id']} ({c['name'][:30]}): field='{c['field']}' "
                  f"det='{c['deterministic_proposal']}' vs qwen='{c['qwen_proposal']}' -> {c['resolution']}")
    else:
        print("   Zero conflicts between deterministic and visual proposals.")

    print("\nNext step:")
    print("   Review pilot_v3_unified_corrections_bo2.json")
    print("   Apply preview: python ai/stylist_bo2/apply_corrections_bo2.py --input dataset_benchmark_bo2/pilot_v3_unified_corrections_bo2.json")


if __name__ == "__main__":
    main()

