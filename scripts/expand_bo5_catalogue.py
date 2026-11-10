"""Prepare and index a balanced, source-verified set of real BO5 product photos.

Run prepare while the local Qdrant store is not owned by the API, then index.
Existing catalogue records and corrected colors are never replaced.
"""
import argparse
import csv
import hashlib
import json
import time
from collections import Counter, defaultdict
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from urllib.parse import urlencode
from urllib.request import urlopen
from urllib.error import HTTPError
from threading import Event
from uuid import NAMESPACE_URL, uuid5

from PIL import Image, ImageDraw
from backend.app.api.discovery import dataset_bytes, decode_image, category_for
from backend.app.services.discovery import DiscoveryStore, COLLECTION
from backend.app.services.search_constraints import types_in
from ai.vision.outfit_detector import KINDS

ROOT = Path(__file__).resolve().parents[1]
CACHE = ROOT / 'data/processed/bo5-real-expansion'
OUTPUT = ROOT.parent / 'outputs'
SOURCE = 'ashraq/fashion-product-images-small'
SOURCE_CORRECTIONS = {
    '12348': {'title': 'Men Light Blue Shirt', 'article_type': 'Shirts', 'category': 'Tops', 'color': 'Blue'},
    '2633': {'article_type': 'Casual Shoes'},
}


def curate_record(record):
    corrected = dict(record)
    patch = SOURCE_CORRECTIONS.get(record['source_id'], {})
    for field, value in patch.items():
        corrected.setdefault('original_'+field, record.get(field, ''))
        corrected[field] = value
    if patch:
        corrected['type_reviewed'] = True
    if 'color' in patch:
        corrected.update(color_origin='manual', color_locked=True, colors_corrected=True)
    return corrected


def source_bytes(url, max_bytes=None):
    for attempt in range(2):
        try:
            with urlopen(url, timeout=12) as response:
                return response.read() if max_bytes is None else response.read(max_bytes)
        except Exception as error:
            if isinstance(error, HTTPError) and error.code == 429:
                raise
            if attempt:
                raise
            time.sleep(1)


def choose_candidates(rows, existing, limit):
    buckets = defaultdict(list)
    kind_cache = {}
    for offset, row in enumerate(rows):
        article = row.get('articleType', '')
        if article not in kind_cache:
            kind_cache[article] = types_in(article) & KINDS.keys()
        found = kind_cache[article]
        if (not found or row['id'] in existing or row.get('gender') not in ['Men', 'Women', 'Unisex']
                or not row.get('baseColour')):
            continue
        kind = next(key for key in KINDS if key in found)
        buckets[(kind, row['gender'])].append({**row, 'row_offset': offset, 'kind': kind})
    selected = []
    # Round-robin prevents abundant shirts and watches swallowing rare classes.
    for group in buckets.values():
        group.sort(key=lambda row: hashlib.sha256(row['id'].encode()).hexdigest())
    seen = defaultdict(set)
    for _ in range(3):
        for key, group in sorted(buckets.items()):
            candidate = next((row for row in group if row['baseColour'] not in seen[key]), None)
            if candidate:
                selected.append(candidate)
                seen[key].add(candidate['baseColour'])
                if len(selected) >= limit:
                    return selected
    return selected


