"""
BO2 Phase 3B Pilot — Step 1: Deterministic Garment Selection
============================================================
Selects 50 ZooClaw + 50 H&M garments (100 total) for the pilot Qdrant collection.

Rules:
- Fixed random seed=42 for reproducibility
- EXCLUDE: teen, kids demographics from ZooClaw
- EXCLUDE: Baby/Children, Underwear, Nightwear, Swimwear, Socks from H&M
- EXCLUDE: 'one-piece' / 'Garment Full body' categories
- ZooClaw IDs: 900_000_000 + corpus_id (no collision with H&M 9-digit IDs)
- H&M IDs: article_id (already integer, 9 digits)
- Canonical categories: tops, bottoms, footwear, outerwear, accessories

Output: dataset_benchmark_bo2/pilot_selection_bo2.json
"""

import sys, os
sys.path.insert(0, 'd:/5emeesprit/PI/DressMe-AI')

import json, random, glob
import pyarrow.parquet as pq
import pandas as pd
from datasets import load_dataset

SEED = 42
random.seed(SEED)

OUTPUT_PATH = 'dataset_benchmark_bo2/pilot_selection_bo2.json'

# ── Category targets ──────────────────────────────────────────────────────────
ZOOCLAW_TARGETS = {'tops': 14, 'bottoms': 10, 'footwear': 8, 'outerwear': 12, 'accessories': 6}
HM_TARGETS      = {'tops': 14, 'bottoms': 12, 'footwear': 10, 'outerwear': 8, 'accessories': 6}

# ── ZooClaw category mapping ──────────────────────────────────────────────────
ZOO_CAT_MAP = {
    'top': 'tops',
    'bottom': 'bottoms',
    'bag': 'accessories',
    'shoes': 'footwear',
    'outerwear': 'outerwear',
}
ZOO_EXCLUDE_DEMO = {'teen', 'kids'}
ZOO_EXCLUDE_CAT  = {'one-piece'}

# ── H&M category mapping ──────────────────────────────────────────────────────
HM_EXCLUDE_GROUPS  = {'Underwear', 'Nightwear', 'Socks & Tights', 'Swimwear',
                       'Cosmetic', 'Furniture', 'Items', 'Garment Full body',
                       'Unknown', 'Bags', 'Garment and Shoe care', 'Stationery'}
HM_EXCLUDE_GENDER  = {'Baby/Children'}

OUTERWEAR_GARMENT_GROUPS = {'Outdoor', 'Dressed'}
OUTERWEAR_PRODUCT_TYPES  = {'Jackets', 'Blazers', 'Coats', 'Waistcoats', 'Suits'}


def hm_to_category(row):
    """Map H&M row → canonical BO2 category or None if excluded."""
    pg = str(row.get('product_group_name', '') or '')
    gg = str(row.get('garment_group_name', '') or '')
    pt = str(row.get('product_type_name', '') or '')

    if pg == 'Shoes':
        return 'footwear'
    if pg == 'Accessories':
        return 'accessories'
    if pg == 'Garment Lower body':
        return 'bottoms'
    if pg == 'Garment Upper body':
        # distinguish outerwear vs tops
        if gg in OUTERWEAR_GARMENT_GROUPS or pt in OUTERWEAR_PRODUCT_TYPES:
            return 'outerwear'
        return 'tops'
    return None


def select_zooclaw(targets):
    """Stream ZooClaw corpus, apply filters, select by category quota."""
    print("Streaming ZooClaw corpus (this may take a moment)...")
    ds = load_dataset('srpone/zooclaw-fashion-eval', split='corpus', streaming=True)

    buckets = {cat: [] for cat in targets}
    total_needed = sum(targets.values())
    total_found = 0
    scanned = 0
    SCAN_LIMIT = 8000

    for item in ds:
        scanned += 1
        if scanned > SCAN_LIMIT:
            break
        if total_found >= total_needed:
            break

        demo = str(item.get('demographic', '') or '').strip().lower()
        raw_cat = str(item.get('category', '') or '').strip().lower()
        corpus_id = item.get('corpus_id')

        if demo in ZOO_EXCLUDE_DEMO:
            continue
        if raw_cat in ZOO_EXCLUDE_CAT:
            continue

        cat = ZOO_CAT_MAP.get(raw_cat)
        if cat is None:
            continue
        if len(buckets[cat]) >= targets[cat]:
            continue

        garment_id = 900_000_000 + int(corpus_id)
        record = {
            'garment_id': garment_id,
            'original_id': int(corpus_id),
            'source_dataset': 'zooclaw',
            'category': cat,
            'raw_category': raw_cat,
            'title': str(item.get('title', '') or ''),
            'brand': str(item.get('brand', '') or ''),
            'demographic': demo,
            'local_filename': f'pilot_zoo_{corpus_id}.jpg',
        }
        buckets[cat].append(record)
        total_found += 1

        if scanned % 500 == 0:
            found_so_far = {c: len(v) for c, v in buckets.items()}
            print(f"  Scanned {scanned} | Found: {found_so_far}")

    all_items = []
    for cat, items in buckets.items():
        print(f"  ZooClaw {cat}: {len(items)}/{targets[cat]}")
        all_items.extend(items)

    print(f"ZooClaw total selected: {len(all_items)} (scanned {scanned})")
    return all_items


