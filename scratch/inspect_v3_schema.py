"""Inspect actual Qdrant payload schema for V3 garments - sample across sources."""
import json
import os
import sys
sys.path.insert(0, ".")
from dotenv import load_dotenv
load_dotenv(".env.bo2")
load_dotenv(".env")

from qdrant_client import QdrantClient

QDRANT_URL = os.environ["QDRANT_URL"]
QDRANT_API_KEY = os.environ["QDRANT_API_KEY"]
COLLECTION = "dressme_garments_pilot_v3_bo2"

client = QdrantClient(url=QDRANT_URL, api_key=QDRANT_API_KEY, timeout=30)

# Get total count
info = client.get_collection(COLLECTION)
print(f"Collection: {COLLECTION}")
print(f"Total points: {info.points_count}")

# Sample 10 points
results = client.scroll(COLLECTION, limit=10, with_payload=True, with_vectors=False)
points = results[0]

print(f"\n--- Payload schema from first point ---")
if points:
    p = points[0]
    print(f"ID: {p.id}")
    print(f"Payload keys: {sorted(p.payload.keys())}")
    print(json.dumps(p.payload, indent=2, ensure_ascii=False)[:1500])

print(f"\n--- All payload keys across 10 samples ---")
all_keys = set()
for p in points:
    all_keys.update(p.payload.keys())
print(sorted(all_keys))

print(f"\n--- Sample of color / category / pattern fields ---")
for p in points[:5]:
    pay = p.payload
    print(f"\n  ID={p.id} | source={pay.get('source_dataset','?')} | name={pay.get('name','?')[:40]}")
    for field in ["color", "colors", "secondary_colors", "pattern", "article_type", "category",
                  "subcategory", "usage", "gender", "age_group", "occasions", "style_tags",
                  "is_clearly_children_garment", "specific_color"]:
        if field in pay:
            print(f"    {field}: {pay[field]!r}")
