"""
BO2 Phase 3B Pilot — Step 3: Normalize Metadata to BO2 Schema
=============================================================
Reads pilot_selection_bo2.json and produces normalized records
matching the exact BO2 Qdrant payload schema.

Also:
- Infers ZooClaw colors using CLIP zero-shot (15 color prompts)
- Infers season/usage conservatively from article_type + brand
- Updates local_filename with correct pilot image path
- Validates all mandatory fields
- Saves to pilot_normalized_bo2.json

NOTE: image_url is left empty (set in Step 4 after Cloudinary upload).
"""

import sys, os, io, json, re
sys.path.insert(0, 'd:/5emeesprit/PI/DressMe-AI')

import torch
from PIL import Image
from transformers import CLIPModel, CLIPProcessor

SELECTION_PATH   = 'dataset_benchmark_bo2/pilot_selection_bo2.json'
PILOT_IMG_DIR    = 'dataset_benchmark_bo2/images_pilot_bo2'
OUTPUT_PATH      = 'dataset_benchmark_bo2/pilot_normalized_bo2.json'

# ── Color labels for CLIP zero-shot ─────────────────────────────────────────
COLOR_PROMPTS = [
    'a black garment', 'a white garment', 'a navy blue garment',
    'a dark blue garment', 'a light blue garment', 'a grey garment',
    'a beige garment', 'a brown garment', 'a red garment', 'a pink garment',
    'a green garment', 'a yellow garment', 'a orange garment',
    'a purple garment', 'a multicolor garment',
]
COLOR_NAMES = [
    'Black', 'White', 'Navy Blue', 'Dark Blue', 'Light Blue', 'Grey',
    'Beige', 'Brown', 'Red', 'Pink', 'Green', 'Yellow', 'Orange',
    'Purple', 'Multicolor',
]

# ── Article type keyword extraction from ZooClaw title ───────────────────────
ARTICLE_TYPE_KEYWORDS = {
    'tshirts':        ['t-shirt', 'tshirt', 'tee', 't shirt'],
    'shirts':         ['shirt', 'button-down', 'button down', 'oxford', 'chambray'],
    'tops':           ['top', 'blouse', 'tank', 'camisole', 'halter', 'crop'],
    'sweatshirts':    ['sweatshirt', 'pullover', 'hoodie', 'hoody', 'fleece'],
    'sweaters':       ['sweater', 'knitwear', 'knit', 'jumper', 'cardigan', 'turtleneck'],
    'blazers':        ['blazer', 'suit jacket'],
    'jackets':        ['jacket', 'bomber', 'windbreaker', 'anorak', 'parka'],
    'coats':          ['coat', 'overcoat', 'trench', 'peacoat'],
    'jeans':          ['jeans', 'denim'],
    'trousers':       ['trousers', 'pants', 'slacks', 'chinos', 'khakis'],
    'track pants':    ['track pants', 'sweatpants', 'joggers', 'jogger'],
    'shorts':         ['shorts', 'bermuda'],
    'skirts':         ['skirt', 'mini skirt', 'midi skirt'],
    'casual shoes':   ['sneakers', 'trainers', 'canvas shoes', 'loafers'],
    'sports shoes':   ['running shoes', 'athletic shoes', 'sport shoes'],
    'boots':          ['boots', 'ankle boots', 'chelsea boots', 'combat boots'],
    'heels':          ['heels', 'pumps', 'stilettos'],
    'sandals':        ['sandals', 'slides', 'flip flops'],
    'handbags':       ['handbag', 'tote', 'shoulder bag', 'purse'],
    'backpacks':      ['backpack', 'rucksack'],
    'belts':          ['belt'],
    'scarves':        ['scarf', 'scarves', 'shawl'],
    'sunglasses':     ['sunglasses', 'shades'],
    'watches':        ['watch', 'watches'],
}

# ── Season heuristics ─────────────────────────────────────────────────────────
WINTER_ARTICLES  = {'coats', 'sweaters', 'sweatshirts', 'jackets', 'boots'}
SUMMER_ARTICLES  = {'shorts', 'sandals', 'heels', 'skirts'}
WINTER_KEYWORDS  = ['coat', 'wool', 'fleece', 'puffer', 'down', 'thermal', 'winter', 'warm']
SUMMER_KEYWORDS  = ['linen', 'cotton', 'summer', 'beach', 'tropical', 'swim']

