"""Quick check: how does gender filter work in V2 vs V3? Does Unisex get excluded?"""
import os, sys
from pathlib import Path
from collections import Counter

sys.path.insert(0, ".")
from dotenv import load_dotenv
load_dotenv(".env.bo2")
load_dotenv(".env")

from qdrant_client import QdrantClient
from qdrant_client import models as qm

QDRANT_URL = os.environ["QDRANT_URL"]
QDRANT_API_KEY = os.environ["QDRANT_API_KEY"]

client = QdrantClient(url=QDRANT_URL, api_key=QDRANT_API_KEY, timeout=30)

for col, name in [
    ("dressme_garments_pilot_v3_bo2", "V3"),
    ("dressme_garments_pilot_v2_bo2", "V2"),
    ("dressme_garments_bo2", "PROD"),
]:
    # Count tops matching Women (exact) vs Women|Unisex
    women_exact = client.scroll(
        col, limit=50, with_payload=True, with_vectors=False,
        scroll_filter=qm.Filter(must=[
            qm.FieldCondition(key="category", match=qm.MatchValue(value="tops")),
            qm.FieldCondition(key="gender", match=qm.MatchValue(value="Women")),
        ])
    )[0]
    
    women_or_unisex = client.scroll(
        col, limit=50, with_payload=True, with_vectors=False,
        scroll_filter=qm.Filter(must=[
            qm.FieldCondition(key="category", match=qm.MatchValue(value="tops")),
            qm.FieldCondition(key="gender", match=qm.MatchAny(any=["Women", "Unisex"])),
        ])
    )[0]
    
    all_tops = client.scroll(
        col, limit=50, with_payload=True, with_vectors=False,
        scroll_filter=qm.Filter(must=[
            qm.FieldCondition(key="category", match=qm.MatchValue(value="tops")),
        ])
    )[0]

    print(f"{name}: tops/Women-exact={len(women_exact)}, tops/Women|Unisex={len(women_or_unisex)}, tops/any={len(all_tops)}")

# The crucial question: in V3, how many non-children tops exist?
print()
# Directly fetch all V3 tops
v3_tops = client.scroll(
    "dressme_garments_pilot_v3_bo2", limit=300, with_payload=True, with_vectors=False,
    scroll_filter=qm.Filter(must=[
        qm.FieldCondition(key="category", match=qm.MatchValue(value="tops")),
    ])
)[0]
adult_tops = [p for p in v3_tops if not p.payload.get("is_clearly_children_garment")]
print(f"V3 all tops: {len(v3_tops)}, adult tops: {len(adult_tops)}")
gender_adult = Counter(p.payload.get("gender") for p in adult_tops)
print(f"V3 adult tops by gender: {dict(gender_adult)}")

# Check seasons for adult Women tops
women_adult_tops = [p for p in adult_tops if p.payload.get("gender") == "Women"]
print(f"\nV3 adult Women tops: {len(women_adult_tops)}")
season_adult_women = Counter(p.payload.get("season") for p in women_adult_tops)
print(f"season field values: {dict(season_adult_women)}")
seasons_list_vals = Counter()
for p in women_adult_tops:
    for s in (p.payload.get("seasons") or []):
        seasons_list_vals[s] += 1
print(f"seasons[] list values: {dict(seasons_list_vals)}")

