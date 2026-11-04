"""
Phase 3C — Step 4: Comprehensive Outfit Evaluation Across 3 Collections
========================================================================
Compares:
1. Production Baseline: 'dressme_garments_bo2' (919 items)
2. Pilot v1:            'dressme_garments_pilot_bo2' (78 items)
3. Pilot v2:            'dressme_garments_pilot_v2_bo2' (96 items)

Scenarios (4 occasions):
- University (Fall/Winter, Women)
- Work (Fall/Winter, Women)
- Casual (All season, Women)
- Evening (Fall/Winter, Women)

For each collection and scenario:
- Measures category candidate retrieval counts (tops, bottoms, footwear, outerwear, accessories)
- Generates complete outfits using recommend_outfits_bo2()
- Records outfit completion, scores, garments, explanations, chips
- Analyzes why v1 struggled (lack of footwear) and how v2 resolves it
- Saves results to phase3c_outfit_evaluation_bo2.json
"""

import sys, os, json, time
sys.path.insert(0, 'D:/5emeesprit/PI/DressMe-AI')
os.chdir('D:/5emeesprit/PI/DressMe-AI')

from dotenv import load_dotenv
load_dotenv('.env.bo2', override=True)
load_dotenv('.env', override=False)

import ai.stylist_bo2.retrieval_bo2 as retrieval_mod
import ai.stylist_bo2.recommender_bo2 as recommender_mod
from ai.stylist_bo2.profile_bo2 import load_profile_bo2
from ai.stylist_bo2.recommender_bo2 import (
    OutfitRequestBO2,
    recommend_outfits_bo2,
    retrieve_category_candidates_bo2,
)

COLLECTIONS = {
    'baseline_prod': 'dressme_garments_bo2',
    'pilot_v1':      'dressme_garments_pilot_bo2',
    'pilot_v2':      'dressme_garments_pilot_v2_bo2',
}

SCENARIOS = [
    {
        'occasion': 'University',
        'query_text': 'comfortable stylish university outfit autumn neutral colors',
        'season': 'Fall/Winter',
        'gender': 'Women',
        'include_outerwear': True,
        'include_accessory': True,
    },
    {
        'occasion': 'Work',
        'query_text': 'professional smart casual work outfit elegant shoes',
        'season': 'Fall/Winter',
        'gender': 'Women',
        'include_outerwear': True,
        'include_accessory': True,
    },
    {
        'occasion': 'Casual',
        'query_text': 'modern weekend outfit jeans sneakers',
        'season': 'All season',
        'gender': 'Women',
        'include_outerwear': True,
        'include_accessory': True,
    },
    {
        'occasion': 'Evening',
        'query_text': 'elegant evening outfit coordinated accessories',
        'season': 'Fall/Winter',
        'gender': 'Women',
        'include_outerwear': True,
        'include_accessory': True,
    },
]

OUTPUT_JSON = 'dataset_benchmark_bo2/phase3c_outfit_evaluation_bo2.json'


