"""Small local diagnostic, not an independent accuracy benchmark."""
import json
import sys
from pathlib import Path
from urllib.request import urlopen, Request
from urllib.parse import urlencode

import numpy as np
from PIL import Image

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from ai.vision.fashion_encoder import get_fashion_encoder, normalized
from ai.vision.outfit_detector import TOP_PROMPTS, COLORS, select_top_kind, select_color

ROOT = Path(__file__).resolve().parents[1]
encoder = get_fashion_encoder()
prompts = [prompt for values in TOP_PROMPTS.values() for prompt in values]
top_prototypes = normalized(encoder.texts(prompts).reshape(2, 3, -1).mean(axis=1))
report = {'note': 'Small catalogue diagnostic used during development, not held out. Type checks start from the known catalogue type to test preservation/refinement; ambiguous scores preserve that input. They do not measure end-to-end detection accuracy.', 'types': [], 'colors': [], 'references': []}
for kind, query, article in [('shirts', 'shirt', 'Shirts'), ('tshirts', 't-shirt', 'Tshirts')]:
    request = Request('http://127.0.0.1:8000/api/discovery/search', data=urlencode({'text': query}).encode())
    with urlopen(request, timeout=60) as response:
        products = [row for row in json.load(response)['results'] if row.get('article_type') == article][:16]
    images = [Image.open(ROOT / 'data/processed/discovery_images' / Path(row['image']).name).convert('RGB') for row in products]
    vectors = encoder.images(images)
    for row, vector in zip(products, vectors):
        predicted, margin = select_top_kind(kind, top_prototypes @ vector)
        report['types'].append({'title': row['title'], 'expected': kind, 'predicted': predicted, 'margin': margin, 'uncertain': margin < .015})
for color in ['blue', 'grey']:
    request = Request('http://127.0.0.1:8000/api/discovery/search', data=urlencode({'text': f'{color} jeans'}).encode())
    with urlopen(request, timeout=60) as response:
        products = [row for row in json.load(response)['results'] if row.get('color', '').lower() == color][:16]
    if not products:
        continue
    prototypes = encoder.texts([f'a {value} jeans' for value in COLORS])
    images = [Image.open(ROOT / 'data/processed/discovery_images' / Path(row['image']).name).convert('RGB') for row in products]
    vectors = encoder.images(images)
    for row, image, vector in zip(products, images, vectors):
        scores = prototypes @ vector
        selected, _ = select_color(image, scores)
        report['colors'].append({'title': row['title'], 'expected': color, 'before': COLORS[int(np.argmax(scores))], 'after': COLORS[selected]})
reference = Path('C:/Users/kasrawi/AppData/Local/Temp/codex-clipboard-535a76a2-059a-4e06-9de7-5ea655b13817.png')
if reference.exists():
    screenshot = Image.open(reference).convert('RGB')
    for label, bounds, kind, color in [('visible beige shirt', (266, 58, 624, 437), 'shirts', 'beige'), ('visible blue jeans', (309, 437, 548, 738), 'jeans', 'blue')]:
        piece = screenshot.crop(bounds)
        vector = encoder.images([piece])[0]
        detected_kind, margin = select_top_kind(kind, top_prototypes @ vector) if kind in TOP_PROMPTS else (kind, None)
        scores = encoder.texts([f'a {value} {"shirt" if detected_kind == "shirts" else detected_kind}' for value in COLORS]) @ vector
        selected, _ = select_color(piece, scores)
        report['references'].append({'label': label, 'kind': detected_kind, 'type_margin': margin, 'color_before': COLORS[int(np.argmax(scores))], 'color_after': COLORS[selected]})
for section in ['types', 'colors']:
    rows = report[section]
    print(section, len(rows), 'correct:', sum(row.get('after', row.get('predicted')) == row['expected'] for row in rows), flush=True)
print(json.dumps(report['references'], indent=2), flush=True)
output = ROOT.parent / 'outputs/detection-refinement-check.json'
output.write_text(json.dumps(report, indent=2), encoding='utf-8')
