"""
Comprehensive Pilot V3 diagnosis:
1. Current category/gender/article_type distributions from live Qdrant
2. What retrieval_bo2 actually filters on
3. Simulate the full recommend() call step by step
4. Compare V2 vs V3 retrieval results
"""
import json, os, sys
from pathlib import Path
from collections import Counter

sys.path.insert(0, ".")
from dotenv import load_dotenv
load_dotenv(".env.bo2")
load_dotenv(".env")

from qdrant_client import QdrantClient
from qdrant_client import models as qmodels

QDRANT_URL = os.environ["QDRANT_URL"]
QDRANT_API_KEY = os.environ["QDRANT_API_KEY"]

client = QdrantClient(url=QDRANT_URL, api_key=QDRANT_API_KEY, timeout=60)

V3 = "dressme_garments_pilot_v3_bo2"
V2 = "dressme_garments_pilot_v2_bo2"

# ── 1. Fetch ALL V3 payloads ──────────────────────────────────────────────────
print("=" * 60)
print("1. V3 PAYLOAD ANALYSIS")
print("=" * 60)

all_v3 = {}
offset = None
while True:
    results, offset = client.scroll(V3, limit=250, offset=offset,
                                    with_payload=True, with_vectors=False)
    for p in results:
        all_v3[int(p.id)] = p.payload
    if offset is None:
        break

print(f"V3 total points: {len(all_v3)}")

cats    = Counter(p.get("category") for p in all_v3.values())
genders = Counter(p.get("gender") for p in all_v3.values())
ages    = Counter(p.get("age_group") for p in all_v3.values())
usages  = Counter(p.get("usage") for p in all_v3.values())
child_flags = Counter(p.get("is_clearly_children_garment") for p in all_v3.values())
provenances = Counter(p.get("metadata_provenance") for p in all_v3.values())

print(f"\nCategories (must be lowercase for retrieval filter):")
for c, n in cats.most_common():
    print(f"  {c!r}: {n}")

print(f"\nGender distribution:")
for g, n in genders.most_common():
    print(f"  {g!r}: {n}")

print(f"\nAge group: {dict(ages)}")
print(f"is_clearly_children_garment: {dict(child_flags)}")
print(f"Usage: {dict(usages)}")
print(f"Provenance: {dict(provenances)}")

# ── 2. Simulate retrieval for University/Women ─────────────────────────────────
print("\n" + "=" * 60)
print("2. SIMULATED RETRIEVAL — University / tops / Women")
print("=" * 60)

# What retrieval_bo2.py does: filter category=tops, gender=Women (or None)
# Using scroll to simulate (no query vector needed to test filter)
for category in ["tops", "bottoms", "footwear", "outerwear", "accessories"]:
    # With Women filter
    women_hits = client.scroll(
        V3, limit=10, with_payload=True, with_vectors=False,
        scroll_filter=qmodels.Filter(must=[
            qmodels.FieldCondition(key="category", match=qmodels.MatchValue(value=category)),
            qmodels.FieldCondition(key="gender", match=qmodels.MatchAny(any=["Women", "Unisex"])),
        ])
    )[0]
    # Without gender filter
    any_hits = client.scroll(
        V3, limit=10, with_payload=True, with_vectors=False,
        scroll_filter=qmodels.Filter(must=[
            qmodels.FieldCondition(key="category", match=qmodels.MatchValue(value=category)),
        ])
    )[0]
    print(f"  category={category!r:15} women/unisex={len(women_hits):3}  any={len(any_hits):3}")

# ── 3. Children garments — are they leaking into retrieval? ───────────────────
print("\n" + "=" * 60)
print("3. CHILDREN FILTER ANALYSIS")
print("=" * 60)

# Count by category + age_group
for category in ["tops", "bottoms", "outerwear", "accessories"]:
    child_count = sum(
        1 for p in all_v3.values()
        if p.get("category") == category
        and (p.get("age_group") == "Children" or p.get("is_clearly_children_garment") is True)
    )
    adult_count = sum(
        1 for p in all_v3.values()
        if p.get("category") == category
        and p.get("age_group") != "Children"
        and not p.get("is_clearly_children_garment")
    )
    total = sum(1 for p in all_v3.values() if p.get("category") == category)
    print(f"  {category:15} total={total:4}  children={child_count:3}  adult={adult_count:3}")

# ── 4. What does the recommender actually see for V3? ─────────────────────────
print("\n" + "=" * 60)
print("4. RECOMMENDER IMPORT TEST")
print("=" * 60)

try:
    from ai.stylist_bo2.retrieval_bo2 import search_garments_bo2
    print("search_garments_bo2 imported OK")

    # Try a search with pilot_v3 mode
    hits = search_garments_bo2(
        query_text="casual t-shirt",
        category="tops",
        gender="Women",
        limit=5,
        catalog_mode="pilot_v3"
    )
    print(f"search tops/Women/pilot_v3: {len(hits)} hits")
    for h in hits[:3]:
        print(f"  id={h.get('garment_id')} cat={h.get('category')!r} gender={h.get('gender')!r} age={h.get('age_group')!r} name={h.get('name','')[:40]!r}")

except Exception as e:
    print(f"ERROR: {e}")
    import traceback; traceback.print_exc()

# ── 5. Quick sample of tops/Women payloads ────────────────────────────────────
print("\n" + "=" * 60)
print("5. SAMPLE tops/Women PAYLOADS")
print("=" * 60)
tops_women = [p for p in all_v3.values()
              if p.get("category") == "tops"
              and p.get("gender") in ("Women", "Unisex")
              and not p.get("is_clearly_children_garment")]
print(f"tops+Women/Unisex+non-children: {len(tops_women)}")
for p in tops_women[:5]:
    print(f"  {p.get('name','')[:40]!r} | gender={p.get('gender')!r} | age={p.get('age_group')!r} | article={p.get('article_type')!r}")