def prepare(limit, cached_only=False):
    CACHE.mkdir(parents=True, exist_ok=True); OUTPUT.mkdir(exist_ok=True)
    metadata = ROOT / 'data/processed/jacket-expansion/styles.csv'
    if not metadata.exists():
        metadata.parent.mkdir(parents=True, exist_ok=True)
        metadata.write_bytes(dataset_bytes('https://raw.githubusercontent.com/mayank8200/Fashion-Product-Images-Classification/master/styles.csv'))
    with metadata.open(encoding='utf-8-sig', newline='') as handle:
        reader = csv.reader(handle); header = next(reader)
        rows = [dict(zip(header, row)) for row in reader if len(row) == len(header)]
    store = DiscoveryStore()
    try:
        existing = store.source_ids(SOURCE)
    finally:
        store.client.close()
    selected = choose_candidates(rows, existing, limit)
    if cached_only:
        # Rebuild the verified manifest even after a previous index. Do not select
        # entirely new uncached IDs merely because the cached IDs now exist.
        selected = []
        for path in sorted(CACHE.glob('*.json')):
            if path.name == 'manifest.json':
                continue
            record = json.loads(path.read_text(encoding='utf-8'))
            if record.get('source_id_verified') and (CACHE / f"{record['id']}.jpg").is_file():
                selected.append({'id': record['source_id']})
        selected = selected[:limit]
    params = urlencode(dict(dataset=SOURCE, config='default', split='train', offset=0, length=1))
    total = (json.loads(source_bytes('https://datasets-server.huggingface.co/rows?'+params))['num_rows_total']
             if not cached_only else 0)
    rate_limited = Event()

    def download(candidate):
        identity = str(uuid5(NAMESPACE_URL, f"ashraq-fashion:{candidate['id']}"))
        cached = CACHE / f'{identity}.json'
        if cached.is_file() and (CACHE / f'{identity}.jpg').is_file():
            return json.loads(cached.read_text(encoding='utf-8'))
        if cached_only or rate_limited.is_set():
            return {'skipped': candidate['id'], 'reason': 'Not cached; remote source rate limited'}
        approximate = int(candidate['row_offset']*total/len(rows))
        params = urlencode(dict(dataset=SOURCE, config='default', split='train', offset=max(0, approximate-50), length=100))
        try:
            page = json.loads(source_bytes('https://datasets-server.huggingface.co/rows?'+params))['rows']
            row = next((entry['row'] for entry in page if str(entry['row']['id']) == candidate['id']), None)
            if row is None:
                return {'skipped': candidate['id'], 'reason': 'Exact ID not found in source window'}
            found = types_in(row['articleType']) & KINDS.keys()
            if candidate['kind'] not in found or not category_for(row):
                return {'skipped': candidate['id'], 'reason': 'Source annotation does not match candidate'}
            url = row['image']['src']
            if not url.startswith('https://'):
                raise ValueError('HTTPS source image required')
            image = decode_image(source_bytes(url, 10*1024*1024+1))
            image.save(CACHE / f'{identity}.jpg', quality=95)
            record = {'id': identity, 'title': row['productDisplayName'] or row['articleType'],
                      'category': category_for(row), 'article_type': row['articleType'],
                      'color': row['baseColour'] or '', 'gender': row.get('gender', ''),
                      'source': SOURCE, 'source_id': str(row['id']),
                      'image_origin': 'real_catalogue_photo', 'source_id_verified': True,
                      'source_image_size': list(image.size), 'expansion': 'bo5-real-v2'}
            cached.write_text(json.dumps(record, ensure_ascii=False, indent=2), encoding='utf-8')
            return record
        except Exception as error:
            if isinstance(error, HTTPError) and error.code == 429:
                rate_limited.set()
            return {'skipped': candidate['id'], 'reason': str(error)}

    results = []
    with ThreadPoolExecutor(max_workers=6) as pool:
        for index, result in enumerate(pool.map(download, selected)):
            results.append(result)
            if (index+1) % 20 == 0:
                print(f'Prepared {index+1}/{len(selected)} source products', flush=True)
    records = [curate_record(row) for row in results if 'skipped' not in row]
    if not records:
        raise ValueError('No verified real images could be prepared')
    manifest = {'source': SOURCE, 'requested': limit, 'products': records,
                'skipped': [row for row in results if 'skipped' in row]}
    (CACHE / 'manifest.json').write_text(json.dumps(manifest, ensure_ascii=False, indent=2), encoding='utf-8')
    sample = records[:48]
    sheet = Image.new('RGB', (960, 210*((len(sample)+7)//8)), 'white'); draw = ImageDraw.Draw(sheet)
    for index, record in enumerate(sample):
        x, y = index % 8*120, index//8*210
        with Image.open(CACHE / f"{record['id']}.jpg") as image:
            image = image.resize((90,120)); sheet.paste(image, (x+15,y))
        for line, text in enumerate([record['article_type'], record['color'], record['gender']]):
            draw.text((x+3,y+125+line*16), text[:20], fill='black')
    sheet.save(OUTPUT / 'bo5-real-photos-preview.jpg')
    print(json.dumps({'prepared': len(records), 'skipped': len(manifest['skipped']),
                      'categories': dict(Counter(row['category'] for row in records))}), flush=True)


def index():
    manifest = json.loads((CACHE / 'manifest.json').read_text(encoding='utf-8'))
    store = DiscoveryStore()
    try:
        existing = store.source_ids(SOURCE)
        records = [curate_record(row) for row in manifest['products'] if row['source_id'] not in existing]
        for offset in range(0, len(records), 8):
            batch = records[offset:offset+8]
            images = []
            for record in batch:
                with Image.open(CACHE / f"{record['id']}.jpg") as image:
                    images.append(image.convert('RGB'))
            store.add(batch, images)
            print(f'Indexed {min(offset+8,len(records))}/{len(records)}', flush=True)
        report = {'added': len(records), 'count': store.status()['count'], 'products': records,
                  'categories': dict(Counter(row['category'] for row in records)),
                  'genders': dict(Counter(row['gender'] for row in records)),
                  'colors': dict(Counter(row['color'] for row in records)),
                  'types': dict(Counter(row['article_type'] for row in records))}
        (OUTPUT / 'bo5-real-expansion-report.json').write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding='utf-8')
        print(json.dumps({key: value for key, value in report.items() if key != 'products'}), flush=True)
    finally:
        store.client.close()


if __name__ == '__main__':
    parser = argparse.ArgumentParser(); parser.add_argument('stage', choices=['prepare', 'index'])
    parser.add_argument('--limit', type=int, default=240)
    parser.add_argument('--cached-only', action='store_true'); options = parser.parse_args()
    if not 1 <= options.limit <= 1000:
        parser.error('limit must be between 1 and 1000')
    prepare(options.limit, options.cached_only) if options.stage == 'prepare' else index()
