"""
Phase 3C — Step 1: Build Cleaned Catalog + Ashraq Enrichment
=============================================================
1. Load pilot_normalized_bo2.json (78 records)
2. Apply audit: remove 9 excluded, apply 14 article_type corrections => 69 clean records
3. Stream ashraq/fashion-product-images-small for up to 200 items
   - Collect 15 footwear + 12 accessories (no socks, no Boys/Girls)
4. Save images to images_pilot_v2_bo2/
5. Merge and save phase3c_cleaned_catalog_bo2.json
6. Write phase3c_catalog_audit_bo2.md
"""

import sys, os, json, shutil
sys.path.insert(0, 'D:/5emeesprit/PI/DressMe-AI')
os.chdir('D:/5emeesprit/PI/DressMe-AI')

PILOT_JSON       = 'dataset_benchmark_bo2/pilot_normalized_bo2.json'
PILOT_IMG_DIR    = 'dataset_benchmark_bo2/images_pilot_bo2'
V2_IMG_DIR       = 'dataset_benchmark_bo2/images_pilot_v2_bo2'
OUTPUT_JSON      = 'dataset_benchmark_bo2/phase3c_cleaned_catalog_bo2.json'
AUDIT_REPORT     = 'dataset_benchmark_bo2/phase3c_catalog_audit_bo2.md'

SWIMWEAR_WORDS = {'bikini', 'swim shorts', 'swimwear', 'bralette bikini'}
HOSIERY_WORDS  = {'tights', 'stay up', 'stay-up', '30 den', '50 den', '200 den'}

os.makedirs(V2_IMG_DIR, exist_ok=True)

# ---- Step 1: Load pilot records ----
with open(PILOT_JSON, encoding='utf-8') as f:
    records = json.load(f)
print(f"Loaded {len(records)} records from pilot_normalized_bo2.json")

# ---- Step 2: Apply audit ----
exclusions = []
corrections = []
valid_clean = []

for r in records:
    gid  = r['garment_id']
    name = r['name'].lower()
    cat  = r['category']
    atype = r['article_type']
    src  = r.get('source_dataset', '')

    # Exclusions
    if any(sw in name for sw in SWIMWEAR_WORDS):
        exclusions.append({'garment_id': gid, 'name': r['name'], 'source_dataset': src,
                           'category': cat, 'reason': 'Swimwear/Bikini'})
        continue
    if any(hw in name for hw in HOSIERY_WORDS):
        exclusions.append({'garment_id': gid, 'name': r['name'], 'source_dataset': src,
                           'category': cat, 'reason': 'Hosiery/Tights'})
        continue

    # Article type corrections
    corrected_atype = atype

    if cat == 'footwear':
        if 'wedge' in name:                corrected_atype = 'heels'
        elif 'boat shoe' in name or 'loafer' in name: corrected_atype = 'casual shoes'
        elif 'boot' in name:               corrected_atype = 'boots'
        elif 'sneaker' in name:            corrected_atype = 'sports shoes'
        elif atype == 'tops':              corrected_atype = 'casual shoes'
    elif cat == 'accessories':
        if 'clutch' in name:               corrected_atype = 'clutches'
        elif any(w in name for w in ('shoulder bag','saddle','tote','bag')): corrected_atype = 'handbags'
        elif atype == 'tops':              corrected_atype = 'handbags'
    elif cat == 'bottoms':
        if 'pant' in name or 'trouser' in name: corrected_atype = 'trousers'
        elif 'jean' in name:               corrected_atype = 'jeans'
        elif 'short' in name:              corrected_atype = 'shorts'
        elif 'skirt' in name:              corrected_atype = 'skirts'
        elif atype == 'tops':              corrected_atype = 'trousers'
    elif cat == 'outerwear':
        if 'cardigan' in name or 'sweater' in name: corrected_atype = 'sweaters'
        elif 'vest' in name or 'waistcoat' in name: corrected_atype = 'jackets'
        elif 'jacket' in name:             corrected_atype = 'jackets'
        elif 'coat' in name or 'trench' in name: corrected_atype = 'coats'
        elif 'hoodie' in name or 'fleece' in name: corrected_atype = 'sweatshirts'
        elif atype == 'tops':              corrected_atype = 'jackets'
    elif cat == 'tops':
        if 'cardigan' in name:             corrected_atype = 'sweaters'
        elif 'hoodie' in name:             corrected_atype = 'sweatshirts'
        elif 'sweater' in name or 'knitwear' in name: corrected_atype = 'sweaters'
        elif 'tee' in name or 't-shirt' in name: corrected_atype = 'tshirts'
        elif 'shirt' in name:              corrected_atype = 'shirts'

    r_clean = dict(r)
    if corrected_atype != atype:
        corrections.append({
            'garment_id': gid, 'name': r['name'], 'source_dataset': src,
            'category': cat, 'old_article_type': atype, 'new_article_type': corrected_atype,
        })
        r_clean['article_type'] = corrected_atype

    valid_clean.append(r_clean)

