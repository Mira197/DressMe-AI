"""Deep inspect of nested qwen_prediction fields."""
import json
from pathlib import Path
from collections import Counter

data = json.loads(Path("dataset_benchmark_bo2/pilot_v3_qwen_predictions_bo2.json").read_text(encoding="utf-8"))

# Qwen prediction fields
pred_fields = Counter()
dom_colors = Counter()
sec_colors_all = Counter()
patterns = Counter()
article_types = Counter()
categories = Counter()
children_flags = Counter()
statuses = Counter()
ambiguous_count = 0

for entry in data:
    qp = entry.get("qwen_prediction") or {}
    statuses[entry.get("status", "?")] += 1
    for f in qp.keys():
        pred_fields[f] += 1
    dc = qp.get("dominant_color") or qp.get("canonical_color")
    if dc:
        dom_colors[dc] += 1
    for sc in (qp.get("secondary_colors") or []):
        sec_colors_all[sc] += 1
    pat = qp.get("pattern")
    if pat:
        patterns[pat] += 1
    at = qp.get("article_type")
    if at:
        article_types[at] += 1
    cat = qp.get("category")
    if cat:
        categories[cat] += 1
    icg = qp.get("is_clearly_children_garment")
    children_flags[str(icg)] += 1
    if qp.get("visual_ambiguity_notes"):
        ambiguous_count += 1

print(f"Statuses: {dict(statuses)}")
print(f"\nqwen_prediction sub-fields present:")
for f, n in pred_fields.most_common():
    print(f"  {f}: {n}/1000")

print(f"\nDominant colors ({len(dom_colors)} unique):")
for c, n in dom_colors.most_common(30):
    print(f"  {c}: {n}")

print(f"\nSecondary colors ({len(sec_colors_all)} unique):")
for c, n in sec_colors_all.most_common(20):
    print(f"  {c}: {n}")

print(f"\nPatterns ({len(patterns)} unique):")
for p, n in patterns.most_common():
    print(f"  {p}: {n}")

print(f"\nArticle types ({len(article_types)} unique):")
for at, n in article_types.most_common(40):
    print(f"  {at}: {n}")

print(f"\nCategories ({len(categories)} unique):")
for cat, n in categories.most_common():
    print(f"  {cat}: {n}")

print(f"\nis_clearly_children_garment: {dict(children_flags)}")
print(f"Entries with visual_ambiguity_notes: {ambiguous_count}")

# Check entries where qwen says color changed (stored_color != canonical_color)
color_changes = sum(
    1 for e in data
    if (e.get("stored_color") or "").lower() != ((e.get("qwen_prediction") or {}).get("canonical_color") or "").lower()
)
print(f"\nColor changes (stored != canonical): {color_changes}/1000")

# Show null/None qwen_prediction
no_pred = [e for e in data if not e.get("qwen_prediction")]
print(f"Entries without qwen_prediction: {len(no_pred)}")

