"""
Phase 6.1.1 — Before/After Evaluation Script
=============================================
Runs real recommendation scenarios to validate Phase 6.1.1 fixes.
"""
import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).parent.parent))

from ai.stylist_bo2.recommender_bo2 import recommend_outfits_bo2, OutfitRequestBO2
from ai.stylist_bo2.profile_bo2 import UserProfileBO2

def _make_profile(disliked_colors, preferred_colors, style_dna=None, gender="Women", season="Fall"):
    return UserProfileBO2(
        user_id="eval_user",
        name="Eva",
        gender=gender,
        style_dna=style_dna or ["Minimal", "Elegant"],
        preferred_colors=preferred_colors,
        disliked_colors=disliked_colors,
        preferred_occasions=["University", "Work", "Casual", "Evening"],
        preferred_categories=["tops", "bottoms", "footwear", "outerwear", "accessories"],
        current_season=season,
        favorite_article_types=["Shirts", "Jeans", "Trousers", "Blazers"],
    )

def run_scenario(label, occasion, season, profile):
    print(f"\n{'='*70}")
    print(f"SCENARIO: {label}")
    print(f"Occasion: {occasion} | Season: {season} | Gender: {profile.gender}")
    print(f"Disliked: {profile.disliked_colors}")
    print(f"Preferred: {profile.preferred_colors}")
    print(f"{'='*70}")
    req = OutfitRequestBO2(
        occasion=occasion,
        season=season,
        include_outerwear=True,
        include_accessory=True,
        top_k=3,
        catalog_mode="pilot_v3",
    )
    outfits = recommend_outfits_bo2(req, profile)
    if not outfits:
        print("  ⚠️  NO OUTFITS GENERATED")
        return
    for i, outfit in enumerate(outfits, 1):
        items_str = ", ".join(
            f"{it.name} ({it.color}, {it.article_type})"
            for it in outfit.items
        )
        cats = {it.category for it in outfit.items}
        has_accessory = "accessories" in cats
        has_outerwear = "outerwear" in cats
        score = outfit.scores.match_percentage
        print(f"\n  Look {i} [{score:.1f}%]:")
        for it in outfit.items:
            print(f"    • [{it.category}] {it.name} — {it.color} ({it.article_type})")
        if has_accessory:
            print(f"    ✅ Includes accessory")
        if has_outerwear:
            print(f"    🧥 Includes outerwear")

SCENARIOS = [
    # 1. The originally reported bug — user reported Evening with Beige/Brown excluded
    ("Evening - Heavy disliked profile (Beige/Brown/Black/Navy/Grey/Cream)",
     "Evening", "Fall",
     _make_profile(
         disliked_colors=["Beige", "Grey", "Navy Blue", "Black", "Brown", "Cream"],
         preferred_colors=["Blue", "White", "Magenta", "Orange", "Olive"],
     )),
    # 2. Work with same heavy disliked profile
    ("Work - Heavy disliked profile",
     "Work", "Fall",
     _make_profile(
         disliked_colors=["Beige", "Grey", "Navy Blue", "Black", "Brown", "Cream"],
         preferred_colors=["Blue", "White", "Magenta", "Orange", "Olive"],
     )),
    # 3. University - default-ish profile, Summer
    ("University - Standard profile, Summer",
     "University", "Summer",
     _make_profile(
         disliked_colors=["Neon", "Yellow"],
         preferred_colors=["Blue", "White", "Olive"],
         style_dna=["Casual chic", "Minimal"],
     )),
    # 4. Casual - Winter
    ("Casual - Winter, Warm palette",
     "Casual", "Winter",
     _make_profile(
         disliked_colors=["Neon", "Yellow"],
         preferred_colors=["Burgundy", "Camel", "Olive"],
         style_dna=["Classic", "Boho"],
         season="Winter",
     )),
    # 5. Men's recommendation
    ("Evening - Men's profile",
     "Evening", "Fall",
     _make_profile(
         disliked_colors=["Neon"],
         preferred_colors=["Navy Blue", "White", "Grey"],
         style_dna=["Classic", "Minimal"],
         gender="Men",
     )),
    # 6. Summer vs Winter same occasion
    ("Casual - Summer (should differ from Winter)",
     "Casual", "Summer",
     _make_profile(
         disliked_colors=["Neon"],
         preferred_colors=["Blue", "White", "Olive"],
         season="Summer",
     )),
    ("Casual - Winter (should differ from Summer)",
     "Casual", "Winter",
     _make_profile(
         disliked_colors=["Neon"],
         preferred_colors=["Blue", "White", "Olive"],
         season="Winter",
     )),
]

if __name__ == "__main__":
    print("\n" + "="*70)
    print("DressMe-AI BO2 — Phase 6.1.1 Before/After Evaluation")
    print("="*70)
    for label, occasion, season, profile in SCENARIOS:
        try:
            run_scenario(label, occasion, season, profile)
        except Exception as e:
            print(f"\n  ❌ ERROR in '{label}': {e}")
            import traceback; traceback.print_exc()
    print("\n\n✅ Evaluation complete.")

