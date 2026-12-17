"""Record baseline recommendations in Pilot V3 before Phase 6.2 changes.
"""
from ai.stylist_bo2.recommender_bo2 import recommend_outfits_bo2, OutfitRequestBO2
from ai.stylist_bo2.profile_bo2 import get_default_profile_bo2, UserProfileBO2

def run_baseline():
    profile = get_default_profile_bo2()
    print("Baseline Nour Profile:", profile.name, "Disliked:", profile.disliked_colors, "Preferred:", profile.preferred_colors)

    # University
    req_uni = OutfitRequestBO2(occasion="University", season="Fall", catalog_mode="pilot_v3", top_k=3)
    outfits_uni = recommend_outfits_bo2(req_uni, profile)
    print("\n--- BASELINE: UNIVERSITY FALL ---")
    for idx, o in enumerate(outfits_uni, 1):
        print(f"Look {idx} [{o.scores.match_percentage}%]:")
        for it in o.items:
            print(f"  • [{it.category}] {it.name} — {it.color} ({it.article_type})")

    # Casual
    req_cas = OutfitRequestBO2(occasion="Casual", season="Fall", catalog_mode="pilot_v3", top_k=3)
    outfits_cas = recommend_outfits_bo2(req_cas, profile)
    print("\n--- BASELINE: CASUAL FALL ---")
    for idx, o in enumerate(outfits_cas, 1):
        print(f"Look {idx} [{o.scores.match_percentage}%]:")
        for it in o.items:
            print(f"  • [{it.category}] {it.name} — {it.color} ({it.article_type})")

    # Evening
    req_eve = OutfitRequestBO2(occasion="Evening", season="Fall", catalog_mode="pilot_v3", top_k=3)
    outfits_eve = recommend_outfits_bo2(req_eve, profile)
    print("\n--- BASELINE: EVENING FALL ---")
    for idx, o in enumerate(outfits_eve, 1):
        print(f"Look {idx} [{o.scores.match_percentage}%]:")
        for it in o.items:
            print(f"  • [{it.category}] {it.name} — {it.color} ({it.article_type})")

if __name__ == "__main__":
    run_baseline()

