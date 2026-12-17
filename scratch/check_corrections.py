import json
from collections import Counter

with open('dataset_benchmark_bo2/pilot_v3_proposed_corrections_bo2.json', encoding='utf-8') as f:
    corrections = json.load(f)

print('Total proposed correction entries:', len(corrections))
fields = Counter(c['field'] for c in corrections)
print('Fields:', dict(fields))
methods = Counter(c['method'] for c in corrections)
print('Methods:', dict(methods))

color_corrs = [c for c in corrections if c['field'] == 'color']
print('\nColor corrections proposed (rule-based title mismatch):')
for c in color_corrs:
    print(f"  ID {c['garment_id']}: '{c['name']}' -> {c['old_value']} => {c['new_value']} ({c['method']})")

age_corrs = [c for c in corrections if c['field'] == 'age_group']
print(f'\nAge group (Children) corrections proposed: {len(age_corrs)}')
for c in age_corrs[:5]:
    print(f"  ID {c['garment_id']}: '{c['name']}' -> {c['old_value']} => {c['new_value']}")

