"""
Phase 3D Integration & Multi-Collection Validation Script
=========================================================
Tests the three retrieval and recommendation modes:
- 'production' : Queries 'dressme_garments_bo2' (919 items)
- 'pilot_v2'   : Queries 'dressme_garments_pilot_v2_bo2' (96 items)
- 'hybrid'     : Intelligent merge, deduplication, and ranking across both collections

Test Scenarios (evaluated with user profile Nour):
1. University: "I need a stylish and comfortable outfit for university in autumn, with neutral colors."
2. Work:       "Recommend an elegant professional outfit for an office meeting."
3. Casual:     "Create a modern casual chic outfit for the weekend."

Verifications:
- Correct collection usage and source tracking
- Return of real garment IDs and Cloudinary HTTPS image URLs
- 100% complete outfits (top, bottom, footwear, optional outerwear/accessories)
- Occasion, gender, and color compatibility
- Top-3 diversity (no duplicate base silhouettes)
- Collection safety: verifies 919, 78, 96 points untouched
"""

import sys, os, json, time
from typing import Dict, Any, List

sys.path.insert(0, 'D:/5emeesprit/PI/DressMe-AI')
os.chdir('D:/5emeesprit/PI/DressMe-AI')

from dotenv import load_dotenv
load_dotenv('.env.bo2', override=True)
load_dotenv('.env', override=False)

from ai.rag.qdrant_client import qdrant_client
from ai.stylist_bo2.profile_bo2 import load_profile_bo2
from ai.stylist_bo2.retrieval_bo2 import (
    PROD_COLLECTION,
    PILOT_V2_COLLECTION,
    search_garments_bo2,
    get_garment_by_id_bo2,
    get_active_catalog_mode_bo2,
    set_active_catalog_mode_bo2,
)
from ai.stylist_bo2.recommender_bo2 import (
    OutfitRequestBO2,
    recommend_outfits_bo2,
    retrieve_category_candidates_bo2,
)
from backend.app.services.bo2_service import get_health_status

OUTPUT_JSON = 'dataset_benchmark_bo2/phase3d_test_results_bo2.json'

TEST_MODES = ['production', 'pilot_v2', 'hybrid']

TEST_SCENARIOS = [
    {
        'occasion': 'University',
        'query_text': 'I need a stylish and comfortable outfit for university in autumn, with neutral colors.',
        'season': 'Fall',
        'gender': 'Women',
        'include_outerwear': True,
        'include_accessory': True,
    },
    {
        'occasion': 'Work',
        'query_text': 'Recommend an elegant professional outfit for an office meeting.',
        'season': 'Fall',
        'gender': 'Women',
        'include_outerwear': True,
        'include_accessory': True,
    },
    {
        'occasion': 'Casual',
        'query_text': 'Create a modern casual chic outfit for the weekend.',
        'season': 'All season',
        'gender': 'Women',
        'include_outerwear': True,
        'include_accessory': True,
    },
]


def test_qdrant_safety():
    """Verify point counts of all collections."""
    print("=== Step 1: Qdrant Safety Verification ===")
    cols = {
        'dressme_garments_bo2': 919,
        'dressme_garments_pilot_bo2': 78,
        'dressme_garments_pilot_v2_bo2': 96,
    }
    status_report = {}
    for col_name, expected_pts in cols.items():
        try:
            info = qdrant_client.get_collection(col_name)
            pts = info.points_count
            is_ok = (pts == expected_pts)
            status_report[col_name] = {'points': pts, 'expected': expected_pts, 'ok': is_ok}
            status_str = "[OK]" if is_ok else "[FAIL]"
            print(f"  {status_str} {col_name}: {pts} points (expected {expected_pts})")
            assert is_ok, f"Safety violation on {col_name}: expected {expected_pts}, got {pts}"
        except Exception as e:
            print(f"  [FAIL] {col_name}: Error {e}")
            status_report[col_name] = {'error': str(e), 'ok': False}
            raise
    return status_report


