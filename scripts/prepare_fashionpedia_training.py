"""Prepare a licensed, image-grouped real-photo sample using official human annotations."""
import argparse
import hashlib
import io
import json
import heapq
import re
from collections import Counter,defaultdict
from concurrent.futures import ThreadPoolExecutor,as_completed
from pathlib import Path
import ijson
import requests
from PIL import Image,ImageOps
from ai.vision.fashionpedia_data import SOURCE,ALLOWED_LICENSES,target_labels,RemoteImages

ROOT=Path(__file__).resolve().parents[1]
DATA=ROOT/'data/processed/fashionpedia'


def stream(path,key):
    with path.open('rb') as raw:
        yield from ijson.items(raw,key+'.item',use_float=True)


def file_sha256(path):
    with path.open('rb') as raw:return hashlib.file_digest(raw,'sha256').hexdigest()


def ensure_annotations():
    DATA.mkdir(parents=True,exist_ok=True)
    for name in ['instances_attributes_train2020.json','instances_attributes_val2020.json']:
        path=DATA/name
        if path.is_file():continue
        url=SOURCE+'annotations/'+name
        temporary=path.with_suffix('.json.part')
        offset=temporary.stat().st_size if temporary.exists() else 0
        headers={'Range':f'bytes={offset}-'} if offset else {}
        with requests.get(url,headers=headers,stream=True,timeout=(10,60)) as response:
            response.raise_for_status()
            if offset and response.status_code!=206:raise ValueError('Server did not resume annotation download')
            with temporary.open('ab' if offset else 'wb') as output:
                total=offset
                for chunk in response.iter_content(1024*1024):
                    output.write(chunk);total+=len(chunk)
                    if total>700*1024*1024:raise ValueError('Unexpected annotation size')
                    if total//(32*1024*1024)!=(total-len(chunk))//(32*1024*1024):print(name,total//(1024*1024),'MB',flush=True)
        temporary.replace(path)


