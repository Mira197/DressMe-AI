"""
Deep investigation:
1. The gender filter uses MatchValue(value=gender) — but V3 has 'Woman' (singular, 1 garment)
   and usage is ONLY 'Casual' (1000 garments) after Qwen provenance overwrite.
2. Test the ACTUAL recommend_outfits_bo2 call and see what happens
3. Check the FastAPI router to see what gender/season it passes
4. Check the profile to see what gender/season is set
5. Test what happens when usage='Casual' but occasion='University'/'Work'/'Evening'
"""
import os, sys, json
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
V3 = "dressme_garments_pilot_v3_bo2"

client = QdrantClient(url=QDRANT_URL, api_key=QDRANT_API_KEY, timeout=60)

# ── A. CRITICAL: Usage field distribution ─────────────────────────────────────
print("=" * 60)
print("A. USAGE FIELD — this is key")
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

usages = Counter(p.get("usage") for p in all_v3.values())
print(f"Usage values: {dict(usages)}")
# Is retrieval filtering by usage? Check retrieve_category_candidates_bo2
# Does it pass usage='University'? Check the recommender source

# ── B. Season distribution ─────────────────────────────────────────────────────
seasons = Counter(p.get("season") for p in all_v3.values())
print(f"\nSeason (singular) values: {dict(seasons)}")

# ── C. Test actual retrieval with correct params ───────────────────────────────
print("\n" + "=" * 60)
print("B. RETRIEVAL FILTER TEST — season=Fall, usage filter")
print("=" * 60)

from ai.stylist_bo2.retrieval_bo2 import search_garments_bo2, _build_qdrant_filter
from qdrant_client.http import models as qm

# Test what retrieve_category_candidates_bo2 actually passes to search_garments_bo2
# From the source: it passes gender, season, NOT usage
# Check if 'usage' filter is ever passed for pilot_v3

# Direct test: tops + Women + no season (All season)
hits = search_garments_bo2(
    query_text="casual university outfit",
    category="tops",
    gender="Women",
    season="All season",
    limit=6,
    catalog_mode="pilot_v3"
)
print(f"tops/Women/All season: {len(hits)} hits")

hits2 = search_garments_bo2(
    query_text="casual university outfit",
    category="tops",
    gender="Women",
    limit=6,
    catalog_mode="pilot_v3"
)
print(f"tops/Women/no season: {len(hits2)} hits")

hits3 = search_garments_bo2(
    query_text="casual university outfit",
    category="tops",
    limit=6,
    catalog_mode="pilot_v3"
)
print(f"tops/no gender/no season: {len(hits3)} hits")

# ── D. Check what profile says ─────────────────────────────────────────────────
print("\n" + "=" * 60)
print("C. PROFILE ANALYSIS")
print("=" * 60)

from ai.stylist_bo2.recommender_bo2 import load_profile_bo2
profile = load_profile_bo2()
print(f"Gender: {profile.gender!r}")
print(f"Current season: {profile.current_season!r}")
print(f"Style DNA: {profile.style_dna}")
print(f"Lifestyle: {profile.lifestyle!r}")

# ── E. Check the actual recommend call step by step ───────────────────────────
print("\n" + "=" * 60)
print("D. STEP-BY-STEP RECOMMEND TRACE — University / pilot_v3")
print("=" * 60)

from ai.stylist_bo2.recommender_bo2 import (
    OutfitRequestBO2, recommend_outfits_bo2, retrieve_category_candidates_bo2
)

request = OutfitRequestBO2(
    occasion="University",
    gender=None,
    season=None,
    catalog_mode="pilot_v3",
    top_k=3,
    include_outerwear=True,
    include_accessory=True,
)

occ = request.occasion.strip().capitalize()
gender = request.gender or profile.gender
season = request.season or profile.current_season
query_text = f"{occ.lower()} {profile.style_dna[0].lower()} outfit"
cat_mode = "pilot_v3"

print(f"occ={occ!r}, gender={gender!r}, season={season!r}, query={query_text!r}")

tops = retrieve_category_candidates_bo2("tops", query_text, gender, season, limit=6, catalog_mode=cat_mode)
bottoms = retrieve_category_candidates_bo2("bottoms", query_text, gender, season, limit=6, catalog_mode=cat_mode)
shoes = retrieve_category_candidates_bo2("footwear", query_text, gender, season, limit=5, catalog_mode=cat_mode)
outers = retrieve_category_candidates_bo2("outerwear", query_text, gender, season, limit=4, catalog_mode=cat_mode)

print(f"\nRetrieval results:")
print(f"  tops:     {len(tops)}")
print(f"  bottoms:  {len(bottoms)}")
print(f"  shoes:    {len(shoes)}")
print(f"  outers:   {len(outers)}")

for t in tops[:3]:
    print(f"  TOP: {t.name!r} cat={t.category!r} gender={t.gender!r}")
for b in bottoms[:3]:
    print(f"  BOT: {b.name!r} cat={b.category!r} gender={b.gender!r}")

# Full recommend
print("\n--- Running full recommend_outfits_bo2 ---")
import logging
logging.basicConfig(level=logging.DEBUG)
outfits = recommend_outfits_bo2(request, profile)
print(f"\nOutfits returned: {len(outfits)}")
for i, o in enumerate(outfits):
    print(f"  Outfit {i+1}: {o.title!r} score={o.scores.final_score:.3f}")
    for item in o.items:
        print(f"    {item.category!r} | {item.name!r}")

# ── F. Check the FastAPI router ───────────────────────────────────────────────
print("\n" + "=" * 60)
print("E. FASTAPI ROUTER — what does it pass?")
print("=" * 60)
router_path = Path("backend/app/api/bo2/router.py")
if router_path.exists():
    content = router_path.read_text(encoding="utf-8")
    # Find the recommend endpoint
    lines = content.split("\n")
    for i, line in enumerate(lines):
        if "recommend" in line.lower() or "outfit" in line.lower() or "catalog_mode" in line.lower():
            print(f"  L{i+1}: {line}")

