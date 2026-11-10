"""
Comprehensive pre-apply analysis:
1. Check all 1000 garment IDs from predictions exist in Qdrant V3
2. Inspect all existing payload field values (age_group, pattern, is_clearly_children_garment)
3. Build category/article_type normalization maps
4. Identify edge cases: Bikini, Travel, unusual article types
"""
import json
import os
import sys
from pathlib import Path
from collections import Counter

sys.path.insert(0, ".")
from dotenv import load_dotenv
load_dotenv(".env.bo2")
load_dotenv(".env")

from qdrant_client import QdrantClient

QDRANT_URL = os.environ["QDRANT_URL"]
QDRANT_API_KEY = os.environ["QDRANT_API_KEY"]
COLLECTION = "dressme_garments_pilot_v3_bo2"

client = QdrantClient(url=QDRANT_URL, api_key=QDRANT_API_KEY, timeout=60)

# Load predictions
preds = json.loads(Path("dataset_benchmark_bo2/pilot_v3_qwen_predictions_bo2.json").read_text(encoding="utf-8"))
pred_ids = {int(e["garment_id"]) for e in preds}
print(f"Prediction entries: {len(preds)}")
print(f"Unique prediction IDs: {len(pred_ids)}")

# Fetch ALL V3 payloads (scroll through all 1000)
all_points = {}
offset = None
while True:
    results, offset = client.scroll(COLLECTION, limit=250, offset=offset,
                                     with_payload=True, with_vectors=False)
    for p in results:
        all_points[int(p.id)] = p.payload
    if offset is None:
        break

print(f"V3 garments in Qdrant: {len(all_points)}")

# Check which pred IDs exist in V3
missing_in_v3 = pred_ids - set(all_points.keys())
missing_in_pred = set(all_points.keys()) - pred_ids
print(f"Pred IDs missing in V3: {len(missing_in_v3)}")
if missing_in_v3:
    print(f"  Missing: {sorted(missing_in_v3)[:10]}")
print(f"V3 IDs not in predictions: {len(missing_in_pred)}")

# Analyze existing payload fields
existing_fields = Counter()
for pay in all_points.values():
    for k in pay.keys():
        existing_fields[k] += 1

print(f"\nExisting payload fields across all 1000 garments:")
for f, n in sorted(existing_fields.items()):
    print(f"  {f}: {n}/1000")

# Check age_group, pattern, is_clearly_children_garment
age_groups = Counter(pay.get("age_group") for pay in all_points.values())
patterns = Counter(pay.get("pattern") for pay in all_points.values())
child_flags = Counter(pay.get("is_clearly_children_garment") for pay in all_points.values())
existing_cats = Counter(pay.get("category") for pay in all_points.values())
existing_articles = Counter(pay.get("article_type") for pay in all_points.values())

print(f"\nage_group distribution: {dict(age_groups)}")
print(f"pattern distribution (existing): {dict(patterns)}")
print(f"is_clearly_children_garment (existing): {dict(child_flags)}")

print(f"\nExisting categories ({len(existing_cats)}):")
for c, n in existing_cats.most_common():
    print(f"  {c!r}: {n}")

print(f"\nTop existing article_types ({len(existing_articles)}):")
for at, n in existing_articles.most_common(30):
    print(f"  {at!r}: {n}")

# Save full payload map for backup script use
Path("dataset_benchmark_bo2/v3_payload_backup_pre_qwen.json").write_text(
    json.dumps({str(k): v for k, v in all_points.items()}, ensure_ascii=False, indent=2),
    encoding="utf-8"
)
print(f"\nBackup written: dataset_benchmark_bo2/v3_payload_backup_pre_qwen.json ({len(all_points)} garments)")

