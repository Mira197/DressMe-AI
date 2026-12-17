import json
from collections import Counter

with open('dataset_benchmark_bo2/pilot_v3_proposed_corrections_bo2.json', encoding='utf-8') as f:
    corrections = json.load(f)

# Group by garment_id
from collections import defaultdict
by_gid = defaultdict(dict)
for c in corrections:
    by_gid[c['garment_id']][c['field']] = (c['old_value'], c['new_value'])
    by_gid[c['garment_id']]['name'] = c['name']

print(f"Total garments with proposals: {len(by_gid)}")

# Check for casual staples assigned Work or Formal or Elegant
casual_words = ["jogger", "sweatpant", "track pant", "hoodie", "sweatshirt", "t-shirt", "tshirt", "t shirt", "tank top", "flip flop", "slide"]
suspicious = []
for gid, data in by_gid.items():
    name = data.get('name', '').lower()
    usage = data.get('usage', (None, None))[1]
    occasions = data.get('occasions', (None, None))[1] or []
    styles = data.get('style_tags', (None, None))[1] or []
    
    is_casual = any(w in name for w in casual_words)
    has_work = usage == 'Work' or 'Work' in occasions or 'Formal' in occasions
    has_elegant = 'Elegant' in styles or 'Classic' in styles
    
    if is_casual and (has_work or has_elegant):
        suspicious.append({
            'id': gid,
            'name': data.get('name'),
            'usage': usage,
            'occasions': occasions,
            'styles': styles
        })

print(f"\nSuspicious casual staples assigned Work/Formal/Elegant: {len(suspicious)}")
for s in suspicious[:15]:
    print(f"  ID {s['id']}: '{s['name']}' -> usage={s['usage']}, occ={s['occasions']}, styles={s['styles']}")

