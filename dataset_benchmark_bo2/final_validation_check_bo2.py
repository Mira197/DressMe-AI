"""
Comprehensive Final Phase 3D Validation Script
Checks:
1. Qdrant exact point counts for all 3 collections
2. Catalog mode isolation and source collection adherence
3. Hybrid genuine mixing of collections
4. Image URL validity and presence
5. No duplicates within outfits and Top-3 silhouette diversity
6. Score calculation accuracy and consistency
"""

import sys, os, json
from typing import Dict, Any, List

sys.path.insert(0, 'D:/5emeesprit/PI/DressMe-AI')
os.chdir('D:/5emeesprit/PI/DressMe-AI')

from dotenv import load_dotenv
load_dotenv('.env.bo2', override=True)
load_dotenv('.env', override=False)

from ai.rag.qdrant_client import qdrant_client as qdrant
from ai.stylist_bo2.retrieval_bo2 import (
    PROD_COLLECTION,
    PILOT_V2_COLLECTION,
    search_garments_bo2,
    set_active_catalog_mode_bo2,
    get_active_catalog_mode_bo2
)
from ai.stylist_bo2.recommender_bo2 import (
    recommend_outfits_bo2,
    OutfitRequestBO2,
    WEIGHT_VISUAL,
    WEIGHT_COLOR,
    WEIGHT_OCCASION,
    WEIGHT_PROFILE,
    WEIGHT_SEASON,
)