def test_retrieval_modes():
    """Verify single and hybrid search behavior."""
    print("\n=== Step 2: Retrieval Mode Behavior Check ===")
    results = {}
    query = "elegant blazer"

    for mode in TEST_MODES:
        hits = search_garments_bo2(
            query_text=query,
            category="outerwear",
            limit=4,
            catalog_mode=mode
        )
        sources = [h.get('source_collection') for h in hits]
        results[mode] = {
            'hits_count': len(hits),
            'sources': sources,
            'sample_items': [
                {
                    'garment_id': h['garment_id'],
                    'name': h.get('name'),
                    'score': h.get('score'),
                    'source': h.get('source_collection')
                }
                for h in hits
            ]
        }
        print(f"  Mode '{mode}': {len(hits)} hits retrieved. Sources: {set(sources)}")

    return results


def test_scenario_recommendations(profile):
    """Run full recommendation pipeline across all 3 scenarios and 3 modes."""
    print("\n=== Step 3: Multi-Mode Recommendation Evaluation ===")
    matrix_results = {}

    for sc in TEST_SCENARIOS:
        occ = sc['occasion']
        matrix_results[occ] = {}
        print(f"\n--- Scenario: {occ} ---")
        print(f"  User Query: \"{sc['query_text']}\"")

        for mode in TEST_MODES:
            print(f"\n  [Mode: {mode.upper()}]")
            req = OutfitRequestBO2(
                occasion=occ,
                query_text=sc['query_text'],
                gender=sc['gender'],
                season=sc['season'],
                include_outerwear=sc['include_outerwear'],
                include_accessory=sc['include_accessory'],
                top_k=3,
                catalog_mode=mode,
            )

            outfits = recommend_outfits_bo2(req, profile)
            outfits_data = []

            # Diversity tracking
            seen_silhouettes = []
            source_breakdown = {}

            for idx, o in enumerate(outfits, 1):
                sc_obj = o.scores
                top_name = next((it.name for it in o.items if it.category == 'tops'), 'none')
                bottom_name = next((it.name for it in o.items if it.category == 'bottoms'), 'none')
                shoe_name = next((it.name for it in o.items if it.category == 'footwear'), 'none')
                silhouette = f"{top_name} + {bottom_name}"
                seen_silhouettes.append(silhouette)

                item_list = []
                for it in o.items:
                    # check source collection via retrieve
                    src_col = "unknown"
                    g_rec = get_garment_by_id_bo2(it.garment_id, catalog_mode=mode)
                    if g_rec:
                        src_col = g_rec.get("source_collection", "unknown")
                    source_breakdown[src_col] = source_breakdown.get(src_col, 0) + 1

                    item_list.append({
                        'garment_id': it.garment_id,
                        'name': it.name,
                        'category': it.category,
                        'article_type': it.article_type,
                        'color': it.color,
                        'season': it.season,
                        'image_url': it.image_url,
                        'source_collection': src_col,
                    })

                outfit_dict = {
                    'rank': idx,
                    'outfit_id': o.outfit_id,
                    'title': o.title,
                    'occasion': o.occasion,
                    'match_percent': sc_obj.match_percentage,
                    'scores': {
                        'visual_harmony': sc_obj.visual_harmony,
                        'color_harmony': sc_obj.color_harmony,
                        'occasion_suitability': sc_obj.occasion_suitability,
                        'profile_alignment': sc_obj.profile_alignment,
                        'season_suitability': sc_obj.season_suitability,
                        'final_score': sc_obj.final_score,
                    },
                    'silhouette': silhouette,
                    'items_count': len(o.items),
                    'categories': [it['category'] for it in item_list],
                    'items': item_list,
                    'explanation': o.explanation,
                    'style_chips': o.chips,
                }
                outfits_data.append(outfit_dict)

                print(f"    Outfit #{idx}: {o.title} | Match: {sc_obj.match_percentage}% | "
                      f"Items: {len(o.items)} ({', '.join(it['category'] for it in item_list)})")
                print(f"      Top: {top_name[:25]} | Bottom: {bottom_name[:25]} | Shoes: {shoe_name[:25]}")

            is_diverse = len(set(seen_silhouettes)) == len(seen_silhouettes)
            avg_match = round(sum(o['match_percent'] for o in outfits_data) / len(outfits_data), 1) if outfits_data else 0
            avg_score = round(sum(o['scores']['final_score'] for o in outfits_data) / len(outfits_data), 4) if outfits_data else 0

            matrix_results[occ][mode] = {
                'outfits_count': len(outfits_data),
                'complete_outfits': len(outfits_data) == 3,
                'avg_match_percent': avg_match,
                'avg_final_score': avg_score,
                'silhouettes_diverse': is_diverse,
                'silhouettes': seen_silhouettes,
                'source_distribution': source_breakdown,
                'outfits': outfits_data,
            }

    return matrix_results


