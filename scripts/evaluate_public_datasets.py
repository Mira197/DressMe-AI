"""Bounded, reproducible zero-shot CLIP tests on public Hugging Face samples.

Downloads data only; no dataset loading script or remote code is executed.
Images stay in the ignored local cache. Official labels supply ground truth.
"""
import argparse
from collections import Counter
from datetime import datetime, timezone
import hashlib
import io
import json
from pathlib import Path
import random
import time
from urllib.parse import urlparse

import httpx
from dotenv import load_dotenv
from PIL import Image, ImageDraw

ROOT = Path(__file__).resolve().parents[1]
load_dotenv(ROOT / '.env')
DATASETS = {'products': 'ashraq/fashion-product-images-small',
            'fashionpedia': 'detection-datasets/fashionpedia'}
PRODUCT_LABELS = {'Shirts': 'shirt', 'Tshirts': 'tshirt', 'Jeans': 'jeans',
                  'Trousers': 'trousers', 'Dresses': 'dress', 'Skirts': 'skirt',
                  'Handbags': 'bag', 'Sports Shoes': 'shoe'}
FASHION_LABELS = {0: 'shirt', 1: 'top', 4: 'jacket', 6: 'pants', 8: 'skirt',
                  10: 'dress', 23: 'shoe', 24: 'bag'}
DESCRIPTIONS = {'shirt': 'a shirt or blouse', 'tshirt': 'a T-shirt', 'jeans': 'blue denim jeans',
                'trousers': 'trousers or pants, not jeans', 'dress': 'a dress', 'skirt': 'a skirt',
                'bag': 'a handbag or purse', 'shoe': 'shoes', 'top': 'a top, T-shirt or sweatshirt',
                'jacket': 'a jacket', 'pants': 'pants or trousers'}


def api(client, url, params=None):
    for attempt in range(3):
        try:
            response = client.get(url, params=params)
            response.raise_for_status()
            return response.json()
        except (httpx.HTTPError, ValueError):
            if attempt == 2:
                raise
            time.sleep(attempt + 1)


def image_file(client, src, destination):
    if destination.is_file():
        return destination
    parsed = urlparse(src)
    if parsed.scheme != 'https' or parsed.hostname != 'datasets-server.huggingface.co':
        raise ValueError('Only official HF dataset image assets are accepted')
    content = bytearray()
    with client.stream('GET', src) as response:
        response.raise_for_status()
        for block in response.iter_bytes():
            content.extend(block)
            if len(content) > 10 * 1024 * 1024:
                raise ValueError('Image exceeds 10 MiB')
    with Image.open(io.BytesIO(content)) as image:
        if image.width * image.height > 25_000_000:
            raise ValueError('Image exceeds 25 million pixels')
        image.convert('RGB').save(destination, quality=95)
    return destination


def prepare(source, per_class, cache, client):
    dataset = DATASETS[source]
    info = api(client, 'https://huggingface.co/api/datasets/' + dataset)
    split = 'train' if source == 'products' else 'val'
    labels = PRODUCT_LABELS if source == 'products' else FASHION_LABELS
    wanted = list(labels.values())
    pools = {label: [] for label in wanted}
    # Sample several separated blocks, not simply the first products/images.
    offsets = [0, 2200, 7100, 12000, 18000, 24000, 31000, 39000] if source == 'products' else [0, 300, 600, 900]
    scanned = 0
    for offset in offsets:
        data = api(client, 'https://datasets-server.huggingface.co/rows',
                   dict(dataset=dataset, config='default', split=split, offset=offset, length=100))
        for entry in data['rows']:
            if entry['truncated_cells']:
                continue
            row = entry['row']
            scanned += 1
            if source == 'products':
                label = labels.get(row['articleType'])
                if label:
                    pools[label].append(dict(row_index=entry['row_idx'], label=label,
                        source_id=str(row['id']), title=row['productDisplayName'],
                        metadata={k: v for k, v in row.items() if k != 'image'}, src=row['image']['src']))
            else:
                used = set()
                objects = row['objects']
                for i, category in enumerate(objects['category']):
                    label = labels.get(category)
                    box = objects['bbox'][i]
                    if not label or label in used or (box[2]-box[0]) < 32 or (box[3]-box[1]) < 32:
                        continue
                    used.add(label)  # At most one crop/class/source image.
                    pools[label].append(dict(row_index=entry['row_idx'], label=label,
                        source_id=f"{row['image_id']}_{objects['bbox_id'][i]}", image_id=row['image_id'],
                        bbox=box, src=row['image']['src']))
    rng = random.Random(42)
    samples = []
    for label, pool in pools.items():
        samples.extend(rng.sample(pool, min(per_class, len(pool))))
    for sample in samples:
        path = cache / (sample['source_id'] + '.jpg')
        if source == 'products':
            image_file(client, sample.pop('src'), path)
        else:
            full = image_file(client, sample.pop('src'), cache / f"full_{sample['image_id']}.jpg")
            with Image.open(full) as image:
                x1, y1, x2, y2 = sample['bbox']
                box = (max(0, int(x1)), max(0, int(y1)), min(image.width, int(x2)), min(image.height, int(y2)))
                if box[2] <= box[0] or box[3] <= box[1]:
                    raise ValueError('Invalid bounding box')
                image.crop(box).save(path, quality=95)
        sample['image_path'] = str(path.relative_to(ROOT))
        sample['image_sha256'] = hashlib.sha256(path.read_bytes()).hexdigest()
        with Image.open(path) as image:
            sample['image_size'] = list(image.size)
    manifest = dict(dataset=dataset, revision=info['sha'], split=split, seed=42,
        scanned_rows=scanned, requested_per_class=per_class, counts=dict(Counter(s['label'] for s in samples)),
        labels= wanted, license=info.get('cardData', {}).get('license', 'not specified in HF card'), samples=samples)
    (cache / 'manifest.json').write_text(json.dumps(manifest, indent=2), encoding='utf-8')
    return manifest


