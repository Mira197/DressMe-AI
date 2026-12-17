"""
Test streaming tomytjandra and collecting 50 balanced H&M garments with images.
"""
import sys, os, io, json, re
import pyarrow.parquet as pq, glob
from PIL import Image
from datasets import load_dataset

base = r'C:\Users\PC\.cache\huggingface\hub\datasets--dinhlnd1610--HM-Personalized-Fashion-Recommendations'
pq_files = glob.glob(base + '/**/*.parquet', recursive=True)
df = pq.read_table(pq_files[0]).to_pandas()

# Targets for H&M
TARGETS = {
    'tops': 14,
    'bottoms': 12,
    'footwear': 10,
    'outerwear': 8,
    'accessories': 6,
}

# Exclusion rules
EXCLUDE_GROUPS  = {'Underwear', 'Nightwear', 'Socks & Tights', 'Swimwear',
                   'Cosmetic', 'Furniture', 'Items', 'Garment Full body',
                   'Unknown', 'Bags', 'Garment and Shoe care', 'Stationery', 'Underwear/nightwear'}
EXCLUDE_GENDER  = {'Baby/Children'}

OUTERWEAR_GARMENT_GROUPS = {'Outdoor', 'Dressed'}
OUTERWEAR_PRODUCT_TYPES  = {'Jackets', 'Blazers', 'Coats', 'Waistcoats', 'Suits'}

def hm_to_category(row):
    pg = str(row.get('product_group_name', '') or '')
    gg = str(row.get('garment_group_name', '') or '')
    pt = str(row.get('product_type_name', '') or '')
    if pg == 'Shoes': return 'footwear'
    if pg == 'Accessories': return 'accessories'
    if pg == 'Garment Lower body': return 'bottoms'
    if pg == 'Garment Upper body':
        if gg in OUTERWEAR_GARMENT_GROUPS or pt in OUTERWEAR_PRODUCT_TYPES:
            return 'outerwear'
        return 'tops'
    return None

gender_map = {'Ladieswear': 'Women', 'Menswear': 'Men', 'Divided': 'Unisex', 'Sport': 'Unisex'}

# Build lookup by clean detail_desc
desc_lookup = {}
for idx, r in df.iterrows():
    desc = str(r.get('detail_desc', '') or '').strip().lower()
    clean_desc = re.sub(r'[^a-z0-9 ]', '', desc)
    if clean_desc and len(clean_desc) > 12:
        desc_lookup.setdefault(clean_desc, []).append(r)

print(f"Desc lookup built with {len(desc_lookup)} keys.")

ds = load_dataset('tomytjandra/h-and-m-fashion-caption', split='train', streaming=True)

collected = {cat: [] for cat in TARGETS}
total_needed = sum(TARGETS.values())
scanned = 0

for i, item in enumerate(ds):
    scanned += 1
    if sum(len(v) for v in collected.values()) >= total_needed:
        break
    if scanned > 1200:
        break

    txt = str(item.get('text', '')).strip().lower()
    clean_txt = re.sub(r'[^a-z0-9 ]', '', txt)

    found_row = None
    for clean_desc, rows in desc_lookup.items():
        if clean_desc in clean_txt:
            if len(rows) == 1:
                found_row = rows[0]
            else:
                for r in rows:
                    col = str(r.get('colour_group_name', '')).lower()
                    if col and col in clean_txt:
                        found_row = r
                        break
                if found_row is None:
                    found_row = rows[0]
            break

    if found_row is None:
        continue

    # Filter adult and group
    ig = str(found_row.get('index_group_name', ''))
    pg = str(found_row.get('product_group_name', ''))
    if ig in EXCLUDE_GENDER or pg in EXCLUDE_GROUPS:
        continue

    cat = hm_to_category(found_row)
    if not cat or cat not in TARGETS:
        continue

    if len(collected[cat]) >= TARGETS[cat]:
        continue

    art_id = int(found_row['article_id'])
    # Avoid duplicate article_ids
    existing_ids = {r['original_id'] for sub in collected.values() for r in sub}
    if art_id in existing_ids:
        continue

    record = {
        'garment_id': art_id,
        'original_id': art_id,
        'source_dataset': 'hm',
        'category': cat,
        'prod_name': str(found_row.get('prod_name', '') or ''),
        'product_type_name': str(found_row.get('product_type_name', '') or ''),
        'product_group_name': str(found_row.get('product_group_name', '') or ''),
        'garment_group_name': str(found_row.get('garment_group_name', '') or ''),
        'colour_group_name': str(found_row.get('colour_group_name', '') or ''),
        'index_group_name': ig,
        'section_name': str(found_row.get('section_name', '') or ''),
        'bo2_gender': gender_map.get(ig, 'Unisex'),
        'detail_desc': str(found_row.get('detail_desc', '') or '')[:200],
        'local_filename': f'pilot_hm_{art_id}.jpg',
        '_image': item.get('image'),
    }
    collected[cat].append(record)

    if scanned % 100 == 0:
        cur = {c: len(v) for c, v in collected.items()}
        print(f"Scanned {scanned} | Collected: {cur}")

cur = {c: len(v) for c, v in collected.items()}
print(f"\nFinal after scanning {scanned}: {cur} (Total: {sum(cur.values())})")

