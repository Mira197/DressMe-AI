"""
BO2 Phase 3B Pilot — Step 6: Test Recommendations Against Pilot Collection
==========================================================================
Tests the existing BO2 recommendation engine against the pilot collection
by temporarily overriding the COLLECTION_NAME module variable.

IMPORTANT:
- DOES NOT modify retrieval_bo2.py or recommender_bo2.py
- Uses monkey-patching within this test script only
- Tests 4 occasions: University, Work, Casual, Evening
- Runs same tests on production collection for side-by-side comparison
- Outputs JSON results and console summary
"""

import sys, os, json
sys.path.insert(0, 'd:/5emeesprit/PI/DressMe-AI')

from dotenv import load_dotenv
load_dotenv('.env.bo2', override=True)
load_dotenv('.env', override=False)

import ai.stylist_bo2.retrieval_bo2 as retrieval_mod
import ai.stylist_bo2.recommender_bo2 as recommender_mod

PILOT_COLLECTION = 'dressme_garments_pilot_bo2'
PROD_COLLECTION  = 'dressme_garments_bo2'
OUTPUT_PATH      = 'dataset_benchmark_bo2/recommendation_test_results_bo2.json'

# ── Test scenarios ────────────────────────────────────────────────────────────
TEST_PROFILE = {
    "user_id": "pilot_test_001",
    "name": "Alex",
    "gender": "Women",
    "age": 28,
    "style_preferences": ["casual", "modern", "minimalist"],
    "body_type": "average",
    "preferred_colors": ["black", "white", "navy"],
    "sizes": {"tops": "M", "bottoms": "M", "shoes": "38"},
}

TEST_OCCASIONS = [
    {"occasion": "University", "weather": "mild", "season": "Fall"},
    {"occasion": "Work",       "weather": "cool", "season": "Fall"},
    {"occasion": "Casual",     "weather": "mild", "season": "Spring"},
    {"occasion": "Evening",    "weather": "cool", "season": "Fall"},
]


def run_retrieval_test(collection_name: str, request: dict, profile: dict) -> dict:
    """
    Run retrieval for a single occasion against the specified collection.
    Temporarily overrides COLLECTION_NAME in retrieval_bo2 module.
    NOTE: retrieve_category_candidates_bo2 is in recommender_bo2.py and
    calls search_garments_bo2 which reads retrieval_mod.COLLECTION_NAME.
    We patch the module-level variable; no production files are modified.
    """
    # Save original
    original_name = retrieval_mod.COLLECTION_NAME

    try:
        # Monkey-patch the module-level variable
        retrieval_mod.COLLECTION_NAME = collection_name

        occasion = request.get('occasion', 'Casual')
        season   = request.get('season', 'All season')
        gender   = profile.get('gender', 'Unisex')
        query_text = f"{occasion} fashion outfit {gender.lower()}"

        results = {}

        for category in ['tops', 'bottoms', 'footwear', 'outerwear', 'accessories']:
            try:
                # Call recommender's retrieve_category_candidates_bo2 (patches via retrieval_mod)
                candidates = recommender_mod.retrieve_category_candidates_bo2(
                    category=category,
                    query_text=query_text,
                    gender=gender,
                    season=season,
                    limit=5,
                )
                results[category] = [
                    {
                        'garment_id': c.garment_id,
                        'name': c.name,
                        'category': c.category,
                        'article_type': c.article_type,
                        'color': c.color,
                        'usage': c.usage,
                        'score': round(c.retrieval_score, 4),
                    }
                    for c in (candidates or [])
                ]
            except Exception as e:
                results[category] = {'error': str(e)}

        return results

    finally:
        # Always restore original
        retrieval_mod.COLLECTION_NAME = original_name