print(f"Exclusions: {len(exclusions)}")
print(f"Corrections: {len(corrections)}")
print(f"Valid clean records: {len(valid_clean)}")
cat_dist = {}
for r in valid_clean:
    cat_dist[r['category']] = cat_dist.get(r['category'], 0) + 1
print(f"Clean category distribution: {cat_dist}")


# ---- Step 3: Stream ashraq for footwear/accessories ----
print("\nStreaming ashraq/fashion-product-images-small for footwear/accessories...")

GENDER_MAP = {'Men': 'Men', 'Women': 'Women', 'Unisex': 'Unisex'}
SEASON_MAP = {
    'Summer': 'Spring/Summer', 'Spring': 'Spring/Summer',
    'Winter': 'Fall/Winter', 'Fall': 'Fall/Winter',
    'Summer Spring Winter Fall': 'All season', 'nan': 'All season', '': 'All season',
}
USAGE_MAP = {
    'Casual': 'Casual', 'Formal': 'Formal', 'Sports': 'Sports',
    'Smart Casual': 'Casual', 'Ethnic': 'Casual', 'Home': 'Casual',
    'Travel': 'Casual',
}


def classify_ashraq(item):
    master  = str(item.get('masterCategory', '')).lower()
    sub     = str(item.get('subCategory', '')).lower()
    article = str(item.get('articleType', '')).lower()
    if master == 'footwear' or sub in ('shoes', 'sandal', 'flip flops'):
        return 'footwear'
    if master == 'accessories' and article not in ('socks',):
        return 'accessories'
    return None


def normalize_ashraq(item, ashraq_category):
    ashraq_id  = int(item['id'])
    garment_id = 800_000_000 + ashraq_id
    gender_raw = str(item.get('gender', ''))
    gender     = GENDER_MAP.get(gender_raw, None)
    if gender is None:
        return None   # skip Boys/Girls/unknown
    season_raw = str(item.get('season', ''))
    season     = SEASON_MAP.get(season_raw, 'All season')
    usage_raw  = str(item.get('usage', ''))
    usage      = USAGE_MAP.get(usage_raw, 'Casual')
    article_raw = str(item.get('articleType', '')).lower()

    # Map article_type
    ARTICLE_MAP = {
        'casual shoes': 'casual shoes', 'formal shoes': 'formal shoes',
        'sports shoes': 'sports shoes', 'flip flops': 'flip flops',
        'sandals': 'sandals', 'heels': 'heels', 'boots': 'boots',
        'handbags': 'handbags', 'belts': 'belts', 'watches': 'watches',
        'scarves': 'scarves', 'sunglasses': 'sunglasses', 'jewellery': 'jewellery',
        'wallets': 'wallets', 'backpacks': 'handbags', 'clutches': 'clutches',
        'sports sandals': 'sandals', 'flats': 'flats', 'mules': 'heels',
    }
    article_type = ARTICLE_MAP.get(article_raw, article_raw)

    # Subcategory
    if ashraq_category == 'footwear':
        subcategory = 'shoes'
    else:
        subcategory = 'bags' if 'bag' in article_type or article_type == 'clutches' else 'accessories'

    return {
        'garment_id':          garment_id,
        'original_id':         str(ashraq_id),
        'name':                str(item.get('productDisplayName', '')),
        'category':            ashraq_category,
        'subcategory':         subcategory,
        'article_type':        article_type,
        'color':               str(item.get('baseColour', '')).lower(),
        'gender':              gender,
        'season':              season,
        'usage':               usage,
        'image_url':           '',  # filled after Cloudinary upload
        'source_dataset':      'myntra_ashraq',
        'brand':               str(item.get('brandName', '')),
        'metadata_confidence': 'high',
        'local_filename':      f'pilot_v2_ashraq_{ashraq_id}.jpg',
    }


