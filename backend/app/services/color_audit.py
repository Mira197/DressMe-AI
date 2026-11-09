"""Conservative, reversible catalogue audit using pixels plus existing CLIP vectors."""
import json
import time
from collections import Counter
from datetime import datetime, timezone
from pathlib import Path

import numpy as np
from PIL import Image

from ai.vision.fashion_encoder import get_fashion_encoder
from backend.app.services.search_constraints import COLOR_TERMS, constraints_for, types_in

VERSION = 'dominant-product-color-v1'
AUDIT_COLORS = list(COLOR_TERMS)
LABELS = {'Tops': 'shirt', 'Bottoms': 'trousers', 'Dresses': 'dress',
          'Outerwear': 'jacket', 'Shoes': 'shoe', 'Accessories': 'fashion accessory'}


def canonical_color(value):
    found = constraints_for(value or '')[1]
    for specific in ['navy', 'charcoal', 'multicolor']:
        if specific in found:
            return specific
    return next(iter(found)) if len(found) == 1 else ''


def pixel_palette(image, category):
    image = image.convert('RGB').resize((96, 96))
    if category in ['Tops', 'Outerwear', 'Dresses']:
        image = image.crop((18, 24, 78, 77))
    elif category == 'Bottoms':
        image = image.crop((18, 36, 78, 91))
    else:
        image = image.crop((6, 6, 90, 90))
    rgb = np.asarray(image, dtype=np.float32)/255
    red, green, blue = rgb[..., 0], rgb[..., 1], rgb[..., 2]
    value, low = rgb.max(axis=-1), rgb.min(axis=-1)
    delta = value-low
    saturation = delta/np.maximum(value, 1e-6)
    foreground = ~((low > .96) & (saturation < .06))
    coverage = float(foreground.mean())
    if coverage < .08:
        return {}, coverage
    hue = np.zeros_like(value)
    chromatic = delta > 1e-6
    mask = chromatic & (value == red)
    hue[mask] = ((green[mask]-blue[mask])/delta[mask]) % 6
    mask = chromatic & (value == green) & (value != red)
    hue[mask] = (blue[mask]-red[mask])/delta[mask]+2
    mask = chromatic & (value == blue) & (value != red) & (value != green)
    hue[mask] = (red[mask]-green[mask])/delta[mask]+4
    hue *= 60
    names = np.full(value.shape, 'grey', dtype='<U12')
    colorful = saturation >= .14
    names[colorful & ((hue < 15) | (hue >= 345))] = 'red'
    names[colorful & (hue >= 15) & (hue < 45)] = 'orange'
    warm = colorful & (hue < 60)
    names[warm & (value < .55)] = 'brown'
    names[warm & (value >= .55) & (saturation < .4)] = 'beige'
    names[colorful & (hue >= 45) & (hue < 75)] = 'yellow'
    names[colorful & (hue >= 75) & (hue < 170)] = 'green'
    names[colorful & (hue >= 170) & (hue < 195)] = 'teal'
    names[colorful & (hue >= 195) & (hue < 265)] = 'blue'
    names[colorful & (hue >= 195) & (hue < 265) & (value < .43)] = 'navy'
    names[colorful & (hue >= 265) & (hue < 310)] = 'purple'
    names[colorful & (hue >= 310) & (hue < 345)] = 'magenta'
    names[colorful & ((hue < 15) | (hue >= 310)) & (value > .78) & (saturation < .5)] = 'pink'
    names[(low > .78) & (saturation < .17)] = 'white'
    names[value < .24] = 'black'
    values, counts = np.unique(names[foreground], return_counts=True)
    total = int(foreground.sum())
    return dict(sorted(zip(values.tolist(), (counts/total).tolist()), key=lambda pair: -pair[1])), coverage