# ── Usage heuristics ─────────────────────────────────────────────────────────
FORMAL_ARTICLES  = {'blazers', 'coats'}
SPORTS_ARTICLES  = {'track pants', 'sports shoes'}
FORMAL_KEYWORDS  = ['formal', 'suit', 'office', 'business', 'professional']
SPORTS_KEYWORDS  = ['sport', 'athletic', 'running', 'gym', 'workout']

# ── H&M garment_group → outerwear / tops disambiguation ─────────────────────
HM_SECTION_TO_USAGE = {
    'Suiting': 'Formal', 'Denim': 'Casual', 'Outdoor': 'Casual',
    'Jersey': 'Casual', 'Knitwear': 'Casual', 'Blouses': 'Casual',
    'Shirts': 'Casual', 'Active': 'Sports', 'Sportswear': 'Sports',
}

# ── H&M product_type → article_type mapping ──────────────────────────────────
HM_TYPE_NORMALIZE = {
    'T-shirt': 'tshirts', 'T-shirts': 'tshirts', 'Tops': 'tops',
    'Blouse': 'tops', 'Shirt': 'shirts', 'Dress': 'tops',
    'Sweater': 'sweaters', 'Cardigan': 'sweaters', 'Hoodie': 'sweatshirts',
    'Sweatshirt': 'sweatshirts', 'Jacket': 'jackets', 'Blazer': 'blazers',
    'Coat': 'coats', 'Down Jacket': 'jackets', 'Vest top': 'tops',
    'Leggings/Tights': 'track pants', 'Trousers': 'trousers',
    'Jeans': 'jeans', 'Shorts': 'shorts', 'Skirt': 'skirts',
    'Sneakers': 'casual shoes', 'Boots': 'boots', 'Sandals': 'sandals',
    'Heels': 'heels', 'Loafers': 'casual shoes', 'Flats': 'casual shoes',
    'Bag': 'handbags', 'Backpack': 'backpacks', 'Belt': 'belts',
    'Scarf': 'scarves', 'Hat': 'accessories', 'Sunglasses': 'sunglasses',
    'Wallet': 'accessories',
}


def load_clip():
    """Load CLIP ViT-B/32 model and processor."""
    print("Loading CLIP model...")
    model_name = "openai/clip-vit-base-patch32"
    processor = CLIPProcessor.from_pretrained(model_name)
    model = CLIPModel.from_pretrained(model_name)
    device = "cuda" if torch.cuda.is_available() else "cpu"
    model.to(device)
    model.eval()
    print(f"  CLIP loaded on {device}")
    return model, processor, device


def infer_color_clip(image: Image.Image, model, processor, device) -> str:
    """Infer garment color using CLIP zero-shot classification."""
    inputs = processor(
        text=COLOR_PROMPTS,
        images=image.convert('RGB'),
        return_tensors='pt',
        padding=True
    )
    inputs = {k: v.to(device) for k, v in inputs.items()}

    with torch.inference_mode():
        outputs = model(**inputs)
        logits = outputs.logits_per_image[0]
        probs = logits.softmax(dim=0)
        best_idx = probs.argmax().item()

    return COLOR_NAMES[best_idx]


def extract_article_type(title: str) -> str:
    """Extract article type from ZooClaw title using keyword matching."""
    title_lower = title.lower()
    for art_type, keywords in ARTICLE_TYPE_KEYWORDS.items():
        for kw in keywords:
            if kw in title_lower:
                return art_type
    return 'tops'   # fallback


def infer_season(article_type: str, title: str, category: str) -> tuple:
    """Infer season conservatively. Returns (season, confidence)."""
    title_lower = title.lower()
    if article_type in WINTER_ARTICLES or any(kw in title_lower for kw in WINTER_KEYWORDS):
        return 'Fall/Winter', 'inferred'
    if article_type in SUMMER_ARTICLES or any(kw in title_lower for kw in SUMMER_KEYWORDS):
        return 'Spring/Summer', 'inferred'
    return 'All season', 'inferred'


