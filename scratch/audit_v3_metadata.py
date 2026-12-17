"""
Phase 5.1: Full Pilot V3 metadata audit script.
Analyses all 1000 garments without modifying anything.
"""
import sys, json
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from dotenv import load_dotenv
load_dotenv('.env')
load_dotenv('.env.bo2')

from ai.rag.qdrant_client import qdrant_client
from collections import Counter

# ---- Load all records ----
all_records = []
offset = None
while True:
    records, next_offset = qdrant_client.scroll(
        'dressme_garments_pilot_v3_bo2',
        offset=offset,
        limit=200,
        with_payload=True,
        with_vectors=False
    )
    all_records.extend(records)
    if next_offset is None:
        break
    offset = next_offset

print(f"Total records: {len(all_records)}")

# ---- Color distribution ----
colors = Counter(r.payload.get('color','') for r in all_records)
print("\nTop 20 colors (by frequency):")
for c, n in colors.most_common(20):
    print(f"  {c}: {n}")

# ---- Source-specific color breakdown ----
zoo = [r for r in all_records if r.payload.get('source_dataset') == 'zooclaw']
hm  = [r for r in all_records if r.payload.get('source_dataset') == 'hm']
print(f"\nZooClaw records: {len(zoo)}")
zoo_colors = Counter(r.payload.get('color','') for r in zoo)
for c, n in zoo_colors.most_common(15):
    print(f"  {c}: {n}")

print(f"\nH&M records: {len(hm)}")
hm_colors = Counter(r.payload.get('color','') for r in hm)
for c, n in hm_colors.most_common(15):
    print(f"  {c}: {n}")

# ---- Children/age-specific detection ----
print("\n--- Potential children/age-specific items ---")
child_kw = ['kid', 'child', 'children', 'baby', 'girl', 'boy', 'toddler', 'yrs', 'yr ', 'junior', 'molo', 'mini me', 'girls', 'boys', 'kinder', 'enfant', 'fille', 'garcon']
child_found = []
for r in all_records:
    name = r.payload.get('name', '').lower()
    brand = r.payload.get('brand', '').lower()
    art = r.payload.get('article_type', '').lower()
    if any(kw in name for kw in child_kw) or 'molo' == brand:
        child_found.append(r)
        print(f"  ID={r.id} | name={r.payload.get('name')} | brand={r.payload.get('brand')} | color={r.payload.get('color')} | src={r.payload.get('source_dataset')}")

print(f"\nTotal potential children's items: {len(child_found)}")

# ---- Color accuracy issues: ZooClaw items labeled Black ----
# Collect ZooClaw items where color='Black' and name suggests otherwise
suspicious_black = []
warm_words = ['beige', 'camel', 'ecru', 'cream', 'ivory', 'taupe', 'nude', 'mauve', 'blush', 'sand', 'tan', 'brown', 'chocolate', 'rust', 'terracotta', 'khaki', 'olive', 'white', 'grey', 'gray', 'pink', 'red', 'blue', 'green', 'yellow', 'orange', 'purple', 'lilac', 'lavender', 'navy']
for r in zoo:
    color = (r.payload.get('color') or '').lower()
    name = (r.payload.get('name') or '').lower()
    if color == 'black':
        if any(w in name for w in warm_words):
            suspicious_black.append(r)

print(f"\n--- ZooClaw items labeled Black but name suggests different color: {len(suspicious_black)} ---")
for r in suspicious_black[:20]:
    print(f"  ID={r.id} | name={r.payload.get('name')} | color={r.payload.get('color')}")

# ---- Overall color count where Black dominates ----
print(f"\n--- Color 'Black' breakdown by source ---")
zoo_black = sum(1 for r in zoo if r.payload.get('color') == 'Black')
hm_black  = sum(1 for r in hm  if r.payload.get('color') == 'Black')
print(f"  ZooClaw Black: {zoo_black}/{len(zoo)} = {zoo_black/len(zoo)*100:.1f}%")
print(f"  H&M Black:     {hm_black}/{len(hm)} = {hm_black/len(hm)*100:.1f}%")

# ---- Occasion diversity ----
all_occasions = Counter()
for r in all_records:
    for occ in r.payload.get('occasions', []):
        all_occasions[occ] += 1
print(f"\n--- Occasions distribution (across all 1000) ---")
for occ, n in all_occasions.most_common():
    print(f"  {occ}: {n}")

# ---- Usage field distribution ----
usages = Counter(r.payload.get('usage','') for r in all_records)
print(f"\n--- Usage distribution ---")
for u, n in usages.most_common():
    print(f"  {u}: {n}")

# ---- Article type distribution ----
art_types = Counter(r.payload.get('article_type','') for r in all_records)
print(f"\n--- Article type distribution ---")
for a, n in art_types.most_common(30):
    print(f"  {a}: {n}")

# ---- ZooClaw items: missing name info ----
no_name = [r for r in all_records if not r.payload.get('name')]
print(f"\n--- Records with missing name: {len(no_name)} ---")

# ---- Write full payload sample to file for inspection ----
sample = [dict(id=r.id, **r.payload) for r in all_records[:200]]
with open('scratch/v3_payload_sample_200.json', 'w', encoding='utf-8') as f:
    json.dump(sample, f, indent=2, ensure_ascii=False, default=str)
print("\nWrote scratch/v3_payload_sample_200.json (first 200 records)")