def evaluate_collection(col_key: str, col_name: str, profile) -> dict:
    print(f"\n{'='*70}")
    print(f"Evaluating collection: {col_key} ('{col_name}')")
    print('='*70)

    original_col = retrieval_mod.COLLECTION_NAME
    col_results = {
        'collection_key': col_key,
        'collection_name': col_name,
        'scenarios': {},
        'summary': {
            'total_scenarios': len(SCENARIOS),
            'scenarios_with_complete_outfits': 0,
            'total_outfits_generated': 0,
            'avg_match_percentage': 0.0,
            'avg_final_score': 0.0,
            'avg_visual_harmony': 0.0,
            'avg_color_harmony': 0.0,
            'category_coverage_totals': {
                'tops': 0, 'bottoms': 0, 'footwear': 0, 'outerwear': 0, 'accessories': 0
            },
        }
    }

    all_outfits_scores = []

    try:
        retrieval_mod.COLLECTION_NAME = col_name

        for sc in SCENARIOS:
            occ = sc['occasion']
            print(f"\n  Scenario: [{occ}] query='{sc['query_text']}'")

            # 1. Candidate retrieval breakdown
            cat_candidates = {}
            for cat in ['tops', 'bottoms', 'footwear', 'outerwear', 'accessories']:
                try:
                    cands = retrieve_category_candidates_bo2(
                        category=cat,
                        query_text=sc['query_text'],
                        gender=sc['gender'],
                        season=sc['season'],
                        limit=6,
                    )
                    cat_candidates[cat] = [
                        {
                            'garment_id': c.garment_id,
                            'name': c.name,
                            'category': c.category,
                            'article_type': c.article_type,
                            'color': c.color,
                            'usage': c.usage,
                            'score': round(float(c.retrieval_score), 4),
                            'image_url': c.image_url,
                        }
                        for c in (cands or [])
                    ]
                    col_results['summary']['category_coverage_totals'][cat] += len(cands or [])
                except Exception as e:
                    print(f"    Error retrieving {cat}: {e}")
                    cat_candidates[cat] = []

            print(f"    Candidates: tops={len(cat_candidates['tops'])}, "
                  f"bottoms={len(cat_candidates['bottoms'])}, "
                  f"footwear={len(cat_candidates['footwear'])}, "
                  f"outerwear={len(cat_candidates['outerwear'])}, "
                  f"accessories={len(cat_candidates['accessories'])}")

            # Check missing slots that block recommend_outfits_bo2
            missing_core = []
            if not cat_candidates['tops']:     missing_core.append('tops')
            if not cat_candidates['bottoms']:  missing_core.append('bottoms')
            if not cat_candidates['footwear']: missing_core.append('footwear')

            # 2. Complete outfit recommendation
            req = OutfitRequestBO2(
                occasion=occ,
                query_text=sc['query_text'],
                gender=sc['gender'],
                season=sc['season'],
                include_outerwear=sc['include_outerwear'],
                include_accessory=sc['include_accessory'],
                top_k=3,
            )

            outfits_data = []
            try:
                recs = recommend_outfits_bo2(request=req, profile=profile)
                for rec in recs:
                    rec_dict = {
                        'outfit_id': rec.outfit_id,
                        'title': rec.title,
                        'occasion': rec.occasion,
                        'scores': {
                            'visual_harmony': rec.scores.visual_harmony,
                            'color_harmony': rec.scores.color_harmony,
                            'occasion_suitability': rec.scores.occasion_suitability,
                            'profile_alignment': rec.scores.profile_alignment,
                            'season_suitability': rec.scores.season_suitability,
                            'final_score': rec.scores.final_score,
                            'match_percentage': rec.scores.match_percentage,
                        },
                        'explanation': rec.explanation,
                        'chips': rec.chips,
                        'items': [
                            {
                                'garment_id': it.garment_id,
                                'name': it.name,
                                'category': it.category,
                                'article_type': it.article_type,
                                'color': it.color,
                                'usage': it.usage,
                                'image_url': it.image_url,
                            }
                            for it in rec.items
                        ]
                    }
                    outfits_data.append(rec_dict)
                    all_outfits_scores.append(rec.scores)

                print(f"    Outfits generated: {len(outfits_data)} / 3")
                for idx, o in enumerate(outfits_data):
                    print(f"      Outfit #{idx+1}: {o['title']} | Match: {o['scores']['match_percentage']}% "
                          f"| Items: {len(o['items'])} ({', '.join(it['category'] for it in o['items'])})")
            except Exception as e:
                print(f"    ERROR running recommend_outfits_bo2: {e}")

            if len(outfits_data) > 0:
                col_results['summary']['scenarios_with_complete_outfits'] += 1
                col_results['summary']['total_outfits_generated'] += len(outfits_data)

            col_results['scenarios'][occ] = {
                'candidates_count': {cat: len(items) for cat, items in cat_candidates.items()},
                'candidates_sample': {cat: items[:2] for cat, items in cat_candidates.items()},
                'missing_core_slots': missing_core,
                'outfits_count': len(outfits_data),
                'outfits': outfits_data,
            }

    finally:
        retrieval_mod.COLLECTION_NAME = original_col

    # Compute averages
    if all_outfits_scores:
        col_results['summary']['avg_match_percentage'] = round(
            sum(s.match_percentage for s in all_outfits_scores) / len(all_outfits_scores), 1
        )
        col_results['summary']['avg_final_score'] = round(
            sum(s.final_score for s in all_outfits_scores) / len(all_outfits_scores), 4
        )
        col_results['summary']['avg_visual_harmony'] = round(
            sum(s.visual_harmony for s in all_outfits_scores) / len(all_outfits_scores), 4
        )
        col_results['summary']['avg_color_harmony'] = round(
            sum(s.color_harmony for s in all_outfits_scores) / len(all_outfits_scores), 4
        )

    return col_results


