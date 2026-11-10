"""Prepare real, color-balanced jacket photos, then index with the API stopped.

Usage: python -m scripts.expand_jacket_catalogue prepare
       python -m scripts.expand_jacket_catalogue index
"""
import json
import sys
import csv
from collections import Counter, defaultdict
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from urllib.parse import urlencode
from uuid import NAMESPACE_URL, uuid5

from PIL import Image, ImageDraw

from backend.app.api.discovery import dataset_bytes, decode_image
from backend.app.services.discovery import DiscoveryStore

ROOT = Path(__file__).resolve().parents[1]
CACHE = ROOT / 'data/processed/jacket-expansion'
OUTPUT = ROOT.parent / 'outputs'
SOURCE = 'ashraq/fashion-product-images-small'
# Visually reviewed exclusions: sleeveless vests, tailored blazer, and an
# ambiguous multicolor design. The requested reference is a sleeved casual jacket.
EXCLUDED = {'20792', '13994', '15465', '38156', '5560', '15962', '15020',
            '19334', '17151', '19860', '27525', '9531', '17150', '5559'}


def prepare():
    CACHE.mkdir(parents=True, exist_ok=True)
    OUTPUT.mkdir(exist_ok=True)
    # A small metadata mirror locates rows; every selected ID is checked against
    # the original Hugging Face row before using its image or annotations.
    import requests
    metadata = CACHE / 'styles.csv'
    if not metadata.is_file():
        url = 'https://raw.githubusercontent.com/mayank8200/Fashion-Product-Images-Classification/master/styles.csv'
        metadata.write_bytes(dataset_bytes(url))
    with metadata.open(encoding='utf-8-sig', newline='') as source:
        reader = csv.reader(source)
        header = next(reader)
        page_rows = [dict(zip(header, row)) for row in reader if len(row) == len(header)]
    response = requests.get('http://127.0.0.1:8000/api/discovery/products',
                            params={'category': 'Outerwear', 'limit': 100}, timeout=20)
    response.raise_for_status()
    existing = {row.get('source_id') for row in response.json()['products']}
    buckets = defaultdict(list)
    for offset, row in enumerate(page_rows):
        row['row_offset'] = offset
        if (row.get('articleType') == 'Jackets' and row.get('gender') == 'Men'
                and row.get('baseColour') and row['id'] not in existing
                and 'kids' not in row['productDisplayName'].lower()):
            buckets[row['baseColour']].append(row)
    selected = []
    for color, rows in sorted(buckets.items()):
        # Prefer solid/casual examples, while keeping several genuine designs.
        rows.sort(key=lambda row: (not any(word in (row['productDisplayName'] or '').lower()
                                          for word in ['solid', 'casual', 'bomber']), row['id']))
        selected.extend(row for row in rows[:4] if str(row['id']) not in EXCLUDED)

    previous_file = CACHE / 'products.json'
    previous = {row['source_id']: row for row in json.loads(previous_file.read_text(encoding='utf-8'))} if previous_file.is_file() else {}

    params = urlencode(dict(dataset=SOURCE, config='default', split='train', offset=0, length=1))
    original_total = json.loads(dataset_bytes('https://datasets-server.huggingface.co/rows?' + params))['num_rows_total']

    def download(row):
        if row['id'] in previous and (CACHE / f"{previous[row['id']]['id']}.jpg").is_file():
            return previous[row['id']]
        params = urlencode(dict(dataset=SOURCE, config='default', split='train',
                                offset=max(0, int(row['row_offset']*original_total/len(page_rows))-50), length=100))
        nearby = json.loads(dataset_bytes('https://datasets-server.huggingface.co/rows?' + params))['rows']
        original = next((entry['row'] for entry in nearby if str(entry['row']['id']) == str(row['id'])), None)
        if original is None:
            print(f"Skipping unavailable source product {row['id']}", flush=True)
            return None
        row = original
        identity = str(uuid5(NAMESPACE_URL, f"ashraq-fashion:{row['id']}"))
        photo = CACHE / f'{identity}.jpg'
        if not photo.is_file():
            url = row['image']['src']
            if not url.startswith('https://'):
                raise ValueError('Expected HTTPS image URL')
            decode_image(dataset_bytes(url, 10*1024*1024+1)).save(photo, quality=95)
        return {'id': identity, 'title': row['productDisplayName'] or 'Jacket',
                'category': 'Outerwear', 'article_type': 'Jackets', 'gender': row['gender'],
                'color': row['baseColour'], 'source': SOURCE, 'source_id': str(row['id'])}

    with ThreadPoolExecutor(max_workers=6) as pool:
        records = [record for record in pool.map(download, selected) if record is not None]
    if not records:
        raise ValueError('No verified source jacket images available')
    (CACHE / 'products.json').write_text(json.dumps(records, ensure_ascii=False, indent=2), encoding='utf-8')
    # Diagnostic contact sheet of the actual downloaded photos, not recolored variants.
    sheet = Image.new('RGB', (960, 240*((len(records)+5)//6)), 'white')
    draw = ImageDraw.Draw(sheet)
    for index, record in enumerate(records):
        x, y = (index % 6)*160, (index//6)*240
        with Image.open(CACHE / f"{record['id']}.jpg") as image:
            image = image.convert('RGB').resize((120,160))
            sheet.paste(image, (x+20,y))
        draw.text((x+5,y+163), f"{index+1}: {record['color']}", fill='black')
        for line in range(4):
            draw.text((x+5,y+179+line*13), record['title'][line*23:(line+1)*23], fill='black')
    sheet.save(OUTPUT / 'added-jackets-preview.jpg')
    print(json.dumps({'prepared': len(records), 'colors': dict(Counter(row['color'] for row in records))}), flush=True)


def index():
    records = json.loads((CACHE / 'products.json').read_text(encoding='utf-8'))
    store = DiscoveryStore()
    try:
        existing = store.source_ids(SOURCE)
        pending = [row for row in records if row['source_id'] not in existing]
        for offset in range(0, len(pending), 8):
            batch = pending[offset:offset+8]
            images = []
            for record in batch:
                with Image.open(CACHE / f"{record['id']}.jpg") as image:
                    images.append(image.convert('RGB'))
            store.add(batch, images)
            print(f'Indexed {min(offset+8,len(pending))}/{len(pending)} jackets', flush=True)
        report = {'added': len(pending), 'already_present': len(records)-len(pending),
                  'catalogue_count': store.status()['count'],
                  'colors_added': dict(Counter(row['color'] for row in pending)), 'products': pending}
        (OUTPUT / 'added-jackets-report.json').write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding='utf-8')
        print(json.dumps({key: value for key, value in report.items() if key != 'products'}), flush=True)
    finally:
        store.client.close()


if __name__ == '__main__':
    {'prepare': prepare, 'index': index}[sys.argv[1]]()
