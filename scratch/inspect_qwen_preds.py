"""Inspect the Qwen predictions file: structure, field names, sample entries, edge cases."""
import json
from pathlib import Path
from collections import Counter

pred_path = Path("dataset_benchmark_bo2/pilot_v3_qwen_predictions_bo2.json")
data = json.loads(pred_path.read_text(encoding="utf-8"))

print(f"Type: {type(data)}")
if isinstance(data, list):
    print(f"Total entries: {len(data)}")
    sample = data[:3]
elif isinstance(data, dict):
    print(f"Keys at top level: {list(data.keys())[:20]}")
    # Try to get the list of predictions
    sample = None
    for k, v in data.items():
        if isinstance(v, list):
            print(f"  Key '{k}' has {len(v)} items")
            if sample is None:
                sample = v[:3]
        else:
            print(f"  Key '{k}': {str(v)[:100]}")

print("\n--- Sample entries (first 3) ---")
if isinstance(data, list):
    for i, entry in enumerate(data[:3]):
        print(f"\n[{i}] keys: {list(entry.keys())}")
        print(json.dumps(entry, indent=2, ensure_ascii=False)[:800])
elif isinstance(data, dict):
    # Print first 3 key-value pairs if dict of garment_id -> prediction
    for i, (k, v) in enumerate(list(data.items())[:3]):
        print(f"\n[{i}] id={k}")
        print(json.dumps(v, indent=2, ensure_ascii=False)[:600])

# Count field presence
print("\n--- Field presence analysis ---")
entries = data if isinstance(data, list) else list(data.values())
field_counter = Counter()
for e in entries:
    if isinstance(e, dict):
        for k in e.keys():
            field_counter[k] += 1
for field, count in sorted(field_counter.items()):
    print(f"  {field}: {count}/{len(entries)}")

# Unique categories, patterns, article_types
cats = Counter()
patterns = Counter()
article_types = Counter()
statuses = Counter()
for e in entries:
    if not isinstance(e, dict):
        continue
    for field in ("category", "predicted_category"):
        v = e.get(field)
        if v:
            cats[str(v)] += 1
    for field in ("pattern", "predicted_pattern"):
        v = e.get(field)
        if v:
            patterns[str(v)] += 1
    for field in ("article_type", "predicted_article_type"):
        v = e.get(field)
        if v:
            article_types[str(v)] += 1
    for field in ("status", "audit_status"):
        v = e.get(field)
        if v:
            statuses[str(v)] += 1

print(f"\n--- Unique categories ({len(cats)}) ---")
for c, n in cats.most_common():
    print(f"  {c}: {n}")

print(f"\n--- Unique patterns ({len(patterns)}) ---")
for p, n in patterns.most_common():
    print(f"  {p}: {n}")

print(f"\n--- Top article_types ({len(article_types)}) ---")
for at, n in article_types.most_common(30):
    print(f"  {at}: {n}")

print(f"\n--- Statuses ---")
for s, n in statuses.most_common():
    print(f"  {s}: {n}")