def test_collection(collection_name: str) -> dict:
    """Run all test occasions against a collection."""
    print(f"\n{'='*60}")
    print(f"Testing collection: {collection_name}")
    print('='*60)

    test_results = {}
    for req in TEST_OCCASIONS:
        occasion = req['occasion']
        print(f"\n  [{occasion}]")
        try:
            result = run_retrieval_test(collection_name, req, TEST_PROFILE)
            for cat, items in result.items():
                if isinstance(items, list):
                    print(f"    {cat}: {len(items)} candidates")
                    for item in items[:2]:
                        print(f"      - {item.get('name', 'N/A')} ({item.get('color', 'N/A')}) score={item.get('score')}")
                else:
                    print(f"    {cat}: ERROR — {items}")
            test_results[occasion] = result
        except Exception as e:
            print(f"  ERROR for {occasion}: {e}")
            test_results[occasion] = {'error': str(e)}

    return test_results


def compare_collections():
    """Run tests on both collections and produce comparison."""

    # Check pilot exists
    from ai.rag.qdrant_client import qdrant_client
    existing = [c.name for c in qdrant_client.get_collections().collections]

    if PILOT_COLLECTION not in existing:
        print(f"ERROR: Pilot collection '{PILOT_COLLECTION}' does not exist. Run ingest_pilot_bo2.py first.")
        return None

    pilot_info = qdrant_client.get_collection(PILOT_COLLECTION)
    prod_info  = qdrant_client.get_collection(PROD_COLLECTION)
    print(f"Pilot: {pilot_info.points_count} points | Production: {prod_info.points_count} points")

    pilot_results = test_collection(PILOT_COLLECTION)
    prod_results  = test_collection(PROD_COLLECTION)

    # Build comparison
    comparison = {}
    for req in TEST_OCCASIONS:
        occasion = req['occasion']
        p_res = pilot_results.get(occasion, {})
        b_res = prod_results.get(occasion, {})
        comparison[occasion] = {
            'pilot': {
                'categories': {
                    cat: len(v) if isinstance(v, list) else 0
                    for cat, v in p_res.items()
                },
                'total_candidates': sum(
                    len(v) for v in p_res.values() if isinstance(v, list)
                ),
            },
            'baseline': {
                'categories': {
                    cat: len(v) if isinstance(v, list) else 0
                    for cat, v in b_res.items()
                },
                'total_candidates': sum(
                    len(v) for v in b_res.values() if isinstance(v, list)
                ),
            },
        }

    return {
        'pilot_collection': PILOT_COLLECTION,
        'production_collection': PROD_COLLECTION,
        'pilot_points': pilot_info.points_count,
        'production_points': prod_info.points_count,
        'test_profile': TEST_PROFILE,
        'pilot_results': pilot_results,
        'baseline_results': prod_results,
        'comparison': comparison,
    }


def main():
    print("BO2 Phase 3B Pilot — Recommendation Test")
    print(f"Pilot: {PILOT_COLLECTION} | Production: {PROD_COLLECTION}")

    # The retrieval approach: monkey-patch retrieval_mod.COLLECTION_NAME
    import inspect
    sig = inspect.signature(recommender_mod.retrieve_category_candidates_bo2)
    print(f"\nrecommender_bo2.retrieve_category_candidates_bo2 signature: {sig}")
    print("  Strategy: monkey-patch retrieval_mod.COLLECTION_NAME for isolated testing")

    report = compare_collections()
    if report is None:
        print("Test aborted — pilot collection not ready.")
        return

    with open(OUTPUT_PATH, 'w', encoding='utf-8') as f:
        json.dump(report, f, indent=2, ensure_ascii=False)
    print(f"\nResults saved to {OUTPUT_PATH}")

    # Print comparison table
    print("\n=== Coverage Comparison ===")
    print(f"{'Occasion':<12} | {'Pilot Total':>12} | {'Baseline Total':>14}")
    print('-' * 44)
    for occasion, comp in report['comparison'].items():
        p_total = comp['pilot']['total_candidates']
        b_total = comp['baseline']['total_candidates']
        print(f"{occasion:<12} | {p_total:>12} | {b_total:>14}")


if __name__ == '__main__':
    main()