def audit_proposal(product, image, scores):
    palette, coverage = pixel_palette(image, product['category'])
    order = np.argsort(-scores)
    clip_color = AUDIT_COLORS[int(order[0])]
    clip_margin = float(scores[order[0]]-scores[order[1]])
    dominant = next(iter(palette), '')
    share = palette.get(dominant, 0)
    current = canonical_color(product.get('color'))
    result = {'suggested_color': dominant or clip_color, 'suggested_secondary_color': '',
              'pixel_share': share, 'clip_color': clip_color, 'clip_margin': clip_margin,
              'foreground_coverage': coverage, 'palette': palette, 'apply': False,
              'reason': 'Ambiguous color, lighting, background or conflicting model evidence.'}
    if not palette:
        return result
    watch = 'watches' in types_in(product.get('article_type') or product['title'])
    # Catalogue watch labels often describe only the dial; audit the dominant product body.
    if watch and dominant == 'black' and share >= .6:
        result.update(apply=True, suggested_color='black', reason='Dominant black watch case/strap.')
        if palette.get('grey', 0) >= .1 and current in ['silver', 'steel']:
            result['suggested_secondary_color'] = 'silver'
        elif palette.get('white', 0) >= .15:
            result['suggested_secondary_color'] = 'white'
    elif dominant == current and share >= .62:
        result.update(apply=True, suggested_color=current, reason='Current label agrees with dominant interior pixels.')
    elif dominant == clip_color and share >= .62 and clip_margin >= .02:
        result.update(apply=True, reason='Dominant interior pixels and FashionCLIP agree.')
    elif any(word in product['title'].lower() for word in ['check', 'stripe', 'print', 'plaid']):
        varied = sum(value >= .12 for value in palette.values()) >= 3
        multicolor_score = float(scores[AUDIT_COLORS.index('multicolor')])
        if varied and share < .58 and multicolor_score >= float(scores[order[0]])-.02:
            result.update(apply=True, suggested_color='multicolor', reason='Patterned product with several substantial visible colors.')
    return result


def atomic_json(path, data):
    temporary = path.with_suffix('.tmp')
    temporary.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding='utf-8')
    temporary.replace(path)


def run_audit(store, output_directory, progress):
    from backend.app.services.discovery import COLLECTION, IMAGE_DIR
    started = time.monotonic()
    directory = Path(output_directory)
    directory.mkdir(parents=True, exist_ok=True)
    with store.lock:
        count = store.client.count(COLLECTION, exact=True).count
        points, _ = store.client.scroll(COLLECTION, limit=max(count, 1), with_vectors=True)
    timestamp = datetime.now(timezone.utc).strftime('%Y%m%dT%H%M%SZ')
    atomic_json(directory / f'before-{timestamp}.json', [point.payload for point in points])
    summary = {'state': 'running', 'total': count, 'processed': 0, 'elapsed_seconds': 0}
    labels = set(LABELS.values()) | {'watch'}
    encoder = (store.encoder or get_fashion_encoder()) if count else None
    prototypes = {}
    progress({'state': 'running', 'total': count, 'processed': 0, 'phase': 'Preparing color comparisons'})
    for label in sorted(labels) if count else []:
        prompts = [f'a {color} {label}' for color in AUDIT_COLORS]
        prototypes[label] = np.concatenate([encoder.texts(prompts[offset:offset+16]) for offset in range(0, len(prompts), 16)])
    counters, rows = Counter(), []
    for index, point in enumerate(points):
        product = point.payload
        try:
            label = 'watch' if 'watches' in types_in(product.get('article_type') or product['title']) else LABELS[product['category']]
            vector = np.asarray(point.vector, dtype=np.float32)
            with Image.open(IMAGE_DIR / f'{point.id}.jpg') as image:
                proposal = audit_proposal(product, image, prototypes[label] @ vector)
            outcome = store.apply_color_audit(str(point.id), proposal, VERSION)
            counters[outcome['status']] += 1
            rows.append({'id': str(point.id), 'title': product['title'], 'before': product.get('color', ''),
                         'after': outcome['color'], 'status': outcome['status'], **proposal})
        except Exception as error:
            counters['error'] += 1
            rows.append({'id': str(point.id), 'title': product['title'], 'status': 'error', 'reason': str(error)})
        if (index+1) % 50 == 0 or index+1 == count:
            summary = {'state': 'running', 'total': count, 'processed': index+1,
                       'phase': 'Checking product images', **dict(counters), 'elapsed_seconds': round(time.monotonic()-started, 1)}
            progress(summary)
            atomic_json(directory / 'status.json', summary)
    summary.update(state='complete', phase='Audit complete', version=VERSION)
    atomic_json(directory / 'report.json', {'summary': summary, 'products': rows})
    atomic_json(directory / 'status.json', summary)
    progress(summary)
    return summary