def infer_usage(article_type: str, title: str) -> tuple:
    """Infer usage conservatively. Returns (usage, confidence)."""
    title_lower = title.lower()
    if article_type in FORMAL_ARTICLES or any(kw in title_lower for kw in FORMAL_KEYWORDS):
        return 'Formal', 'inferred'
    if article_type in SPORTS_ARTICLES or any(kw in title_lower for kw in SPORTS_KEYWORDS):
        return 'Sports', 'inferred'
    return 'Casual', 'inferred'


def normalize_zooclaw(item: dict, model, processor, device) -> dict:
    """Normalize a ZooClaw garment to BO2 schema."""
    corpus_id = item['original_id']
    title     = item.get('title', '') or ''
    brand     = item.get('brand', '') or ''
    category  = item['category']
    demographic = item.get('demographic', 'unisex')

    gender_map = {'women': 'Women', 'men': 'Men', 'unisex': 'Unisex'}
    gender = gender_map.get(demographic, 'Unisex')

    article_type = extract_article_type(title)
    season, season_conf = infer_season(article_type, title, category)
    usage, usage_conf = infer_usage(article_type, title)

    # Color: CLIP zero-shot or title keyword
    img_path = os.path.join(PILOT_IMG_DIR, item['local_filename'])
    color = 'Unknown'
    color_conf = 'inferred'

    if os.path.exists(img_path):
        try:
            img = Image.open(img_path).convert('RGB')
            color = infer_color_clip(img, model, processor, device)
        except Exception as e:
            print(f"  CLIP color error for {corpus_id}: {e}")
    else:
        print(f"  Image not found for ZooClaw {corpus_id}: {img_path}")

    subcategory_map = {
        'tops': 'Topwear', 'bottoms': 'Bottomwear', 'footwear': 'Footwear',
        'outerwear': 'Outerwear', 'accessories': 'Accessories',
    }

    return {
        'garment_id': item['garment_id'],
        'name': title or f"ZooClaw item #{corpus_id}",
        'category': category,
        'subcategory': subcategory_map.get(category, category),
        'article_type': article_type,
        'color': color,
        'gender': gender,
        'season': season,
        'usage': usage,
        'image_url': '',   # filled in Step 4
        'source_dataset': 'zooclaw',
        'brand': brand,
        'original_id': corpus_id,
        'local_filename': item['local_filename'],
        'metadata_confidence': 'inferred',
        'color_confidence': color_conf,
        'season_confidence': season_conf,
        'usage_confidence': usage_conf,
    }


def normalize_hm(item: dict) -> dict:
    """Normalize an H&M garment to BO2 schema."""
    article_id   = item['original_id']
    prod_name    = item.get('prod_name', '') or ''
    pt_name      = item.get('product_type_name', '') or ''
    gg_name      = item.get('garment_group_name', '') or ''
    colour       = item.get('colour_group_name', '') or 'Unknown'
    gender       = item.get('bo2_gender', 'Unisex')
    section      = item.get('section_name', '') or ''
    category     = item['category']

    # Article type: direct from product_type_name, normalized
    article_type = HM_TYPE_NORMALIZE.get(pt_name, pt_name.lower() or 'tops')

    # Season: heuristic from garment group
    if 'Outdoor' in gg_name or 'Knitwear' in gg_name:
        season, season_conf = 'Fall/Winter', 'inferred'
    elif 'Summer' in gg_name or 'Swimwear' in section:
        season, season_conf = 'Spring/Summer', 'inferred'
    else:
        season, season_conf = 'All season', 'inferred'

    # Usage: from section_name / garment_group
    usage = 'Casual'
    for key, val in HM_SECTION_TO_USAGE.items():
        if key in gg_name or key in section:
            usage = val
            break
    usage_conf = 'inferred'

    subcategory_map = {
        'tops': 'Topwear', 'bottoms': 'Bottomwear', 'footwear': 'Footwear',
        'outerwear': 'Outerwear', 'accessories': 'Accessories',
    }

    return {
        'garment_id': article_id,
        'name': prod_name or f"H&M item #{article_id}",
        'category': category,
        'subcategory': subcategory_map.get(category, category),
        'article_type': article_type,
        'color': colour,
        'gender': gender,
        'season': season,
        'usage': usage,
        'image_url': '',   # filled in Step 4
        'source_dataset': 'hm',
        'brand': 'H&M',
        'original_id': article_id,
        'local_filename': item['local_filename'],
        'metadata_confidence': 'high',
        'color_confidence': 'high',
        'season_confidence': season_conf,
        'usage_confidence': usage_conf,
    }


