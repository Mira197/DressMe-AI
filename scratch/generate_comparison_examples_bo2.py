"""Generate before/after recommendation comparisons for Phase 6.2 Report.
"""
from ai.stylist_bo2.recommender_bo2 import recommend_outfits_bo2, OutfitRequestBO2, normalize_pattern_bo2
from ai.stylist_bo2.profile_bo2 import get_default_profile_bo2, UserProfileBO2

def run_scenarios():
    print("=" * 80)
    print("PHASE 6.2 BEFORE / AFTER RECOMMENDATION COMPARISONS")
    print("=" * 80)

    # Baseline: Nour default (No preference)
    base_profile = get_default_profile_bo2()
    req_uni = OutfitRequestBO2(occasion="University", season="Fall", catalog_mode="pilot_v3", top_k=3)
    outfits_base = recommend_outfits_bo2(req_uni, base_profile)

    print("\n[BASELINE: NO PREFERENCE (Nour Default)]")
    for i, o in enumerate(outfits_base, 1):
        items_desc = [f"{it.name} ({it.color}, {normalize_pattern_bo2(it.pattern)})" for it in o.items]
        print(f"  Look {i} [{o.scores.match_percentage}%]: {' + '.join(items_desc)}")
        print(f"    Chips: {o.chips}")

    # Scenario 1: 'I prefer no patterns'
    no_pat_profile = UserProfileBO2(
        pattern_preference="I prefer no patterns",
        preferred_colors=["Beige", "White", "Navy Blue", "Black", "Cream", "Grey", "Blue"],
        disliked_colors=["Neon", "Yellow", "Orange", "Magenta"],
        current_season="Fall",
        gender="Women",
    )
    outfits_no_pat = recommend_outfits_bo2(req_uni, no_pat_profile)
    print("\n[SCENARIO 1: 'I PREFER NO PATTERNS']")
    for i, o in enumerate(outfits_no_pat, 1):
        items_desc = [f"{it.name} ({it.color}, {normalize_pattern_bo2(it.pattern)})" for it in o.items]
        print(f"  Look {i} [{o.scores.match_percentage}%]: {' + '.join(items_desc)}")
        print(f"    Chips: {o.chips}")

    # Scenario 2: 'I like patterns' (Striped preferred)
    striped_profile = UserProfileBO2(
        pattern_preference="I like patterns",
        preferred_patterns=["Striped"],
        preferred_colors=["White", "Navy Blue", "Black", "Cream", "Grey", "Blue", "Beige"],
        disliked_colors=["Neon", "Yellow", "Orange", "Magenta"],
        current_season="Fall",
        gender="Women",
    )
    outfits_striped = recommend_outfits_bo2(req_uni, striped_profile)
    print("\n[SCENARIO 2: 'I LIKE PATTERNS' (Striped Preferred)]")
    for i, o in enumerate(outfits_striped, 1):
        items_desc = [f"{it.name} ({it.color}, {normalize_pattern_bo2(it.pattern)})" for it in o.items]
        print(f"  Look {i} [{o.scores.match_percentage}%]: {' + '.join(items_desc)}")
        print(f"    Chips: {o.chips}")

    # Scenario 3: Newly added color preference: Taupe & Rust
    color_pref_profile = UserProfileBO2(
        pattern_preference="No preference",
        preferred_colors=["Taupe", "Rust", "White", "Black"],
        disliked_colors=["Neon", "Yellow", "Orange", "Magenta"],
        current_season="Fall",
        gender="Women",
    )
    outfits_color_pref = recommend_outfits_bo2(req_uni, color_pref_profile)
    print("\n[SCENARIO 3: PREFERRED NEW COLORS: TAUPE & RUST]")
    for i, o in enumerate(outfits_color_pref, 1):
        items_desc = [f"{it.name} ({it.color}, {normalize_pattern_bo2(it.pattern)})" for it in o.items]
        print(f"  Look {i} [{o.scores.match_percentage}%]: {' + '.join(items_desc)}")
        print(f"    Chips: {o.chips}")

    # Scenario 4: Newly added color dislike: Dislike Taupe & Pink
    color_dis_profile = UserProfileBO2(
        pattern_preference="No preference",
        preferred_colors=["White", "Navy Blue", "Black", "Cream"],
        disliked_colors=["Taupe", "Pink", "Rust", "Neon", "Yellow", "Orange"],
        current_season="Fall",
        gender="Women",
    )
    req_cas = OutfitRequestBO2(occasion="Casual", season="Fall", catalog_mode="pilot_v3", top_k=3)
    outfits_color_dis = recommend_outfits_bo2(req_cas, color_dis_profile)
    print("\n[SCENARIO 4: DISLIKED NEW COLORS: TAUPE, PINK & RUST EXCLUDED]")
    for i, o in enumerate(outfits_color_dis, 1):
        items_desc = [f"{it.name} ({it.color}, {normalize_pattern_bo2(it.pattern)})" for it in o.items]
        print(f"  Look {i} [{o.scores.match_percentage}%]: {' + '.join(items_desc)}")
        print(f"    Chips: {o.chips}")

if __name__ == "__main__":
    run_scenarios()