def evaluate(source, manifest, report_path):
    import torch
    torch.set_num_threads(4)
    from ai.vision.image_encoder import encode_image
    from ai.vision.text_encoder import encode_texts
    labels = manifest['labels']
    prompts = ['A photo of ' + DESCRIPTIONS[label] + '.' for label in labels]
    started = time.perf_counter()
    text_vectors = torch.tensor(encode_texts(prompts))
    vectors, rows = [], []
    for i, sample in enumerate(manifest['samples']):
        vector = torch.tensor(encode_image(str(ROOT / sample['image_path'])))
        vectors.append(vector)
        scores = vector @ text_vectors.T
        order = scores.argsort(descending=True).tolist()
        ranked = [labels[j] for j in order]
        rows.append(dict(**sample, predicted=ranked[0], top3=ranked[:3],
                         cosine_scores={label: round(float(scores[j]), 5) for j, label in enumerate(labels)}))
        if (i + 1) % 16 == 0:
            print(json.dumps(dict(source=source, encoded=i+1)), flush=True)
    if not rows:
        raise ValueError('No usable dataset samples')
    confusion = {label: {other: 0 for other in labels} for label in labels}
    for row in rows:
        confusion[row['label']][row['predicted']] += 1
    per_label = {}
    for label in labels:
        tp = confusion[label][label]
        actual = sum(confusion[label].values())
        predicted = sum(confusion[x][label] for x in labels)
        per_label[label] = dict(support=actual, recall=tp/actual if actual else None,
                               f1=2*tp/(actual+predicted) if actual+predicted else 0)
    summary = dict(samples=len(rows), classes=len(labels),
        top1_accuracy=sum(r['label']==r['predicted'] for r in rows)/len(rows),
        top3_accuracy=sum(r['label'] in r['top3'] for r in rows)/len(rows),
        macro_f1=sum(v['f1'] for v in per_label.values())/len(labels))
    retrieval = None
    if source == 'products':
        # No learning/tuning: original product title queries, held fixed.
        query_vectors = torch.tensor(encode_texts([r['title'] for r in rows]))
        similarities = query_vectors @ torch.stack(vectors).T
        ranks = [(similarities[i].argsort(descending=True).tolist().index(i)+1) for i in range(len(rows))]
        retrieval = dict(gallery_size=len(rows), queries=len(rows), recall_at_1=sum(r==1 for r in ranks)/len(ranks),
            recall_at_5=sum(r<=5 for r in ranks)/len(ranks), mrr=sum(1/r for r in ranks)/len(ranks),
            methodology='Exact product-ID retrieval from the sampled gallery using original English product titles; similar alternatives count as errors.')
    report = dict(status='complete', measured_at=datetime.now(timezone.utc).isoformat(),
        dataset=manifest['dataset'], revision=manifest['revision'], split=manifest['split'],
        license=manifest['license'], model='openai/clip-vit-base-patch32', seed=42,
        methodology='Zero-shot argmax cosine against eight fixed English category prompts. No training or prompt selection using these results.',
        sampling=dict(scanned_rows=manifest['scanned_rows'], counts=manifest['counts'],
            source_image_count=len({r.get('image_id',r['source_id']) for r in rows})),
        limitations=['Small stratified convenience sample, not full dataset benchmark.',
            'Product images are low resolution; Fashionpedia uses ground-truth crops, not automatic detection.',
            'Category recognition and product retrieval do not validate outfit compatibility, weather suitability or user satisfaction.',
            'Fashionpedia crops from one image are correlated; no model training or split mixing.'],
        summary=summary, per_class=per_label, confusion_matrix=confusion, prompts=prompts,
        retrieval=retrieval, elapsed_seconds=round(time.perf_counter()-started,3), predictions=rows)
    report_path.parent.mkdir(parents=True, exist_ok=True)
    report_path.write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding='utf-8')
    # Contact sheet contains actual dataset inputs and measured predictions.
    shown = [next(r for r in rows if r['label']==label) for label in labels if any(r['label']==label for r in rows)]
    sheet = Image.new('RGB', (800, 480), 'white')
    draw = ImageDraw.Draw(sheet)
    for i, row in enumerate(shown):
        x,y = (i%4)*200, (i//4)*240
        with Image.open(ROOT / row['image_path']) as image:
            image.thumbnail((170,185))
            sheet.paste(image,(x+(200-image.width)//2,y+5))
        draw.text((x+6,y+195),'Label: '+row['label'],fill='black')
        draw.text((x+6,y+215),'CLIP: '+row['predicted'],fill='black')
    sheet.save(report_path.with_suffix('.jpg'), quality=95)
    print(json.dumps(dict(source=source,status='complete',summary=summary,retrieval=retrieval,report=str(report_path))),flush=True)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--source', choices=DATASETS, required=True)
    parser.add_argument('--per-class', type=int, default=8)
    parser.add_argument('--cached-only', action='store_true')
    args = parser.parse_args()
    if not 1 <= args.per_class <= 20:
        parser.error('--per-class must be between 1 and 20')
    cache = ROOT / '.cache' / 'public-datasets' / args.source
    cache.mkdir(parents=True, exist_ok=True)
    if args.cached_only:
        manifest = json.loads((cache / 'manifest.json').read_text(encoding='utf-8'))
    else:
        with httpx.Client(timeout=60, follow_redirects=False) as client:
            manifest = prepare(args.source, args.per_class, cache, client)
    evaluate(args.source,manifest,ROOT / 'artifacts' / f'dataset_{args.source}_evaluation.json')


if __name__ == '__main__':
    main()