def select_hm(targets):
    """Load H&M Articles parquet, apply filters, select by category quota."""
    print("\nLoading H&M Articles parquet...")
    pq_base = r'C:\Users\PC\.cache\huggingface\hub\datasets--dinhlnd1610--HM-Personalized-Fashion-Recommendations'
    pq_files = glob.glob(pq_base + '/**/*.parquet', recursive=True)
    if not pq_files:
        raise FileNotFoundError("H&M articles parquet not found in cache!")

    df = pq.read_table(pq_files[0]).to_pandas()
    print(f"  Loaded {len(df)} rows")

    # Apply exclusion filters
    df = df[~df['index_group_name'].isin(HM_EXCLUDE_GENDER)]
    df = df[~df['product_group_name'].isin(HM_EXCLUDE_GROUPS)]
    print(f"  After adult+category filter: {len(df)} rows")

    # Map categories
    df['bo2_category'] = df.apply(hm_to_category, axis=1)
    df = df[df['bo2_category'].notna()]
    print(f"  After category mapping: {len(df)} rows")

    # Gender mapping
    gender_map = {'Ladieswear': 'Women', 'Menswear': 'Men',
                  'Divided': 'Unisex', 'Sport': 'Unisex'}
    df['bo2_gender'] = df['index_group_name'].map(gender_map).fillna('Unisex')

    # Shuffle deterministically
    df = df.sample(frac=1, random_state=SEED).reset_index(drop=True)

    buckets = {cat: [] for cat in targets}
    total_needed = sum(targets.values())
    total_found = 0

    for _, row in df.iterrows():
        if total_found >= total_needed:
            break
        cat = row['bo2_category']
        if len(buckets[cat]) >= targets[cat]:
            continue

        article_id = int(row['article_id'])
        record = {
            'garment_id': article_id,
            'original_id': article_id,
            'source_dataset': 'hm',
            'category': cat,
            'prod_name': str(row.get('prod_name', '') or ''),
            'product_type_name': str(row.get('product_type_name', '') or ''),
            'product_group_name': str(row.get('product_group_name', '') or ''),
            'garment_group_name': str(row.get('garment_group_name', '') or ''),
            'colour_group_name': str(row.get('colour_group_name', '') or ''),
            'index_group_name': str(row.get('index_group_name', '') or ''),
            'section_name': str(row.get('section_name', '') or ''),
            'bo2_gender': str(row.get('bo2_gender', 'Unisex')),
            'detail_desc': str(row.get('detail_desc', '') or '')[:200],
            'local_filename': f'pilot_hm_{article_id}.jpg',
        }
        buckets[cat].append(record)
        total_found += 1

    all_items = []
    for cat, items in buckets.items():
        print(f"  H&M {cat}: {len(items)}/{targets[cat]}")
        all_items.extend(items)

    print(f"H&M total selected: {len(all_items)}")
    return all_items


def main():
    zooclaw_items = select_zooclaw(ZOOCLAW_TARGETS)
    hm_items = select_hm(HM_TARGETS)

    all_items = zooclaw_items + hm_items

    # Validate unique IDs
    ids = [x['garment_id'] for x in all_items]
    assert len(ids) == len(set(ids)), f"ID collision! {len(ids)} total but {len(set(ids))} unique"
    print(f"\nTotal garments selected: {len(all_items)}")
    print(f"  ZooClaw: {len(zooclaw_items)}")
    print(f"  H&M: {len(hm_items)}")

    # Summary
    cat_dist = {}
    for item in all_items:
        ds = item['source_dataset']
        cat = item['category']
        key = f"{ds}:{cat}"
        cat_dist[key] = cat_dist.get(key, 0) + 1

    print("\nCategory distribution:")
    for k, v in sorted(cat_dist.items()):
        print(f"  {k}: {v}")

    os.makedirs('dataset_benchmark_bo2', exist_ok=True)
    with open(OUTPUT_PATH, 'w', encoding='utf-8') as f:
        json.dump(all_items, f, indent=2, ensure_ascii=False)

    print(f"\nSaved {len(all_items)} garments to {OUTPUT_PATH}")


if __name__ == '__main__':
    main()

