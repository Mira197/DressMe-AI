"""Live regression check using the watch region of the user-provided screenshot."""
import io
import json
import sys
from threading import RLock
from pathlib import Path

import httpx
from PIL import Image

root = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(root / 'DressMe-AI'))
source = Path('C:/Users/kasrawi/AppData/Local/Temp/codex-clipboard-a494ad2b-9c3e-495b-861c-f756382e5429.png')
image = Image.open(source).convert('RGB').crop((160, 180, 550, 560))
image.save(root / 'work/watch-reference.png')
raw = io.BytesIO()
image.save(raw, format='PNG')
files = {'image': ('watch.png', raw.getvalue(), 'image/png')}
with httpx.Client(timeout=180) as client:
    response = client.post('http://127.0.0.1:8000/api/discovery/analyze-outfit', files=files)
    response.raise_for_status()
    analysis = response.json()
    parts = [{key: item[key] for key in ('kind', 'color', 'box')} for item in analysis['items'] if item['kind'] == 'watches']
    assert parts, 'The reference watch must be detected'
    response = client.post('http://127.0.0.1:8000/api/discovery/search-outfit', files=files, data={'parts': json.dumps(parts)})
    response.raise_for_status()
    search = response.json()
    assert any(group['results'] for group in search['groups']), 'Watch must have catalogue matches'
    for item in analysis['items']:
        item.pop('preview', None)
    summary = [{'kind': group['kind'], 'color': group['color'], 'matches': len(group['results']),
                'examples': [product['title'] for product in group['results'][:3]]} for group in search['groups']]
    # Force the reported incorrect detector label and verify crop refinement repairs it.
    from ai.vision.outfit_detector import OutfitDetector
    detector = object.__new__(OutfitDetector)
    detector.lock = RLock()
    detector.prototype_cache = {}
    wrong = {**parts[0], 'kind': 'jackets', 'category': 'Outerwear'}
    detector.detect = lambda picture: [dict(wrong)]
    corrected = detector._analyze(image)['items'][0]
    assert corrected['kind'] == 'watches', corrected
    corrected.pop('preview', None)
    report = {'analysis': analysis, 'search': summary, 'forced_jacket_correction': corrected}
    (root / 'outputs/watch-search-check.json').write_text(json.dumps(report, indent=2), encoding='utf-8')
    print(json.dumps(summary, indent=2), flush=True)
    print('Forced Jacket label corrected to:', corrected['kind'], flush=True)
