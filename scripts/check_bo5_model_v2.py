"""Live wiring and reference-photo checks, not a held-out detector benchmark."""
import json
import time
from pathlib import Path
import requests

ROOT = Path(__file__).resolve().parents[1]
BASE = 'http://127.0.0.1:8000/api/discovery'


def main():
    capability = requests.get(BASE+'/capabilities', timeout=20).json()
    status = requests.get(BASE+'/status', timeout=20).json()
    assert len(capability['supported_types']) == 45
    assert len(capability['trained_type_classes']) == 35
    assert status['count'] == 5113
    manifest = json.loads((ROOT/'data/processed/bo5-real-expansion/manifest.json').read_text())
    backpack = next(row for row in manifest['products'] if row['article_type'] == 'Backpacks')
    references = [('outfit', Path('C:/Users/kasrawi/Downloads/tenu..png')),
                  ('backpack', ROOT/'data/processed/bo5-real-expansion'/f"{backpack['id']}.jpg")]
    report = {'capabilities': capability, 'catalogue_count': status['count'], 'references': []}
    for name, path in references:
        if not path.is_file():
            continue
        started = time.monotonic()
        with path.open('rb') as photo:
            response = requests.post(BASE+'/analyze-outfit', data={'refresh':'true'},
                                     files={'image': (path.name, photo, 'image/png' if path.suffix == '.png' else 'image/jpeg')}, timeout=240)
        response.raise_for_status()
        result = response.json()
        for item in result['items']:
            item.pop('preview', None)
        if name == 'outfit':
            assert {(item['kind'], item['color']) for item in result['items']} == {
                ('jackets','black'), ('tshirts','white'), ('jeans','blue'), ('sneakers','white')}, result['items']
        if name == 'backpack':
            assert [item['kind'] for item in result['items']] == ['backpacks'], result['items']
        report['references'].append({'reference': name, 'elapsed_seconds': round(time.monotonic()-started,2), **result})
        print(name, [(item['kind'], item['color']) for item in result['items']], flush=True)
    (ROOT.parent/'outputs/bo5-model-v2-live.json').write_text(json.dumps(report,indent=2),encoding='utf-8')


if __name__ == '__main__':
    main()
