import logging
from ai.stylist_bo2.profile_bo2 import UserProfileBO2
from ai.stylist_bo2.recommender_bo2 import recommend_outfits_bo2, OutfitRequestBO2

logging.basicConfig(level=logging.INFO)

prof = UserProfileBO2(
    gender="Women",
    preferred_colors=["Blue", "White", "Magenta", "Orange", "Olive"],
    disliked_colors=["Beige", "Grey", "Navy Blue", "Black", "Brown", "Cream"]
)

req = OutfitRequestBO2(
    occasion="Evening",
    season="Fall",
    include_outerwear=True,
    include_accessory=True,
    top_k=3,
    catalog_mode="pilot_v3"
)

outfits = recommend_outfits_bo2(req, prof)
print(f"\nGenerated {len(outfits)} Evening outfits:")
for i, o in enumerate(outfits):
    print(f"\n--- Look {i+1}: {o.title} (Final: {o.scores.final_score}, Occasion: {o.scores.occasion_suitability}) ---")
    for it in o.items:
        print(f"  [{it.category.upper()}] {it.name} | color={it.color} | sec={it.secondary_colors} | usage={it.usage} | art={it.article_type}")