def prepare(per_type=40,per_style=80):
    ensure_annotations()
    val=json.loads((DATA/'instances_attributes_val2020.json').read_text(encoding='utf-8'))
    categories={row['id']:row['name'] for row in val['categories']}
    licenses={row['id']:row for row in val['licenses']}
    buckets=defaultdict(list)
    image_maps={}
    for source_split,filename in [('train','instances_attributes_train2020.json'),('test','instances_attributes_val2020.json')]:
        path=DATA/filename
        images={row['id']:row for row in stream(path,'images') if row['license'] in ALLOWED_LICENSES and re.fullmatch(r'[0-9a-f]{32}\.jpg',row['file_name'])}
        image_maps[source_split]=images
        for annotation in stream(path,'annotations'):
            image=images.get(annotation['image_id'])
            if image is None or annotation.get('iscrowd') or annotation['category_id']>26:continue
            x,y,w,h=annotation['bbox']
            if min(w,h)<24 or w*h<image['width']*image['height']*.0005:continue
            labels=target_labels(annotation,categories)
            initial_split='test' if source_split=='test' else ('validation' if int(hashlib.sha256(image['file_name'].encode()).hexdigest()[:8],16)%100>=80 else 'train')
            row={'id':f"{source_split}-{annotation['id']}",'annotation_id':annotation['id'], 'image_id':image['id'],
                 'source_split':source_split,'split':initial_split,'file_name':image['file_name'],
                 'bbox':annotation['bbox'],'category_id':annotation['category_id'],
                 'attribute_ids':annotation.get('attribute_ids',[]),'labels':labels,
                 'original_url':image.get('original_url'),'license':licenses[image['license']],
                 'width':image['width'],'height':image['height']}
            rank=int(hashlib.sha256(row['id'].encode()).hexdigest()[:12],16)
            for task,label in labels.items():
                budget=per_type if task=='coarse_type' else per_style
                if initial_split!='train':budget=max(8,budget//4)
                bucket=buckets[(task,label,initial_split)]
                candidate=(-rank,row['id'],row)
                if len(bucket)<budget:heapq.heappush(bucket,candidate)
                elif candidate>bucket[0]:heapq.heapreplace(bucket,candidate)
        print(source_split,'eligible photos',len(images),'candidate buckets',len(buckets),flush=True)
    selected={row['id']:row for bucket in buckets.values() for _,_,row in bucket}
    grouped=defaultdict(list)
    for row in selected.values():grouped[(row['source_split'],row['file_name'])].append(row)
    print('selected',len(selected),'crops from',len(grouped),'photos',flush=True)
    sources={name:RemoteImages(name) for name in ['train','test']}
    print('archive indexes ready; individual images will be fetched with checked byte ranges',flush=True)
    (DATA/'images').mkdir(exist_ok=True);(DATA/'crops').mkdir(exist_ok=True)
    failures=[];ready=[]
    def fetch(key,rows):
        source_split,name=key
        path=DATA/'images'/name
        if not path.is_file():
            raw=sources[source_split].read(name)
            with Image.open(io.BytesIO(raw)) as photo:photo.verify()
            path.write_bytes(raw)
        with Image.open(path) as photo:
            photo=ImageOps.exif_transpose(photo).convert('RGB')
            if photo.size!=(rows[0]['width'],rows[0]['height']):raise ValueError('Source image dimensions differ from annotations')
            image_hash=hashlib.sha256(photo.resize((96,96)).tobytes()).hexdigest()
            for row in rows:
                x,y,w,h=row['bbox'];box=(max(0,int(x)),max(0,int(y)),min(photo.width,int(x+w)),min(photo.height,int(y+h)))
                if box[2]-box[0]<16 or box[3]-box[1]<16:raise ValueError('Empty annotation crop')
                crop=photo.crop(box);crop.thumbnail((512,512))
                crop_path=DATA/'crops'/(row['id']+'.jpg');crop.save(crop_path,quality=95)
                row.update(crop=str(crop_path.relative_to(ROOT)).replace('\\','/'),image_hash=image_hash,
                           crop_hash=hashlib.sha256(crop.resize((96,96)).tobytes()).hexdigest())
                row['split']='test' if source_split=='test' else ('validation' if int(image_hash[:8],16)%100>=80 else 'train')
        return rows
    with ThreadPoolExecutor(max_workers=6) as pool:
        futures={pool.submit(fetch,key,rows):key for key,rows in grouped.items()}
        for index,future in enumerate(as_completed(futures),1):
            try:ready.extend(future.result())
            except Exception as error:failures.append({'photo':futures[future],'error':str(error)})
            if index%50==0 or index==len(futures):
                print('photos',index,'/',len(futures),'crops',len(ready),'failures',len(failures),flush=True)
    # Deduplicate complete-photo identities across official/source splits first.
    test_hashes={row['image_hash'] for row in ready if row['split']=='test'}
    seen_crops=set();clean=[]
    for row in sorted(ready,key=lambda row:(row['split']!='test',row['id'])):
        if row['split']!='test' and row['image_hash'] in test_hashes:continue
        if row['crop_hash'] in seen_crops:continue
        seen_crops.add(row['crop_hash']);clean.append(row)
    summary={}
    for row in clean:
        for task,label in row['labels'].items():
            counts=summary.setdefault(task,{}).setdefault(label,Counter());counts[row['split']]+=1
    manifest={'dataset':'Fashionpedia','source':SOURCE,'annotation_source':'official human boxes and attributes',
              'annotation_sha256':{name:file_sha256(DATA/name) for name in ['instances_attributes_train2020.json','instances_attributes_val2020.json']},
              'license_ids_used':sorted(ALLOWED_LICENSES),'user_images_used':False,'synthetic_images_used':False,
              'split_strategy':'Official val held out as test; official train grouped by full-photo pixel hash 80/20; exact duplicate crops removed',
              'samples':clean,'counts':summary,'failures':failures,
              'limitations':'Sampled subset. No color ground truth. Main garment parts excluded from product training. Some types/styles may lack enough examples.'}
    (DATA/'manifest.json').write_text(json.dumps(manifest,indent=2),encoding='utf-8')
    print(json.dumps({'crops':len(clean),'photos':len({row['image_hash'] for row in clean}),'counts':summary,'failures':len(failures)},indent=2),flush=True)
    if not clean:raise ValueError('No real photos were downloaded')

if __name__=='__main__':
    parser=argparse.ArgumentParser();parser.add_argument('--per-type',type=int,default=40);parser.add_argument('--per-style',type=int,default=80)
    args=parser.parse_args();prepare(args.per_type,args.per_style)
