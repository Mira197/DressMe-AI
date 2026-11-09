"""DressMe-AI BO2 — Phase 6.1 Comprehensive Evaluation Script.

Evaluates recommendation quality, diversity, and personalization across:
1. Top-3 Intra-Occasion Diversity (shoes, tops, bottoms, outerwear)
2. Cross-Occasion Diversity (Casual vs University vs Work vs Evening)
3. Season Sensitivity (Spring vs Summer vs Fall vs Winter)
4. Color Preferences (Disliked avoidance, Preferred bonus, Camel vs Beige)
5. Style DNA Archetypes (Minimalist, Streetwear, Sporty, Bohemian, Elegant, Classic)
6. Gender & Age Safety (Women, Men, Unisex, Children exclusion)
"""

import json
from typing import Dict, List, Any
from ai.stylist_bo2.profile_bo2 import get_default_profile_bo2, UserProfileBO2
from ai.stylist_bo2.recommender_bo2 import recommend_outfits_bo2, OutfitRequestBO2
from ai.stylist_bo2.metadata_validator_bo2 import is_children_garment_bo2

def run_evaluation() -> Dict[str, Any]:
    results = {}
    p_women = get_default_profile_bo2()
    
    # ---------------------------------------------------------
    # 1. Intra-Occasion & Cross-Occasion Evaluation (Fall, Women)
    # ---------------------------------------------------------
    occasions = ["Casual", "University", "Work", "Evening"]
    occ_data = {}
    all_outfit_garments = {}

    print("=== 1. INTRA-OCCASION AND CROSS-OCCASION EVALUATION ===")
    for occ in occasions:
        req = OutfitRequestBO2(occasion=occ, season="Fall", catalog_mode="pilot_v3")
        outfits = recommend_outfits_bo2(req, p_women)
        
        shoes_seen = []
        tops_seen = []
        bottoms_seen = []
        scores = []
        look_summaries = []

        for idx, o in enumerate(outfits):
            shoe = next((it for it in o.items if it.category == "footwear"), None)
            top = next((it for it in o.items if it.category == "tops"), None)
            bottom = next((it for it in o.items if it.category == "bottoms"), None)
            outer = next((it for it in o.items if it.category == "outerwear"), None)
            acc = next((it for it in o.items if it.category == "accessories"), None)

            if shoe: shoes_seen.append(shoe.garment_id)
            if top: tops_seen.append(top.garment_id)
            if bottom: bottoms_seen.append(bottom.garment_id)
            scores.append(o.scores.final_score)

            look_str = (
                f"Look {idx+1} [Score={o.scores.final_score:.3f}, Match={o.scores.match_percentage}%]: "
                f"Top='{top.name if top else None}' | Bottom='{bottom.name if bottom else None}' | "
                f"Shoe='{shoe.name if shoe else None}'"
                + (f" | Outer='{outer.name}'" if outer else "")
                + (f" | Acc='{acc.name}'" if acc else "")
            )
            look_summaries.append(look_str)
            print(f"[{occ}] {look_str}")

        unique_shoes = len(set(shoes_seen))
        unique_tops = len(set(tops_seen))
        unique_bottoms = len(set(bottoms_seen))
        
        occ_data[occ] = {
            "outfits_count": len(outfits),
            "unique_shoes": unique_shoes,
            "unique_tops": unique_tops,
            "unique_bottoms": unique_bottoms,
            "avg_score": round(sum(scores) / max(len(scores), 1), 4),
            "looks": look_summaries,
            "garment_ids": [list(o.garment_ids()) for o in outfits]
        }
        all_outfit_garments[occ] = set().union(*[o.garment_ids() for o in outfits])

    # Measure cross-occasion garment reuse
    cross_overlap = {}
    for i in range(len(occasions)):
        for j in range(i + 1, len(occasions)):
            occ1, occ2 = occasions[i], occasions[j]
            shared = all_outfit_garments[occ1].intersection(all_outfit_garments[occ2])
            cross_overlap[f"{occ1}_vs_{occ2}"] = {
                "shared_count": len(shared),
                "total_unique": len(all_outfit_garments[occ1].union(all_outfit_garments[occ2])),
                "jaccard": round(len(shared) / max(len(all_outfit_garments[occ1].union(all_outfit_garments[occ2])), 1), 3)
            }

    results["occasion_performance"] = occ_data
    results["cross_occasion_overlap"] = cross_overlap

    # ---------------------------------------------------------
    # 2. Season Sensitivity Evaluation
    # ---------------------------------------------------------
    print("\n=== 2. SEASON SENSITIVITY EVALUATION ===")
    seasons = ["Spring", "Summer", "Fall", "Winter"]
    season_data = {}
    for s in seasons:
        req = OutfitRequestBO2(occasion="Casual", season=s, catalog_mode="pilot_v3")
        outfits = recommend_outfits_bo2(req, p_women)
        looks = []
        for idx, o in enumerate(outfits):
            items_str = " | ".join(f"{it.category}:{it.name} [{it.season}]" for it in o.items)
            looks.append(f"Look {idx+1} [Score={o.scores.final_score:.3f}, SeasonSc={o.scores.season_suitability}]: {items_str}")
            print(f"[{s}] {looks[-1]}")
        season_data[s] = looks

    results["season_sensitivity"] = season_data

    # ---------------------------------------------------------
    # 3. Gender & Age Safety Evaluation (Karim vs Nour)
    # ---------------------------------------------------------
    print("\n=== 3. GENDER & AGE SAFETY EVALUATION ===")
    p_men = UserProfileBO2(
        user_id="karim_eval_bo2",
        name="Karim",
        gender="Men",
        style_dna=["Classic", "Casual chic", "Minimal"],
        lifestyle="corporate_finance",
        preferred_colors=["Navy Blue", "White", "Grey", "Black"],
        disliked_colors=["Pink", "Yellow", "Orange"],
        current_season="Fall"
    )

    men_data = {}
    men_gender_violations = 0
    men_children_violations = 0
    men_shoes = set()

    for occ in occasions:
        req = OutfitRequestBO2(occasion=occ, gender="Men", season="Fall", catalog_mode="pilot_v3")
        outfits = recommend_outfits_bo2(req, p_men)
        looks = []
        for idx, o in enumerate(outfits):
            for it in o.items:
                if it.gender == "Women":
                    men_gender_violations += 1
                if it.category == "footwear":
                    men_shoes.add(it.garment_id)
                    if any(w in it.name.lower() for w in ("heel", "pump", "wedge", "ballerina", "mary jane")):
                        men_gender_violations += 1
                is_child, _ = is_children_garment_bo2(it.name, getattr(it, "brand", ""))
                if is_child:
                    men_children_violations += 1
            items_str = " | ".join(f"{it.category}:{it.name} [{it.gender}]" for it in o.items)
            looks.append(f"Look {idx+1} [Score={o.scores.final_score:.3f}]: {items_str}")
            print(f"[Men {occ}] {looks[-1]}")
        men_data[occ] = looks

    results["men_evaluation"] = {
        "looks": men_data,
        "gender_violations": men_gender_violations,
        "children_violations": men_children_violations,
        "distinct_men_shoes_count": len(men_shoes)
    }

    # ---------------------------------------------------------
    # 4. Color Preferences & Camel vs Beige Distinction
    # ---------------------------------------------------------
    print("\n=== 4. COLOR PREFERENCE EVALUATION ===")
    # Profile 1: Dislikes Beige, Prefers Navy/White (should avoid Beige and Camel if separate)
    p_color_test = get_default_profile_bo2()
    p_color_test.disliked_colors = ["Beige", "Yellow"]
    p_color_test.preferred_colors = ["Navy Blue", "White", "Black"]
    
    req = OutfitRequestBO2(occasion="Casual", season="Fall", catalog_mode="pilot_v3")
    outfits_color = recommend_outfits_bo2(req, p_color_test)
    color_looks = []
    disliked_hits = 0
    for idx, o in enumerate(outfits_color):
        colors_in_outfit = [it.color for it in o.items]
        for it in o.items:
            if it.color.lower() in ("beige", "yellow"):
                disliked_hits += 1
        look_str = f"Look {idx+1} [ColorSc={o.scores.color_harmony}, ProfSc={o.scores.profile_alignment}]: Colors={colors_in_outfit}"
        color_looks.append(look_str)
        print(f"[Color Test] {look_str}")

    results["color_preference_evaluation"] = {
        "disliked_hits": disliked_hits,
        "looks": color_looks
    }

    # ---------------------------------------------------------
    # 5. Archetype Personalization Evaluation
    # ---------------------------------------------------------
    print("\n=== 5. ARCHETYPE PERSONALIZATION EVALUATION ===")
    archetype_profiles = [
        ("Streetwear", ["Streetwear"]),
        ("Bohemian", ["Bohemian"]),
        ("Elegant", ["Elegant", "Classic"]),
        ("Minimalist", ["Minimalist", "Minimal"])
    ]
    archetype_data = {}
    for name, dna in archetype_profiles:
        p_arch = get_default_profile_bo2()
        p_arch.style_dna = dna
        req = OutfitRequestBO2(occasion="Casual", season="Fall", catalog_mode="pilot_v3")
        outfits = recommend_outfits_bo2(req, p_arch)
        arch_looks = []
        for idx, o in enumerate(outfits):
            items_str = " | ".join(f"{it.category}:{it.name} ({it.article_type})" for it in o.items)
            arch_looks.append(f"Look {idx+1} [ProfSc={o.scores.profile_alignment:.3f}]: {items_str}")
            print(f"[{name}] {arch_looks[-1]}")
        archetype_data[name] = arch_looks

    results["archetype_evaluation"] = archetype_data

    return results

if __name__ == "__main__":
    res = run_evaluation()
    with open("dataset_benchmark_bo2/phase61_evaluation_results_bo2.json", "w") as f:
        json.dump(res, f, indent=2)
    print("\nEvaluation successfully written to dataset_benchmark_bo2/phase61_evaluation_results_bo2.json")

