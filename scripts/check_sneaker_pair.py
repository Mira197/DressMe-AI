"""Pair-grouping integration diagnostic on two views of one catalogue product."""
import io
import json
import sys
from pathlib import Path
from threading import RLock

import httpx
from PIL import Image, ImageOps

root = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(root / 'DressMe-AI'))
from ai.vision.outfit_detector import OutfitDetector

with httpx.Client(timeout=180) as client:
    response = client.post('http://127.0.0.1:8000/api/discovery/search', data={'text': 'blue sneakers', 'limit': 1})
    response.raise_for_status()
    product = response.json()['results'][0]
    photo = Image.open(root / 'DressMe-AI/data/processed/discovery_images' / Path(product['image']).name).convert('RGB')
    photo.thumbnail((180, 240))
    photo = photo.resize((180, 240))
    pair = Image.new('RGB', (420, 280), 'white')
    pair.paste(photo, (20, 20)); pair.paste(ImageOps.mirror(photo), (220, 20))
    pair.save(root / 'work/sneaker-pair-reference.png')
    detector = object.__new__(OutfitDetector)
    detector.lock = RLock(); detector.prototype_cache = {}
    detector.detect = lambda image: [
        {'kind': 'sneakers', 'category': 'Shoes', 'box': [20/420, 20/280, 200/420, 260/280], 'detection_score': .8},
        {'kind': 'sneakers', 'category': 'Shoes', 'box': [220/420, 20/280, 400/420, 260/280], 'detection_score': .8},
    ]
    analysis = detector._analyze(pair)
    assert len(analysis['items']) == 1, analysis
    assert analysis['items'][0]['grouped_count'] == 2
    assert 'secondary_color' in analysis['items'][0]
    (root / 'work/sneaker-pair-analysis.json').write_text(json.dumps(analysis), encoding='utf-8')
    # Exercise the real HTTP search using the edited primary/secondary colors.
    raw = io.BytesIO(); pair.save(raw, format='PNG')
    detected_response = client.post('http://127.0.0.1:8000/api/discovery/analyze-outfit',
                                    files={'image': ('pair.png', raw.getvalue(), 'image/png')})
    detected_response.raise_for_status()
    detected_items = [item for item in detected_response.json()['items'] if item['category'] == 'Shoes']
    assert len(detected_items) == 1, detected_response.json()
    parts = [{'kind': 'sneakers', 'color': 'blue', 'secondary_color': 'white', 'box': analysis['items'][0]['box']}]
    response = client.post('http://127.0.0.1:8000/api/discovery/search-outfit',
                           files={'image': ('pair.png', raw.getvalue(), 'image/png')}, data={'parts': json.dumps(parts)})
    response.raise_for_status()
    group = response.json()['groups'][0]
    assert group['secondary_color'] == 'white'
    assert group['results']
    summary = {'fixture': 'Two mirrored views of the same real catalogue product; development fixture, not a held-out photo.',
               'pieces': len(analysis['items']), 'grouped_count': 2,
               'detected_primary': analysis['items'][0]['color'], 'detected_secondary': analysis['items'][0]['secondary_color'],
               'requested_primary': group['color'], 'requested_secondary': group['secondary_color'], 'matches': len(group['results'])}
    summary['live_footwear_pieces'] = len(detected_items)
    (root / 'outputs/sneaker-pair-check.json').write_text(json.dumps(summary, indent=2), encoding='utf-8')
    print(json.dumps(summary, indent=2), flush=True)
