"""Run the live outfit endpoint on available user-provided references."""
import io
import json
from pathlib import Path

import httpx
from PIL import Image

ROOT = Path(__file__).resolve().parents[2]
references = []
previous = ROOT / 'work/outfit-reference.jpg'
if previous.exists():
    references.append(('black jacket / white tee / blue jeans', Image.open(previous)))
screenshot = Path('C:/Users/kasrawi/AppData/Local/Temp/codex-clipboard-535a76a2-059a-4e06-9de7-5ea655b13817.png')
if screenshot.exists():
    references.append(('beige shirt / blue jeans (visible screenshot region)', Image.open(screenshot).crop((157, 57, 682, 738))))
report = []
for label, image in references:
    raw = io.BytesIO()
    image.convert('RGB').save(raw, format='JPEG')
    response = httpx.post('http://127.0.0.1:8000/api/discovery/analyze-outfit',
                          files={'image': ('reference.jpg', raw.getvalue(), 'image/jpeg')}, timeout=180)
    response.raise_for_status()
    result = response.json()
    for item in result['items']:
        item.pop('preview', None)
    report.append({'reference': label, **result})
    print(label, [(item['kind'], item['color']) for item in result['items']], flush=True)
(ROOT / 'outputs/outfit-refinement-live.json').write_text(json.dumps(report, indent=2), encoding='utf-8')
