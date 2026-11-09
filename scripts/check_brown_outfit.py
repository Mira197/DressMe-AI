"""Regression on the user's brown jacket outfit: whole objects, not fragments."""
import requests, json
from pathlib import Path
source = Path('C:/Users/kasrawi/Downloads/téléchargement (6).jpg')
with source.open('rb') as image:
    response = requests.post('http://127.0.0.1:8000/api/discovery/analyze-outfit',
        files={'image':(source.name,image,'image/jpeg')},data={'refresh':'true'},timeout=240)
response.raise_for_status()
data = response.json()
for item in data['items']:
    item.pop('preview',None)
Path('../outputs/brown-outfit-after.json').write_text(json.dumps(data,indent=2),encoding='utf-8')
print([(item['kind'],item['color'],item.get('secondary_color'),item.get('style'),item.get('style_margin')) for item in data['items']],flush=True)
assert len(data['items']) == 6
assert {item['kind'] for item in data['items']} == {'jackets','handbags','necklaces','tank_tops','jeans','sneakers'}
assert next(item for item in data['items'] if item['kind']=='handbags')['color'] == 'brown'
assert next(item for item in data['items'] if item['kind']=='jackets')['color'] == 'brown'

assert next(item for item in data['items'] if item['kind']=='sneakers')['color'] == 'white'
assert next(item for item in data['items'] if item['kind']=='jeans')['style'] == 'baggy'
assert all('secondary_color' in item and 'style' in item for item in data['items'])
