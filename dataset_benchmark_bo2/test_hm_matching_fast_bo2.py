import pyarrow.parquet as pq, glob, re
from datasets import load_dataset

base = r'C:\Users\PC\.cache\huggingface\hub\datasets--dinhlnd1610--HM-Personalized-Fashion-Recommendations'
pq_files = glob.glob(base + '/**/*.parquet', recursive=True)
df = pq.read_table(pq_files[0]).to_pandas()

# Clean detail_desc for indexing
# We create a lookup dict from normalized detail_desc -> list of df rows
desc_lookup = {}
for idx, r in df.iterrows():
    desc = str(r.get('detail_desc', '') or '').strip().lower()
    # remove punctuation and extra spaces
    clean_desc = re.sub(r'[^a-z0-9 ]', '', desc)
    if clean_desc:
        desc_lookup.setdefault(clean_desc, []).append(r)

print(f"Desc lookup built with {len(desc_lookup)} keys.")

ds = load_dataset('tomytjandra/h-and-m-fashion-caption', split='train', streaming=True)
matched = 0
unmatched = 0
categories_found = {}

# Canonical category mapper
OUTERWEAR_GARMENT_GROUPS = {'Outdoor', 'Dressed'}
OUTERWEAR_PRODUCT_TYPES  = {'Jackets', 'Blazers', 'Coats', 'Waistcoats', 'Suits'}
EXCLUDE_GROUPS  = {'Underwear', 'Nightwear', 'Socks & Tights', 'Swimwear',
                   'Cosmetic', 'Furniture', 'Items', 'Garment Full body',
                   'Unknown', 'Bags', 'Garment and Shoe care', 'Stationery'}
EXCLUDE_GENDER  = {'Baby/Children'}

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

for i, item in enumerate(ds):
    if i >= 100: break
    txt = str(item.get('text', '')).strip().lower()
    clean_txt = re.sub(r'[^a-z0-9 ]', '', txt)
    
    # Try finding any key that is contained in clean_txt or vice versa
    found_row = None
    for clean_desc, rows in desc_lookup.items():
        if len(clean_desc) > 15 and clean_desc in clean_txt:
            # pick best match by color if multiple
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
            
    if found_row is not None:
        matched += 1
        # Check adult + category
        ig = str(found_row.get('index_group_name', ''))
        pg = str(found_row.get('product_group_name', ''))
        if ig not in EXCLUDE_GENDER and pg not in EXCLUDE_GROUPS:
            cat = hm_to_category(found_row)
            if cat:
                categories_found[cat] = categories_found.get(cat, 0) + 1
    else:
        unmatched += 1

print(f"Scanned 100: matched={matched}, unmatched={unmatched}")
print(f"Valid adult categories found in first 100: {categories_found}")