def main():
    print("=== Phase 3C Step 4: Multi-Collection Complete Outfit Evaluation ===\n")
    start_time = time.time()

    profile = load_profile_bo2()
    print(f"User Profile: {profile.name} ({profile.gender}, Style DNA: {profile.style_dna})")

    all_evaluation = {
        'timestamp': time.strftime('%Y-%m-%d %H:%M:%S'),
        'profile': {
            'user_id': profile.user_id,
            'name': profile.name,
            'gender': profile.gender,
            'style_dna': profile.style_dna,
            'preferred_colors': profile.preferred_colors,
        },
        'collections_evaluated': {},
        'comparative_summary': {},
    }

    for col_key, col_name in COLLECTIONS.items():
        res = evaluate_collection(col_key, col_name, profile)
        all_evaluation['collections_evaluated'][col_key] = res

    # Build comparative summary
    comp = {}
    for col_key in COLLECTIONS:
        s = all_evaluation['collections_evaluated'][col_key]['summary']
        comp[col_key] = {
            'collection_name': COLLECTIONS[col_key],
            'scenarios_completed': f"{s['scenarios_with_complete_outfits']}/{s['total_scenarios']}",
            'total_outfits': s['total_outfits_generated'],
            'avg_match_pct': s['avg_match_percentage'],
            'avg_final_score': s['avg_final_score'],
            'avg_visual_harmony': s['avg_visual_harmony'],
            'avg_color_harmony': s['avg_color_harmony'],
            'total_candidates': sum(s['category_coverage_totals'].values()),
            'candidates_per_cat': s['category_coverage_totals'],
        }
    all_evaluation['comparative_summary'] = comp

    with open(OUTPUT_JSON, 'w', encoding='utf-8') as f:
        json.dump(all_evaluation, f, indent=2, ensure_ascii=False)
    print(f"\nEvaluation saved to: {OUTPUT_JSON}")

    # Print summary table
    print("\n" + "="*80)
    print("FINAL COMPARATIVE EVALUATION SUMMARY")
    print("="*80)
    print(f"{'Metric':<32} | {'Prod Baseline':>14} | {'Pilot v1':>12} | {'Pilot v2 (Clean)':>16}")
    print("-" * 80)
    print(f"{'Collection points':<32} | {'919':>14} | {'78':>12} | {'96':>16}")
    print(f"{'Scenarios with complete outfits':<32} | {comp['baseline_prod']['scenarios_completed']:>14} | {comp['pilot_v1']['scenarios_completed']:>12} | {comp['pilot_v2']['scenarios_completed']:>16}")
    print(f"{'Total outfits generated':<32} | {comp['baseline_prod']['total_outfits']:>14} | {comp['pilot_v1']['total_outfits']:>12} | {comp['pilot_v2']['total_outfits']:>16}")
    print(f"{'Average Match %':<32} | {comp['baseline_prod']['avg_match_pct']:>13}% | {comp['pilot_v1']['avg_match_pct']:>11}% | {comp['pilot_v2']['avg_match_pct']:>15}%")
    print(f"{'Average Final Score':<32} | {comp['baseline_prod']['avg_final_score']:>14} | {comp['pilot_v1']['avg_final_score']:>12} | {comp['pilot_v2']['avg_final_score']:>16}")
    print(f"{'Visual Harmony (CLIP)':<32} | {comp['baseline_prod']['avg_visual_harmony']:>14} | {comp['pilot_v1']['avg_visual_harmony']:>12} | {comp['pilot_v2']['avg_visual_harmony']:>16}")
    print(f"{'Color Harmony':<32} | {comp['baseline_prod']['avg_color_harmony']:>14} | {comp['pilot_v1']['avg_color_harmony']:>12} | {comp['pilot_v2']['avg_color_harmony']:>16}")
    print(f"{'Total Candidates Retrieved':<32} | {comp['baseline_prod']['total_candidates']:>14} | {comp['pilot_v1']['total_candidates']:>12} | {comp['pilot_v2']['total_candidates']:>16}")
    print("-" * 80)
    print(f"{'Footwear Candidates':<32} | {comp['baseline_prod']['candidates_per_cat']['footwear']:>14} | {comp['pilot_v1']['candidates_per_cat']['footwear']:>12} | {comp['pilot_v2']['candidates_per_cat']['footwear']:>16}")
    print(f"{'Accessories Candidates':<32} | {comp['baseline_prod']['candidates_per_cat']['accessories']:>14} | {comp['pilot_v1']['candidates_per_cat']['accessories']:>12} | {comp['pilot_v2']['candidates_per_cat']['accessories']:>16}")
    print("=" * 80)
    print(f"\nElapsed time: {time.time() - start_time:.1f}s")
    print("\n[OK] Phase 3C Step 4 complete.")


if __name__ == '__main__':
    main()

