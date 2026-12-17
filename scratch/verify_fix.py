"""Verify the fix works for all 4 occasions with pilot_v3."""
import os, sys
sys.path.insert(0, ".")
from dotenv import load_dotenv
load_dotenv(".env.bo2")
load_dotenv(".env")

import importlib
# Force reimport of patched modules
import ai.stylist_bo2.retrieval_bo2 as ret_mod
importlib.reload(ret_mod)
import ai.stylist_bo2.recommender_bo2 as rec_mod
importlib.reload(rec_mod)

from ai.stylist_bo2.recommender_bo2 import OutfitRequestBO2, recommend_outfits_bo2, load_profile_bo2
from ai.stylist_bo2.retrieval_bo2 import search_garments_bo2, _build_qdrant_filter
from qdrant_client.http import models as qm

profile = load_profile_bo2()
print(f"Profile: gender={profile.gender!r}, season={profile.current_season!r}")

# First verify the filter itself works
print("\n--- Filter verification ---")
f = _build_qdrant_filter(category="tops", gender="Women", season="Fall")
print(f"Filter conditions: {f.must if f else 'None'}")

# Quick retrieval test
hits = search_garments_bo2(
    query_text="casual university outfit",
    category="tops",
    gender="Women",
    season="Fall",
    limit=12,
    catalog_mode="pilot_v3"
)
print(f"tops/Women/Fall (after fix): {len(hits)} raw hits")

# Full recommend test for all 4 occasions
print("\n--- Full recommendation test: pilot_v3 ---")
for occasion in ["University", "Work", "Casual", "Evening"]:
    request = OutfitRequestBO2(
        occasion=occasion,
        gender=None,
        season=None,
        catalog_mode="pilot_v3",
        top_k=3,
        include_outerwear=True,
        include_accessory=True,
    )
    outfits = recommend_outfits_bo2(request, profile)
    print(f"\n  {occasion}: {len(outfits)} outfits")
    for i, o in enumerate(outfits):
        cats = [it.category for it in o.items]
        names = [it.name[:25] for it in o.items]
        print(f"    #{i+1} score={o.scores.final_score:.3f} | {cats} | {names}")
        # Check image URLs
        for it in o.items:
            if not it.image_url:
                print(f"      WARN: missing image_url for {it.name!r}")

