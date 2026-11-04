import json

with open("dataset_benchmark_bo2/phase3d_test_results_bo2.json", encoding="utf-8") as f:
    d = json.load(f)

print("=== QDRANT SAFETY ===")
for col, info in d["qdrant_safety"].items():
    print(f"  {col}: {info['points']} points (expected: {info['expected']}, ok: {info['ok']})")

print("\n=== SCENARIO MATRIX ===")
for occ, modes in d["scenario_matrix"].items():
    print(f"\nOccasion: {occ}")
    for mode, data in modes.items():
        print(f"  Mode: {mode:12} | Outfits: {data['outfits_count']} | Complete: {data['complete_outfits']} | "
              f"Diverse: {data['silhouettes_diverse']} | Avg Match: {data['avg_match_percent']}% | "
              f"Final Score: {data['avg_final_score']:.4f} | Sources: {dict(data['source_distribution'])}")

print("\n=== OVERALL COMPARISON ===")
for mode in ["production", "pilot_v2", "hybrid"]:
    scores = [d["scenario_matrix"][occ][mode]["avg_match_percent"] for occ in d["scenario_matrix"]]
    final_scores = [d["scenario_matrix"][occ][mode]["avg_final_score"] for occ in d["scenario_matrix"]]
    print(f"  {mode:12} -> Mean Match%: {sum(scores)/len(scores):.2f}% | Mean Final Score: {sum(final_scores)/len(final_scores):.4f}")

