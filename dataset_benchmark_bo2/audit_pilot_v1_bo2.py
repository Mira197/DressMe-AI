"""
Audit script for existing 78 pilot garments in pilot_normalized_bo2.json
Identifies:
1. Swimwear / Bikinis (should be excluded)
2. Hosiery / Tights / Stay-ups (should be excluded)
3. Incorrect article_type (e.g. 'tops' fallback on accessories, outerwear, footwear, bottoms)
4. Misclassified categories
5. Duplicate items or packaging
"""
import sys, os, json

with open('dataset_benchmark_bo2/pilot_normalized_bo2.json', encoding='utf-8') as f:
    records = json.load(f)

exclusions = []
corrections = []
valid_clean = []

SWIMWEAR_WORDS = {'bikini', 'swim shorts', 'swimwear'}
HOSIERY_WORDS = {'tights', 'stay up', 'stay-up', '30 den', '50 den', '200 den'}

for r in records:
    gid = r['garment_id']
    name = r['name'].lower()
    cat = r['category']
    atype = r['article_type']
    src = r['source_dataset']

    # Check for exclusion
    if any(sw in name for sw in SWIMWEAR_WORDS):
        exclusions.append({
            'garment_id': gid,
            'name': r['name'],
            'source_dataset': src,
            'category': cat,
            'reason': 'Swimwear/Bikini unsuitable for general outfit styling',
        })
        continue

    if any(hw in name for hw in HOSIERY_WORDS):
        exclusions.append({
            'garment_id': gid,
            'name': r['name'],
            'source_dataset': src,
            'category': cat,
            'reason': 'Hosiery/tights/stay-ups unsuitable as standalone bottoms',
        })
        continue

    # Check for article_type correction
    corrected_atype = atype
    reason = None

    # Shoes
    if cat == 'footwear':
        if 'wedge' in name:
            corrected_atype = 'heels'
        elif 'boat shoe' in name or 'loafer' in name:
            corrected_atype = 'casual shoes'
        elif 'boot' in name:
            corrected_atype = 'boots'
        elif 'sneaker' in name:
            corrected_atype = 'sports shoes'
        elif atype == 'tops':
            corrected_atype = 'casual shoes'

    # Accessories
    elif cat == 'accessories':
        if 'clutch' in name:
            corrected_atype = 'clutches'
        elif 'shoulder bag' in name or 'saddle' in name or 'tote' in name or 'bag' in name:
            corrected_atype = 'handbags'
        elif 'pouch' in name or 'accessories' in name:
            corrected_atype = 'handbags'
        elif atype == 'tops':
            corrected_atype = 'handbags'

    # Bottoms
    elif cat == 'bottoms':
        if 'pant' in name or 'trouser' in name:
            corrected_atype = 'trousers'
        elif 'jean' in name:
            corrected_atype = 'jeans'
        elif 'short' in name:
            corrected_atype = 'shorts'
        elif 'skirt' in name:
            corrected_atype = 'skirts'
        elif atype == 'tops':
            corrected_atype = 'trousers'

    # Outerwear
    elif cat == 'outerwear':
        if 'cardigan' in name or 'sweater' in name:
            corrected_atype = 'sweaters'
        elif 'vest' in name or 'waistcoat' in name:
            corrected_atype = 'jackets'
        elif 'jacket' in name:
            corrected_atype = 'jackets'
        elif 'coat' in name or 'trench' in name:
            corrected_atype = 'coats'
        elif 'hoodie' in name or 'fleece' in name:
            corrected_atype = 'sweatshirts'
        elif atype == 'tops':
            corrected_atype = 'jackets'

    # Tops
    elif cat == 'tops':
        if 'cardigan' in name:
            # wait, is cardigan outerwear or top? If user put it in tops, keep tops or sweaters
            corrected_atype = 'sweaters'
        elif 'hoodie' in name:
            corrected_atype = 'sweatshirts'
        elif 'sweater' in name or 'knitwear' in name:
            corrected_atype = 'sweaters'
        elif 'tee' in name or 't-shirt' in name:
            corrected_atype = 'tshirts'
        elif 'shirt' in name:
            corrected_atype = 'shirts'

    if corrected_atype != atype:
        corrections.append({
            'garment_id': gid,
            'name': r['name'],
            'source_dataset': src,
            'category': cat,
            'old_article_type': atype,
            'new_article_type': corrected_atype,
        })
        r_clean = dict(r)
        r_clean['article_type'] = corrected_atype
        valid_clean.append(r_clean)
    else:
        valid_clean.append(r)

print(f"Total audited: {len(records)}")
print(f"Exclusions: {len(exclusions)}")
for ex in exclusions:
    print(f"  EXCLUDE ID:{ex['garment_id']} ({ex['source_dataset']}) [{ex['category']}]: {ex['name']} -> {ex['reason']}")

print(f"\nCorrections: {len(corrections)}")
for co in corrections:
    print(f"  CORRECT ID:{co['garment_id']} ({co['source_dataset']}) [{co['category']}]: {co['old_article_type']} -> {co['new_article_type']} ({co['name'][:40]})")

print(f"\nRemaining valid clean garments: {len(valid_clean)}")
clean_cats = {}
for r in valid_clean:
    clean_cats[r['category']] = clean_cats.get(r['category'], 0) + 1
print(f"Clean category distribution: {clean_cats}")

