"""Regression diagnostic on the user's original, staggered white-sneaker photo."""
import io
import json
import sys
from pathlib import Path

import httpx
import numpy as np
from PIL import Image

root = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(root / 'DressMe-AI'))
from ai.vision.fashion_encoder import get_fashion_encoder
from ai.vision.outfit_detector import crop_box, FOOTWEAR

source = Path('C:/Users/kasrawi/Downloads/tenu..png')
image = Image.open(source).convert('RGB')
with httpx.Client(timeout=180) as client:
    response = client.post('http://127.0.0.1:8000/api/discovery/analyze-outfit',
                           files={'image': (source.name, source.read_bytes(), 'image/png')}, data={'refresh': 'true'})
    response.raise_for_status()
    items = response.json()['items']
shoes = [item for item in items if item['kind'] in FOOTWEAR]
report = {'footwear_count': len(shoes), 'footwear': [{key: value for key, value in item.items() if key != 'preview'} for item in shoes]}
if len(shoes) == 2:
    vectors = get_fashion_encoder().images([crop_box(image, item['box']) for item in shoes])
    report['shoe_similarity'] = float(vectors[0] @ vectors[1])
assert len(shoes) == 1, report
assert shoes[0].get('grouped_count') == 2, report
assert shoes[0]['color'] == 'white', report
(root / 'outputs/user-outfit-pair-check.json').write_text(json.dumps(report, indent=2), encoding='utf-8')
print(json.dumps(report, indent=2), flush=True)