def validate_record(record: dict) -> list:
    """Return list of validation errors, empty if valid."""
    errors = []
    VALID_CATS = {'tops', 'bottoms', 'footwear', 'outerwear', 'accessories'}
    VALID_GENDERS = {'Women', 'Men', 'Unisex'}

    if record.get('category') not in VALID_CATS:
        errors.append(f"Invalid category: {record.get('category')}")
    if not isinstance(record.get('garment_id'), int):
        errors.append(f"garment_id must be int: {record.get('garment_id')}")
    if not record.get('color'):
        errors.append("color is empty")
    if not record.get('article_type'):
        errors.append("article_type is empty")
    if record.get('gender') not in VALID_GENDERS:
        errors.append(f"Invalid gender: {record.get('gender')}")
    if not record.get('name'):
        errors.append("name is empty")
    return errors


def main():
    print("Loading pilot selection...")
    with open(SELECTION_PATH, encoding='utf-8') as f:
        selection = json.load(f)

    zooclaw_items = [x for x in selection if x['source_dataset'] == 'zooclaw']
    hm_items      = [x for x in selection if x['source_dataset'] == 'hm']
    print(f"ZooClaw: {len(zooclaw_items)} | H&M: {len(hm_items)}")

    # Load CLIP for ZooClaw color inference
    model, processor, device = load_clip()

    # Normalize ZooClaw
    print("\nNormalizing ZooClaw garments...")
    zoo_records = []
    for i, item in enumerate(zooclaw_items):
        rec = normalize_zooclaw(item, model, processor, device)
        errs = validate_record(rec)
        if errs:
            print(f"  VALIDATION ERROR zooclaw {item['original_id']}: {errs}")
        zoo_records.append(rec)
        if (i + 1) % 10 == 0:
            print(f"  Normalized {i+1}/{len(zooclaw_items)} ZooClaw garments")

    # Normalize H&M
    print(f"\nNormalizing H&M garments...")
    hm_records = []
    for item in hm_items:
        rec = normalize_hm(item)
        errs = validate_record(rec)
        if errs:
            print(f"  VALIDATION ERROR hm {item['original_id']}: {errs}")
        hm_records.append(rec)

    all_records = zoo_records + hm_records

    # Validate unique IDs
    ids = [r['garment_id'] for r in all_records]
    assert len(ids) == len(set(ids)), "ID collision detected!"

    # Count images with actual local files
    found_imgs = sum(
        1 for r in all_records
        if os.path.exists(os.path.join(PILOT_IMG_DIR, r['local_filename']))
    )
    print(f"\nImages available locally: {found_imgs}/{len(all_records)}")

    # Stats
    print("\n=== Normalization Summary ===")
    for ds_name, records in [('ZooClaw', zoo_records), ('H&M', hm_records)]:
        cats = {}
        for r in records: cats[r['category']] = cats.get(r['category'],0)+1
        print(f"\n{ds_name} ({len(records)} garments):")
        print(f"  Categories: {cats}")
        inferred = sum(1 for r in records if r['metadata_confidence'] == 'inferred')
        print(f"  Inferred metadata: {inferred}/{len(records)}")

    os.makedirs('dataset_benchmark_bo2', exist_ok=True)
    with open(OUTPUT_PATH, 'w', encoding='utf-8') as f:
        json.dump(all_records, f, indent=2, ensure_ascii=False)

    print(f"\nSaved {len(all_records)} normalized records to {OUTPUT_PATH}")


if __name__ == '__main__':
    main()