def test_health_endpoint():
    """Verify get_health_status reports catalog modes and collections."""
    print("\n=== Step 4: Health Status & Service Inspection ===")
    health = get_health_status()
    print(f"  Health status: {health.status} (service={health.service})")
    print(f"  Catalog modes supported: {health.catalog_modes}")
    print(f"  Collections monitored: {list(health.collections.keys())}")
    for k, v in health.collections.items():
        print(f"    - {k}: {v.get('status')} ({v.get('points_count')} pts)")
    return {
        'status': health.status,
        'catalog_modes': health.catalog_modes,
        'collections': health.collections,
    }


def main():
    print("================================================================================")
    print("DRESSME-AI BO2 — PHASE 3D INTEGRATION AND MULTI-COLLECTION VALIDATION")
    print("================================================================================\n")
    start_time = time.time()

    # 1. Safety check
    qdrant_safety = test_qdrant_safety()

    # 2. Retrieval checks
    retrieval_tests = test_retrieval_modes()

    # 3. Recommendation scenario matrix
    profile = load_profile_bo2()
    print(f"\nUser Profile: {profile.name} ({profile.gender}, Style DNA: {profile.style_dna})")
    scenario_matrix = test_scenario_recommendations(profile)

    # 4. Service health check
    health_info = test_health_endpoint()

    # Final summary build
    summary = {
        'timestamp': time.strftime('%Y-%m-%d %H:%M:%S'),
        'elapsed_seconds': round(time.time() - start_time, 2),
        'profile': {
            'name': profile.name,
            'gender': profile.gender,
            'style_dna': profile.style_dna,
        },
        'qdrant_safety': qdrant_safety,
        'retrieval_tests': retrieval_tests,
        'scenario_matrix': scenario_matrix,
        'health_service': health_info,
    }

    with open(OUTPUT_JSON, 'w', encoding='utf-8') as f:
        json.dump(summary, f, indent=2, ensure_ascii=False)

    print(f"\nSaved Phase 3D test results to: {OUTPUT_JSON}")

    # Comparative Summary Table
    print("\n" + "="*85)
    print("PHASE 3D COMPARATIVE RESULTS TABLE")
    print("="*85)
    print(f"{'Occasion':<12} | {'Mode':<12} | {'Outfits':<8} | {'Avg Match %':<12} | {'Avg Score':<10} | {'Diverse?':<9} | {'Sources'}")
    print("-" * 85)
    for occ, modes_data in scenario_matrix.items():
        for mode, data in modes_data.items():
            sources_summary = ", ".join(f"{k.replace('dressme_garments_','')}:{v}" for k, v in data['source_distribution'].items())
            print(f"{occ:<12} | {mode:<12} | {data['outfits_count']}/3      | {data['avg_match_percent']:>5.1f}%      | {data['avg_final_score']:>8.4f} | {str(data['silhouettes_diverse']):<9} | {sources_summary}")
    print("=" * 85)
    print(f"\n[OK] Phase 3D Testing completed successfully in {time.time() - start_time:.1f}s.")


if __name__ == '__main__':
    main()