def run_validation():
    print("=" * 60)
    print("BO2 PHASE 3D - FINAL COMPREHENSIVE VALIDATION")
    print("=" * 60)
    
    results: Dict[str, Any] = {}

    # -------------------------------------------------------------
    # 1. Qdrant Collections Exact Count Check
    # -------------------------------------------------------------
    print("\n--- 1. Qdrant Collections Count Check ---")
    expected_counts = {
        "dressme_garments_bo2": 919,
        "dressme_garments_pilot_bo2": 78,
        "dressme_garments_pilot_v2_bo2": 96
    }
    qdrant_status = {}
    all_counts_ok = True
    for col, expected in expected_counts.items():
        try:
            cnt = qdrant.count(collection_name=col, exact=True).count
            ok = (cnt == expected)
            qdrant_status[col] = {"actual": cnt, "expected": expected, "ok": ok}
            print(f"  {col}: {cnt} points (expected: {expected}) -> {'PASS' if ok else 'FAIL'}")
            if not ok:
                all_counts_ok = False
        except Exception as e:
            qdrant_status[col] = {"error": str(e), "ok": False}
            print(f"  {col}: ERROR {e} -> FAIL")
            all_counts_ok = False
            
    results["qdrant_collections"] = qdrant_status
    assert all_counts_ok, "Qdrant collection count mismatch!"

    # -------------------------------------------------------------
    # 2. Retrieval Mode Direct Search & Adherence Check
    # -------------------------------------------------------------
    print("\n--- 2. Direct Search Multi-Mode Check ---")
    modes = ["production", "pilot_v2", "hybrid"]
    retrieval_sources = {}
    for mode in modes:
        hits = search_garments_bo2(
            query_text="elegant blazer",
            category="outerwear",
            limit=4,
            catalog_mode=mode
        )
        sources = {h.get("source_collection") for h in hits}
        retrieval_sources[mode] = sources
        print(f"  Direct search (mode={mode:12}): {len(hits)} hits, sources={list(sources)}")
        if mode == "production":
            assert sources == {PROD_COLLECTION}
        elif mode == "pilot_v2":
            assert sources == {PILOT_V2_COLLECTION}
        elif mode == "hybrid":
            assert PROD_COLLECTION in sources and PILOT_V2_COLLECTION in sources
    print("  [PASS] Direct search collection adherence and hybrid mixing verified.")

    # -------------------------------------------------------------
    # 3. Multi-Scenario Recommendation Adherence & Hybrid Mixing
    # -------------------------------------------------------------
    print("\n--- 3. Recommendation Engine Multi-Mode Evaluation ---")
    profile = {
        "user_id": "nour_test",
        "gender": "Women",
        "body_type": "Hourglass",
        "style_dna": ["Minimal", "Casual chic", "Soft neutrals"],
        "color_palette": ["Beige", "White", "Black", "Grey", "Navy Blue", "Khaki"],
        "favorite_brands": ["Zara", "Mango", "Massimo Dutti", "H&M"]
    }
    scenarios = [
        {
            "occasion": "University",
            "query_text": "I need a stylish and comfortable outfit for university in autumn, with neutral colors.",
            "season": "Fall",
            "gender": "Women",
            "include_outerwear": True,
            "include_accessory": True,
        },
        {
            "occasion": "Work",
            "query_text": "Recommend an elegant professional outfit for an office meeting.",
            "season": "Fall",
            "gender": "Women",
            "include_outerwear": True,
            "include_accessory": True,
        },
        {
            "occasion": "Casual",
            "query_text": "Create a modern casual chic outfit for the weekend.",
            "season": "All season",
            "gender": "Women",
            "include_outerwear": True,
            "include_accessory": True,
        }
    ]

    mode_adherence = {}
    recommendations_by_mode = {}
    
    for mode in modes:
        mode_adherence[mode] = {"total_items": 0, "correct_sources": 0, "sources_found": set(), "collection_counts": {}}
        for sc in scenarios:
            occ = sc["occasion"]
            req = OutfitRequestBO2(
                user_profile=profile,
                occasion=occ,
                query_text=sc["query_text"],
                season=sc["season"],
                gender=sc["gender"],
                include_outerwear=sc["include_outerwear"],
                include_accessory=sc["include_accessory"],
                top_k=3,
                catalog_mode=mode
            )
            resp = recommend_outfits_bo2(req)
            recommendations_by_mode[(mode, occ)] = resp
            
            for outfit in resp:
                for item in outfit.items:
                    source = getattr(item, 'source_collection', None) or 'unknown'
                    mode_adherence[mode]["total_items"] += 1
                    mode_adherence[mode]["sources_found"].add(source)
                    mode_adherence[mode]["collection_counts"][source] = mode_adherence[mode]["collection_counts"].get(source, 0) + 1
                    if mode == "production" and source == PROD_COLLECTION:
                        mode_adherence[mode]["correct_sources"] += 1
                    elif mode == "pilot_v2" and source == PILOT_V2_COLLECTION:
                        mode_adherence[mode]["correct_sources"] += 1
                    elif mode == "hybrid" and source in (PROD_COLLECTION, PILOT_V2_COLLECTION):
                        mode_adherence[mode]["correct_sources"] += 1

    for mode, data in mode_adherence.items():
        sources_list = list(data["sources_found"])
        acc = (data["correct_sources"] / data["total_items"]) * 100 if data["total_items"] > 0 else 0
        print(f"  Mode {mode:12}: {data['correct_sources']}/{data['total_items']} items correctly sourced ({acc:.1f}%), Counts: {data['collection_counts']}")
        assert acc == 100.0, f"Mode {mode} contained unexpected sources: {sources_list}"

    hybrid_counts = mode_adherence["hybrid"]["collection_counts"]
    print(f"\n  Hybrid mode recommendation counts across scenarios: {hybrid_counts}")
    has_hybrid_both = (PROD_COLLECTION in hybrid_counts) and (PILOT_V2_COLLECTION in hybrid_counts)
    print(f"  Hybrid combined both collections across scenarios: {'PASS' if has_hybrid_both else 'FAIL'}")
    assert has_hybrid_both, "Hybrid mode did not pull items from both collections in recommendations!"

    # -------------------------------------------------------------
    # 4. Image URLs, Duplicates & Diversity Check
    # -------------------------------------------------------------
    print("\n--- 4. Data Quality: Images, Duplicates & Diversity ---")
    broken_images = 0
    duplicate_items_in_outfit = 0
    diversity_violations = 0
    total_outfits_checked = 0
    
    for (mode, occ), resp in recommendations_by_mode.items():
        assert len(resp) == 3, f"Expected 3 outfits, got {len(resp)}"
        silhouettes_seen = set()
        
        for outfit in resp:
            total_outfits_checked += 1
            # Check within-outfit duplicates
            garment_ids = [item.garment_id for item in outfit.items]
            if len(garment_ids) != len(set(garment_ids)):
                duplicate_items_in_outfit += 1
                print(f"  [WARN] Duplicate item in outfit {outfit.outfit_id}: {garment_ids}")
            
            # Check image URLs
            for item in outfit.items:
                url = item.image_url or ""
                if not (url.startswith("http://") or url.startswith("https://")) or len(url) < 15:
                    broken_images += 1
                    print(f"  [WARN] Invalid image URL for garment {item.garment_id}: {url}")
            
            # Silhouette diversity
            top_id = next((item.garment_id for item in outfit.items if item.category == "tops"), None)
            bot_id = next((item.garment_id for item in outfit.items if item.category == "bottoms"), None)
            sil_key = (top_id, bot_id)
            if sil_key in silhouettes_seen:
                diversity_violations += 1
                print(f"  [WARN] Repeated silhouette in mode={mode}, occ={occ}: {sil_key}")
            silhouettes_seen.add(sil_key)

    print(f"  Total outfits inspected: {total_outfits_checked} across 9 scenario runs")
    print(f"  Broken/Invalid Image URLs: {broken_images} -> {'PASS' if broken_images == 0 else 'FAIL'}")
    print(f"  Duplicate garments within an outfit: {duplicate_items_in_outfit} -> {'PASS' if duplicate_items_in_outfit == 0 else 'FAIL'}")
    print(f"  Top-3 Silhouette Diversity Violations: {diversity_violations} -> {'PASS' if diversity_violations == 0 else 'FAIL'}")
    assert broken_images == 0
    assert duplicate_items_in_outfit == 0
    assert diversity_violations == 0

    # -------------------------------------------------------------
    # 5. Score Calculation Consistency Check
    # -------------------------------------------------------------
    print("\n--- 5. Score Calculation Consistency Check ---")
    score_discrepancies = 0
    for (mode, occ), resp in recommendations_by_mode.items():
        for outfit in resp:
            scores = outfit.scores
            # Recompute expected final score with exact engine weights
            expected_final = round(
                WEIGHT_VISUAL * scores.visual_harmony +
                WEIGHT_COLOR * scores.color_harmony +
                WEIGHT_OCCASION * scores.occasion_suitability +
                WEIGHT_PROFILE * scores.profile_alignment +
                WEIGHT_SEASON * scores.season_suitability,
                4
            )
            # Check match percentage
            expected_pct = int(round(scores.final_score * 100))
            
            if abs(scores.final_score - expected_final) > 0.005:
                score_discrepancies += 1
                print(f"  [WARN] Final score mismatch: reported {scores.final_score}, expected {expected_final}")
            if abs(scores.match_percentage - expected_pct) > 1:
                score_discrepancies += 1
                print(f"  [WARN] Match percent mismatch: reported {scores.match_percentage}%, expected {expected_pct}%")

    print(f"  Score calculation discrepancies: {score_discrepancies} -> {'PASS' if score_discrepancies == 0 else 'FAIL'}")
    assert score_discrepancies == 0

    print("\n" + "=" * 60)
    print("ALL VALIDATION CRITERIA PASSED SUCCESSFULLY! (PASS)")
    print("=" * 60)

if __name__ == '__main__':
    run_validation()

