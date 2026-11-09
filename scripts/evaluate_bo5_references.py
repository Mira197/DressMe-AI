"""Repeatable reference regressions, NOT a held-out accuracy benchmark."""
import json
import time
from pathlib import Path
from collections import Counter
import requests

ROOT = Path(__file__).resolve().parents[1]
OUTPUT = ROOT.parent/'outputs/bo5-robustness-evaluation.json'
BASE = 'http://127.0.0.1:8000/api/discovery'

def run():
    manifest = json.loads((ROOT/'data/processed/bo5-real-expansion/manifest.json').read_text())
    backpack = next(row for row in manifest['products'] if row['article_type']=='Backpacks')
    cases = [
        ('brown_outfit',Path('C:/Users/kasrawi/Downloads/téléchargement (6).jpg'),
         [('jackets','brown'),('necklaces','silver'),('handbags','brown'),('tank_tops','cream'),('jeans','blue'),('sneakers','white')]),
        ('black_jacket_outfit',Path('C:/Users/kasrawi/Downloads/tenu..png'),
         [('jackets','black'),('tshirts','white'),('jeans','blue'),('sneakers','white')]),
        ('brown_watch',Path('C:/Users/kasrawi/Downloads/watch..jpg'),[('watches','brown')]),
        ('blue_watch',Path('C:/Users/kasrawi/Downloads/watch.jpg'),[('watches','blue')]),
        ('backpack',ROOT/'data/processed/bo5-real-expansion'/f"{backpack['id']}.jpg",None),
    ]
    report = {'scope':'Known reference regressions; not independent detection/color accuracy',
              'capabilities':requests.get(BASE+'/capabilities',timeout=20).json(), 'cases':[]}
    for name,path,expected in cases:
        started = time.monotonic()
        row = {'name':name,'passed':False}
        try:
            if not path.is_file(): raise ValueError('Reference file is missing')
            with path.open('rb') as image:
                response = requests.post(BASE+'/analyze-outfit',files={'image':(path.name,image,'image/png' if path.suffix=='.png' else 'image/jpeg')},timeout=300)
            response.raise_for_status()
            analysis = response.json()
            for item in analysis['items']:item.pop('preview',None)
            actual = [(item['kind'],item['color']) for item in analysis['items']]
            errors = []
            if analysis.get('feedback_applied'):errors.append('Human memory bypassed the models')
            if expected is not None and Counter(actual) != Counter(expected):errors.append(f'Expected {expected}; received {actual}')
            if name=='backpack' and [item['kind'] for item in analysis['items']] != ['backpacks']:errors.append('Backpack detection mismatch')
            if name=='brown_outfit' and next((item.get('style') for item in analysis['items'] if item['kind']=='jeans'),None)!='baggy':errors.append('Baggy suggestion changed')
            if name=='brown_watch' and analysis['items'][0].get('secondary_color')!='black':errors.append('Watch dial accent mismatch')
            row.update(passed=not errors,errors=errors,analysis=analysis)
        except Exception as error:
            row['errors'] = [str(error)]
        row['elapsed_seconds'] = round(time.monotonic()-started,2)
        report['cases'].append(row)
        report['passed'] = sum(case['passed'] for case in report['cases'])
        report['total'] = len(cases)
        OUTPUT.parent.mkdir(parents=True,exist_ok=True)
        OUTPUT.write_text(json.dumps(report,indent=2),encoding='utf-8')
        print(name, 'PASS' if row['passed'] else 'FAIL', row['elapsed_seconds'], row.get('errors'),flush=True)
    assert report['passed']==report['total'], f"See {OUTPUT}"

if __name__=='__main__':run()