# Stream dataset
try:
    from datasets import load_dataset
    ds = load_dataset('ashraq/fashion-product-images-small', split='train', streaming=True)
except Exception as e:
    print(f"ERROR loading ashraq dataset: {e}")
    ds = None

ashraq_enrichment = []
footwear_count    = 0
accessories_count = 0
TARGET_FOOTWEAR   = 15
TARGET_ACCESSORIES = 12
MAX_STREAM        = 300
scanned           = 0
EXCLUDE_ARTICLE_TYPES = {'socks', 'deodorant', 'fragrance', 'nail polish', 'lipstick'}

if ds is not None:
    for item in ds:
        scanned += 1
        if scanned > MAX_STREAM:
            break
        if footwear_count >= TARGET_FOOTWEAR and accessories_count >= TARGET_ACCESSORIES:
            break

        gender_raw = str(item.get('gender', ''))
        if gender_raw in ('Boys', 'Girls'):
            continue

        article_raw = str(item.get('articleType', '')).lower()
        if article_raw in EXCLUDE_ARTICLE_TYPES:
            continue

        ashraq_cat = classify_ashraq(item)
        if ashraq_cat is None:
            continue

        # Check we still need this category
        if ashraq_cat == 'footwear' and footwear_count >= TARGET_FOOTWEAR:
            continue
        if ashraq_cat == 'accessories' and accessories_count >= TARGET_ACCESSORIES:
            continue

        # Check for duplicate garment_id
        ashraq_id  = int(item['id'])
        garment_id = 800_000_000 + ashraq_id
        if any(r['garment_id'] == garment_id for r in ashraq_enrichment):
            continue

        normed = normalize_ashraq(item, ashraq_cat)
        if normed is None:
            continue

        # Save image
        img_obj = item.get('image')
        if img_obj is None:
            print(f"  No image for ashraq ID {ashraq_id}, skipping")
            continue

        local_path = os.path.join(V2_IMG_DIR, normed['local_filename'])
        try:
            img_obj.convert('RGB').save(local_path, 'JPEG', quality=90)
        except Exception as e:
            print(f"  Image save error for {ashraq_id}: {e}")
            continue

        ashraq_enrichment.append(normed)
        if ashraq_cat == 'footwear':
            footwear_count += 1
        else:
            accessories_count += 1
        print(f"  [{ashraq_cat}] {normed['name'][:50]} (ID {garment_id}) [{normed['gender']}]")

print(f"\nAshraq enrichment: {len(ashraq_enrichment)} items ({footwear_count} footwear, {accessories_count} accessories)")
print(f"Scanned {scanned} ashraq items")

# ---- Step 4: Merge and save ----
all_records = valid_clean + ashraq_enrichment
print(f"\nTotal merged records: {len(all_records)}")
final_cat_dist = {}
for r in all_records:
    final_cat_dist[r['category']] = final_cat_dist.get(r['category'], 0) + 1
print(f"Final category distribution: {final_cat_dist}")

with open(OUTPUT_JSON, 'w', encoding='utf-8') as f:
    json.dump(all_records, f, indent=2, ensure_ascii=False)
