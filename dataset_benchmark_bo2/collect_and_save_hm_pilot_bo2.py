"""
BO2 Phase 3B Pilot — Collect and Save Authentic H&M Pilot Garments & Images
==========================================================================
Streams the first ~1200 rows of tomytjandra/h-and-m-fashion-caption.
Matches each item against H&M articles.parquet metadata (98% match rate).
Collects:
- tops: 14
- bottoms: 12
- outerwear: 8
- accessories: 6
Total: 40 H&M garments.

Saves each image directly to dataset_benchmark_bo2/images_pilot_bo2/pilot_hm_{article_id}.jpg.
Updates dataset_benchmark_bo2/pilot_selection_bo2.json with:
44 ZooClaw + 40 H&M = 84 total pilot garments.
"""
import sys, os, io, json, re
import pyarrow.parquet as pq, glob
from PIL import Image
from datasets import load_dataset

SELECTION_PATH = 'dataset_benchmark_bo2/pilot_selection_bo2.json'
PILOT_IMG_DIR  = 'dataset_benchmark_bo2/images_pilot_bo2'
os.makedirs(PILOT_IMG_DIR, exist_ok=True)

# 1. Load existing ZooClaw items from pilot_selection_bo2.json
with open(SELECTION_PATH, 'r', encoding='utf-8') as f:
    existing_items = json.load(f)

zoo_items = [x for x in existing_items if x.get('source_dataset') == 'zooclaw']
print(f"Loaded {len(zoo_items)} existing ZooClaw items.")

# Verify ZooClaw images in PILOT_IMG_DIR
zoo_verified = 0
for item in zoo_items:
    img_path = os.path.join(PILOT_IMG_DIR, item['local_filename'])
    if os.path.exists(img_path):
        zoo_verified += 1
print(f"ZooClaw images verified on disk: {zoo_verified}/{len(zoo_items)}")

# 2. Setup H&M metadata lookup
base = r'C:\Users\PC\.cache\huggingface\hub\datasets--dinhlnd1610--HM-Personalized-Fashion-Recommendations'
pq_files = glob.glob(base + '/**/*.parquet', recursive=True)
df = pq.read_table(pq_files[0]).to_pandas()

TARGETS = {
    'tops': 14,
    'bottoms': 12,
    'outerwear': 8,
    'accessories': 6,
}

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

desc_lookup = {}
for idx, r in df.iterrows():
    desc = str(r.get('detail_desc', '') or '').strip().lower()
    clean_desc = re.sub(r'[^a-z0-9 ]', '', desc)
    if clean_desc and len(clean_desc) > 12:
        desc_lookup.setdefault(clean_desc, []).append(r)

print(f"Desc lookup built with {len(desc_lookup)} keys.")

# 3. Stream tomytjandra and collect + save images
ds = load_dataset('tomytjandra/h-and-m-fashion-caption', split='train', streaming=True)

collected = {cat: [] for cat in TARGETS}
total_needed = sum(TARGETS.values())
saved_hm_items = []
saved_images = 0

print("Streaming tomytjandra and saving images...")
for i, item in enumerate(ds):
    if sum(len(v) for v in collected.values()) >= total_needed:
        break
    if i > 1500:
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
    existing_ids = {r['original_id'] for r in saved_hm_items}
    if art_id in existing_ids:
        continue

    # Image processing and save
    img = item.get('image')
    if img is None:
        continue

    if not isinstance(img, Image.Image):
        try:
            img = Image.open(io.BytesIO(img))
        except Exception:
            continue

    filename = f"pilot_hm_{art_id}.jpg"
    filepath = os.path.join(PILOT_IMG_DIR, filename)
    try:
        img.convert('RGB').save(filepath, 'JPEG', quality=92)
        saved_images += 1
    except Exception as e:
        print(f"Error saving image {filename}: {e}")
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
        'local_filename': filename,
    }
    collected[cat].append(record)
    saved_hm_items.append(record)

    if saved_images % 10 == 0:
        cur = {c: len(v) for c, v in collected.items()}
        print(f"  Saved {saved_images} images | Current: {cur}")

cur = {c: len(v) for c, v in collected.items()}
print(f"\nFinal H&M Collection: {cur} (Total: {len(saved_hm_items)} items, {saved_images} images saved)")

# 4. Merge ZooClaw + H&M and update selection
all_pilot_items = zoo_items + saved_hm_items
print(f"Total pilot garments: {len(all_pilot_items)} ({len(zoo_items)} ZooClaw + {len(saved_hm_items)} H&M)")

with open(SELECTION_PATH, 'w', encoding='utf-8') as f:
    json.dump(all_pilot_items, f, indent=2, ensure_ascii=False)

print(f"Updated {SELECTION_PATH} successfully!")

