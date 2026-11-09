"""Download a bounded photo shortlist for manual BO6 demo curation."""
import json
from pathlib import Path

import httpx
from scripts.evaluate_public_datasets import api, image_file

ROOT = Path(__file__).resolve().parents[1]
CACHE = ROOT / '.cache/public-datasets/products'


def main():
    dataset = 'ashraq/fashion-product-images-small'
    categories = {'Shirts': 6, 'Tshirts': 4, 'Jeans': 4, 'Trousers': 3, 'Jackets': 1}
    selected = []
    with httpx.Client(timeout=45) as client:
        revision = api(client, 'https://huggingface.co/api/datasets/' + dataset)['sha']
        for offset in (0, 2200, 7100, 12000, 18000, 24000, 31000, 39000):
            rows = api(client, 'https://datasets-server.huggingface.co/rows',
                       dict(dataset=dataset, config='default', split='train', offset=offset, length=100))
            for entry in rows['rows']:
                row = entry['row']
                category = row['articleType']
                if category not in categories or row.get('gender') != 'Women' or entry['truncated_cells']:
                    continue
                if sum(s['metadata']['articleType'] == category for s in selected) >= categories[category]:
                    continue
                source_id = str(row['id'])
                destination = CACHE / (source_id + '.jpg')
                image_file(client, row['image']['src'], destination)
                import hashlib
                selected.append(dict(source_id=source_id, title=row['productDisplayName'],
                    metadata={k:v for k,v in row.items() if k != 'image'},
                    image_sha256=hashlib.sha256(destination.read_bytes()).hexdigest(), row_index=entry['row_idx']))
            print(json.dumps(dict(scanned_offset=offset, candidates=len(selected))), flush=True)
    data = dict(dataset=dataset, revision=revision, samples=selected)
    (CACHE/'expanded-shortlist.json').write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding='utf-8')
    from PIL import Image, ImageDraw
    sheet = Image.new('RGB', (1050, ((len(selected)+6)//7)*190), 'white')
    draw = ImageDraw.Draw(sheet)
    for i, sample in enumerate(selected):
        img = Image.open(CACHE/(sample['source_id']+'.jpg')).convert('RGB')
        img.thumbnail((125,145))
        x,y = (i%7)*150, (i//7)*190
        sheet.paste(img,(x+(150-img.width)//2,y))
        draw.text((x+3,y+147),sample['source_id'],fill='black')
        draw.text((x+3,y+164),sample['metadata']['articleType'],fill='black')
    sheet.save(ROOT/'.cache/expanded-shortlist.jpg')
    print(json.dumps(selected,ensure_ascii=False),flush=True)


if __name__ == '__main__':
    main()