print(f"Saved cleaned catalog to {OUTPUT_JSON}")

# ---- Step 5: Copy existing pilot images to v2 dir ----
print("\nCopying existing pilot images to images_pilot_v2_bo2/...")
copied = 0
for r in valid_clean:
    src_file = os.path.join(PILOT_IMG_DIR, r.get('local_filename', ''))
    if os.path.exists(src_file):
        dst_file = os.path.join(V2_IMG_DIR, r.get('local_filename', ''))
        if not os.path.exists(dst_file):
            shutil.copy2(src_file, dst_file)
            copied += 1
print(f"  Copied {copied} images from pilot v1 to v2 directory")

total_v2_images = len(os.listdir(V2_IMG_DIR))
print(f"  Total images in {V2_IMG_DIR}: {total_v2_images}")

# ---- Step 6: Write audit markdown ----
audit_lines = [
    "# Phase 3C — Audit du Catalogue Pilote v1",
    "",
    "## Statistiques avant/apres nettoyage",
    "",
    "| Metrique | v1 (pilote original) | v2 (nettoye + enrichi) |",
    "|----------|---------------------|------------------------|",
    f"| Total vetements | 78 | {len(all_records)} |",
    f"| Exclusions appliquees | - | {len(exclusions)} |",
    f"| Corrections article_type | - | {len(corrections)} |",
    f"| Enrichissements ashraq | - | {len(ashraq_enrichment)} |",
    "",
    "## Distribution par categorie",
    "",
    "| Categorie | v1 | v2 |",
    "|-----------|----|----|",
]
v1_dist = {'tops': 26, 'bottoms': 15, 'footwear': 2, 'outerwear': 20, 'accessories': 6}
for cat in ['tops', 'bottoms', 'outerwear', 'accessories', 'footwear']:
    audit_lines.append(f"| {cat} | {v1_dist.get(cat, 0)} | {final_cat_dist.get(cat, 0)} |")

audit_lines += [
    "",
    "## Garments exclus (9 en v1)",
    "",
    "| garment_id | Nom | Dataset | Categorie | Raison |",
    "|------------|-----|---------|-----------|--------|",
]
for ex in exclusions:
    audit_lines.append(f"| {ex['garment_id']} | {ex['name'][:50]} | {ex['source_dataset']} | {ex['category']} | {ex['reason']} |")

audit_lines += [
    "",
    "## Corrections article_type",
    "",
    "| garment_id | Nom | Dataset | Categorie | Ancien | Nouveau |",
    "|------------|-----|---------|-----------|--------|---------|",
]
for co in corrections:
    audit_lines.append(f"| {co['garment_id']} | {co['name'][:40]} | {co['source_dataset']} | {co['category']} | {co['old_article_type']} | {co['new_article_type']} |")

audit_lines += [
    "",
    "## Enrichissement ashraq (nouveaux vetements)",
    "",
    "| garment_id | Nom | Categorie | article_type | Genre | Couleur |",
    "|------------|-----|-----------|-------------|-------|---------|",
]
for en in ashraq_enrichment:
    audit_lines.append(f"| {en['garment_id']} | {en['name'][:45]} | {en['category']} | {en['article_type']} | {en['gender']} | {en['color']} |")

audit_lines += [
    "",
    f"Total final catalogue v2: **{len(all_records)} vetements**",
    f"Images disponibles: {total_v2_images}",
    "",
    "## Conclusion",
    "",
    "Le nettoyage et l'enrichissement ont permis d'obtenir un catalogue plus equilibre,",
    "avec une couverture amelioree des chaussures et accessoires.",
    "Les categories footwear et accessories sont desormais bien representees pour les tests de tenues completes.",
]

with open(AUDIT_REPORT, 'w', encoding='utf-8') as f:
    f.write('\n'.join(audit_lines))
print(f"\nAudit report saved: {AUDIT_REPORT}")
print("\n[OK] Phase 3C Step 1 complete.")

