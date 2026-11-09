"""Download a small everyday clothing shortlist. Tunisian illustrations are versioned assets."""
import hashlib
import json
from pathlib import Path

import httpx
from PIL import Image, ImageDraw
from scripts.evaluate_public_datasets import api, image_file

ROOT=Path(__file__).resolve().parents[1]
CACHE=ROOT/'.cache/public-datasets/products'
def main():
    samples=[]
    with httpx.Client(timeout=30,headers={'User-Agent':'DressMeBO6/1.0 (local academic prototype)'}) as client:
        dataset='ashraq/fashion-product-images-small'
        revision=api(client,'https://huggingface.co/api/datasets/'+dataset)['sha']
        categories={'Heels':2,'Flats':2,'Sandals':2,'Leggings':1,'Shorts':1,'Track Pants':1,'Blazers':1,'Sweaters':1}
        for offset in (0,1000,3000,6000,10000,15000,20000,26000,33000,40000):
            rows=api(client,'https://datasets-server.huggingface.co/rows',dict(dataset=dataset,config='default',split='train',offset=offset,length=100))
            for entry in rows['rows']:
                row=entry['row']; category=row['articleType']
                if category not in categories or row.get('gender')!='Women' or entry['truncated_cells']:
                    continue
                if sum(s['metadata'].get('articleType')==category for s in samples)>=categories[category]:
                    continue
                identifier=str(row['id']); path=CACHE/(identifier+'.jpg')
                image_file(client,row['image']['src'],path)
                samples.append(dict(source_id=identifier,title=row['productDisplayName'],revision=revision,
                    metadata={k:v for k,v in row.items() if k!='image'},
                    image_sha256=hashlib.sha256(path.read_bytes()).hexdigest()))
            print(json.dumps(dict(offset=offset,candidates=len(samples))),flush=True)
    manifest=dict(samples=samples,dataset=dataset,revision=revision)
    (CACHE/'cultural-shortlist.json').write_text(json.dumps(manifest,ensure_ascii=False,indent=2),encoding='utf-8')
    sheet=Image.new('RGB',(1000,((len(samples)+4)//5)*250),'white'); draw=ImageDraw.Draw(sheet)
    for i,s in enumerate(samples):
        im=Image.open(CACHE/(s['source_id']+'.jpg')).convert('RGB'); im.thumbnail((180,205))
        x,y=(i%5)*200,(i//5)*250; sheet.paste(im,(x,y)); draw.text((x,y+207),s['source_id'],fill='black')
        draw.text((x,y+225),s['metadata'].get('articleType',s['title'])[:25],fill='black')
    sheet.save(ROOT/'.cache/cultural-shortlist.jpg')
    print(json.dumps(samples,ensure_ascii=False),flush=True)


if __name__=='__main__':
    main()
