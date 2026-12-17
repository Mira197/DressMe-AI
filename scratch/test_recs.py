import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from dotenv import load_dotenv
load_dotenv(".env")
load_dotenv(".env.bo2")

from ai.stylist_bo2.profile_bo2 import load_profile_bo2
from ai.stylist_bo2.recommender_bo2 import OutfitRequestBO2, recommend_outfits_bo2

profile = load_profile_bo2()
print("Loaded profile. Running recommendations...")

for occ in ["Evening", "Work", "University", "Casual"]:
    print(f"\n--- Testing Occasion: {occ} ---")
    req = OutfitRequestBO2(
        occasion=occ,
        season="Fall",
        include_outerwear=True,
        include_accessory=True,
        top_k=3,
        catalog_mode="pilot_v3",
    )
    outfits = recommend_outfits_bo2(req, profile)
    print(f"Occasion: {occ} | Outfits returned: {len(outfits)}")
    for i, o in enumerate(outfits):
        print(f"  Look #{i+1}: {o.title} | Match: {o.scores.match_percentage}% | OccasionSuit: {o.scores.occasion_suitability}")
        for it in o.items:
            print(f"    - [{it.category}] {it.name} ({it.article_type}, {it.color})")
        print(f"    Chips: {o.chips}")

