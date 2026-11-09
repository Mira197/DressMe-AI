"""Regressions on the user's original single-watch product photos."""
import json
import time
from pathlib import Path
import requests

ROOT = Path(__file__).resolve().parents[2]
sources = [Path('C:/Users/kasrawi/Downloads/watch..jpg'),
           Path('C:/Users/kasrawi/Downloads/watch.jpg')]
report = []
for source in sources:
    if not source.exists():
        continue
    started = time.monotonic()
    with source.open('rb') as photo:
        response = requests.post('http://127.0.0.1:8000/api/discovery/analyze-outfit',
                                 data={'refresh':'true'}, files={'image':(source.name,photo,'image/jpeg')}, timeout=240)
    response.raise_for_status()
    analysis = response.json()
    for item in analysis['items']:
        item.pop('preview', None)
    row = {'file':source.name,'elapsed_seconds':round(time.monotonic()-started,2), **analysis}
    report.append(row)
    (ROOT/'outputs/watch-components-regression.json').write_text(json.dumps(report,indent=2),encoding='utf-8')
    assert [item['kind'] for item in analysis['items']] == ['watches'], analysis['items']
    if source.name == 'watch..jpg':
        assert (analysis['items'][0]['color'], analysis['items'][0]['secondary_color']) == ('brown', 'black')
    print(source.name, 'one watch', analysis['items'][0].get('component_count',1), 'regions', flush=True)
assert report, 'No reference image was available'
