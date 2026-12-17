"""Inspect Evening outfit article types and scores to determine test_13 fix."""
import os, sys
sys.path.insert(0, ".")
os.environ.setdefault("ENV_FILE", ".env.bo2")

from ai.stylist_bo2.recommender_bo2 import RecommenderBO2

rec = RecommenderBO2()
outfits = rec.recommend(occasion="Evening", limit=5)

print(f"Evening outfits returned: {len(outfits)}\n")
for i, outfit in enumerate(outfits):
    score = getattr(outfit.scores, "occasion_suitability", None)
    score_str = f"{score:.3f}" if score is not None else "None"
    print(f"--- Outfit {i+1}  occasion_suitability={score_str} ---")
    for it in outfit.items:
        at = getattr(it, "article_type", None)
        title = getattr(it, "title", None)
        occasions = getattr(it, "occasions", None)
        has_formal = (at or "").lower() in ("heels", "wedge", "blouse", "silk top", "evening dress", "blazer")
        print(f"  article_type={at!r}  has_formal={has_formal}  title={title!r}")
        if occasions:
            print(f"    occasions={occasions}")
    print()

