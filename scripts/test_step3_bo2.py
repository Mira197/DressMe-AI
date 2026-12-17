"""Validation script for BO2 Step 3: Outfit Generation & Compatibility Scoring Engine."""

import sys
from pprint import pprint

from ai.stylist_bo2.profile_bo2 import load_profile_bo2, UserProfileBO2
from ai.stylist_bo2.recommender_bo2 import (
    recommend_outfits_bo2,
    OutfitRequestBO2,
    OutfitRecommendationBO2,
    WEIGHT_VISUAL,
    WEIGHT_COLOR,
    WEIGHT_OCCASION,
    WEIGHT_PROFILE,
    WEIGHT_SEASON
)


def print_outfit(outfit: OutfitRecommendationBO2, index: int):
    print(f"\n  --- Rank {index}: {outfit.title} [{outfit.outfit_id}] ---")
    print(f"  Style Match: {outfit.scores.match_percentage}% (Composite Score: {outfit.scores.final_score})")
    print(f"  Sub-Scores breakdown:")
    print(f"    - Visual Harmony (CLIP): {outfit.scores.visual_harmony} (weight: {WEIGHT_VISUAL})")
    print(f"    - Color Harmony:         {outfit.scores.color_harmony} (weight: {WEIGHT_COLOR})")
    print(f"    - Occasion Fit:          {outfit.scores.occasion_suitability} (weight: {WEIGHT_OCCASION})")
    print(f"    - Profile DNA Match:     {outfit.scores.profile_alignment} (weight: {WEIGHT_PROFILE})")
    print(f"    - Season Fit:            {outfit.scores.season_suitability} (weight: {WEIGHT_SEASON})")
    print(f"  Garments ({len(outfit.items)} items):")
    for item in outfit.items:
        print(f"    * [{item.category.upper()}] {item.name} | Color: {item.color} | Article: {item.article_type}")
    print(f"  Explanation: {outfit.explanation}")
    print(f"  Chips: {outfit.chips}")


def main():
    profile = load_profile_bo2()
    print("=" * 70)
    print("STEP 3 TEST SUITE: BO2 Personalized Outfit Recommender")
    print(f"Active User Profile: {profile.name} (Style DNA: {profile.style_dna})")
    print("=" * 70)

    # -------------------------------------------------------------
    # 1. Test 4 Core Occasions: University, Work, Casual, Evening
    # -------------------------------------------------------------
    occasions = ["University", "Work", "Casual", "Evening"]

    for occ in occasions:
        print("\n" + "=" * 70)
        print(f"TEST: Occasion Request -> '{occ}'")
        print("=" * 70)

        req = OutfitRequestBO2(
            occasion=occ,
            query_text=f"A chic {occ.lower()} outfit in neutral tones",
            top_k=3
        )
        outfits = recommend_outfits_bo2(req, profile=profile)

        assert len(outfits) > 0, f"Expected recommendations for {occ}, got 0"
        print(f"Returned {len(outfits)} ranked recommendations for {occ}:")

        for idx, rec in enumerate(outfits, 1):
            print_outfit(rec, idx)

            # Verification: Category completeness
            categories = {it.category for it in rec.items}
            assert "tops" in categories, f"Outfit {rec.outfit_id} missing topwear"
            assert "bottoms" in categories, f"Outfit {rec.outfit_id} missing bottomwear"
            assert "footwear" in categories, f"Outfit {rec.outfit_id} missing footwear"
            assert rec.scores.final_score > 0.50, f"Final score should be reasonable (>0.50), got {rec.scores.final_score}"

        # Verification: Top-3 Ranking Order
        if len(outfits) >= 2:
            assert outfits[0].scores.final_score >= outfits[1].scores.final_score, "Rank 1 must have >= score than Rank 2"
        if len(outfits) >= 3:
            assert outfits[1].scores.final_score >= outfits[2].scores.final_score, "Rank 2 must have >= score than Rank 3"

        # Verification: Diversity across Top-3
        if len(outfits) >= 3:
            ids_1 = outfits[0].garment_ids()
            ids_2 = outfits[1].garment_ids()
            ids_3 = outfits[2].garment_ids()
            assert ids_1 != ids_2, "Rank 1 and Rank 2 must not be identical outfits"
            assert ids_1 != ids_3, "Rank 1 and Rank 3 must not be identical outfits"
            assert ids_2 != ids_3, "Rank 2 and Rank 3 must not be identical outfits"
            print("\n  [PASS] Top-3 outfits have verified diversity and score monotonicity.")

    # -------------------------------------------------------------
    # 2. Test Personalization Sensitivity: Disliked Colors vs Preferred
    # -------------------------------------------------------------
    print("\n" + "=" * 70)
    print("TEST: Personalization Sensitivity (Color Preferences & Dislikes)")
    print("=" * 70)
    # Profile with dislikes: Neon, Yellow, Orange
    req = OutfitRequestBO2(occasion="University", top_k=3)
    standard_outfits = recommend_outfits_bo2(req, profile=profile)

    # All recommended items should respect preferences
    for out in standard_outfits:
        for it in out.items:
            color_lower = it.color.lower()
            for dc in profile.disliked_colors:
                assert dc.lower() not in color_lower, f"Garment {it.name} has disliked color {dc}!"
    print("  [PASS] Zero disliked colors present in recommended outfits.")

    # -------------------------------------------------------------
    # 3. Test Edge Cases: Missing / Empty Retrieval
    # -------------------------------------------------------------
    print("\n" + "=" * 70)
    print("TEST: Edge Case Handling (Empty / Non-existent Category Request)")
    print("=" * 70)
    impossible_req = OutfitRequestBO2(
        occasion="Astronaut Moon Mission",
        query_text="NonExistentAlienCostume12345XYZ",
        gender="AlienGender999",
        top_k=3
    )
    # Engine must handle gracefully without crashing
    safe_result = recommend_outfits_bo2(impossible_req, profile=profile)
    print(f"  Gracefully handled edge case. Return count: {len(safe_result)} (type: {type(safe_result)})")
    print("  [PASS] Engine handled edge case without exception.")

    print("\n" + "=" * 70)
    print("ALL STEP 3 RECOMMENDATION ENGINE TESTS PASSED SUCCESSFULLY!")
    print("=" * 70)


if __name__ == "__main__":
    main()
