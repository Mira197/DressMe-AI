"""Post-apply verification: read back Qdrant V3 payloads and verify corrections."""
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

# Fetch all updated payloads
all_points = {}
offset = None
while True:
    results, offset = client.scroll(COLLECTION, limit=250, offset=offset,
                                     with_payload=True, with_vectors=False)
    for p in results:
        all_points[int(p.id)] = p.payload
    if offset is None:
        break

print(f"V3 garments fetched: {len(all_points)}")

# Check new fields presence
fields_present = {f: sum(1 for p in all_points.values() if f in p) for f in
    ["color", "colors", "pattern", "article_type", "category",
     "is_clearly_children_garment", "age_group", "metadata_provenance"]}

print("\n--- New/updated field presence ---")
for f, n in fields_present.items():
    print(f"  {f}: {n}/1000")

# Color distribution
colors = Counter(p.get("color") for p in all_points.values())
print(f"\nTop colors ({len(colors)} unique):")
for c, n in colors.most_common(15):
    print(f"  {c!r}: {n}")

# Pattern distribution
patterns = Counter(p.get("pattern") for p in all_points.values())
print(f"\nPatterns ({len(patterns)} unique):")
for pat, n in patterns.most_common():
    print(f"  {pat!r}: {n}")

# Category distribution
categories = Counter(p.get("category") for p in all_points.values())
print(f"\nCategories:")
for cat, n in categories.most_common():
    print(f"  {cat!r}: {n}")

# Age group
age_groups = Counter(p.get("age_group") for p in all_points.values())
print(f"\nAge groups: {dict(age_groups)}")

# is_clearly_children_garment
child_flags = Counter(p.get("is_clearly_children_garment") for p in all_points.values())
print(f"is_clearly_children_garment: {dict(child_flags)}")

# metadata_provenance
provenances = Counter(p.get("metadata_provenance") for p in all_points.values())
print(f"metadata_provenance: {dict(provenances)}")

# Spot-check: verify specific IDs
CHECK_IDS = [
    (108775015, {"article_type": "tank top", "pattern": "Solid", "is_clearly_children_garment": False}),
    (120129001, {"color": "Navy Blue", "is_clearly_children_garment": True, "age_group": "Children"}),
    (900000749, {"is_clearly_children_garment": True, "age_group": "Children"}),  # Royal Ballet Skirt
]
print("\n--- Spot-checks ---")
for gid, expected in CHECK_IDS:
    pay = all_points.get(gid, {})
    for field, exp_val in expected.items():
        actual = pay.get(field)
        ok = "OK" if actual == exp_val else f"MISMATCH (got {actual!r})"
        print(f"  ID={gid} {field}: expected={exp_val!r} -> {ok}")

# Check that no production/v1/v2 collections are affected
# (verify our writes only touched V3 by checking other collections' counts)
for col in ["dressme_garments_bo2", "dressme_garments_pilot_bo2", "dressme_garments_pilot_v2_bo2"]:
    info = client.get_collection(col)
    print(f"\n{col}: {info.points_count} points (unchanged expected)")

