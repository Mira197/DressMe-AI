"""Train/evaluate real-photo classifiers with held-out photo groups and activation gates.

Frozen FashionCLIP features; Grounding DINO and the CLIP backbone are not fine-tuned.
"""
import json
import hashlib
from collections import Counter
from datetime import datetime,timezone
from pathlib import Path
import numpy as np
from PIL import Image
from ai.vision.fashion_encoder import get_fashion_encoder,normalized,MODEL_ID,MODEL_REVISION
from ai.vision.outfit_styles import style_prompt
from ai.vision.real_photo_head import DIRECTORY,train_linear,model_scores,metrics,review_threshold

ROOT=Path(__file__).resolve().parents[1]
DATA=ROOT/'data/processed/fashionpedia'
BASE_LABELS={0:'shirt',1:'top',2:'sweater',3:'cardigan',4:'jacket',5:'vest',6:'pants',8:'skirt',9:'coat',10:'dress'}


def baseline(encoder,task,names,rows,vectors):
    if task=='coarse_type':
        prototypes=[]
        for label in names:
            nouns=[name.strip() for name in label.split(',')]
            prompts=[f'a photo of a {noun}' for noun in nouns]+[f'a {noun} fashion product' for noun in nouns]
            prototypes.append(normalized(encoder.texts(prompts).mean(axis=0)))
        return vectors@np.asarray(prototypes).T
    scores=[];cache={}
    for row,vector in zip(rows,vectors):
        category=row['category_id']
        if category not in cache:
            cache[category]=encoder.texts([style_prompt(BASE_LABELS.get(category,'clothing'),name) for name in names])
        scores.append(cache[category]@vector)
    return np.asarray(scores)


def train():
    import torch
    torch.set_num_threads(4)
    manifest=json.loads((DATA/'manifest.json').read_text(encoding='utf-8'))
    samples=manifest['samples']
    groups={split:{row['image_hash'] for row in samples if row['split']==split} for split in ['train','validation','test']}
    assert not groups['train']&groups['validation'] and not (groups['train']|groups['validation'])&groups['test']
    cache=DATA/'embeddings'/MODEL_REVISION[:12];cache.mkdir(parents=True,exist_ok=True)
    encoder=get_fashion_encoder();vectors={}
    pending=[]
    for row in samples:
        path=cache/(row['crop_hash']+'.npy')
        if path.is_file():
            vector=np.load(path,allow_pickle=False)
            if vector.shape==(512,) and np.isfinite(vector).all():vectors[row['id']]=vector;continue
        pending.append(row)
    for offset in range(0,len(pending),8):
        batch=pending[offset:offset+8]
        images=[]
        for row in batch:
            with Image.open(ROOT/row['crop']) as photo:images.append(photo.convert('RGB').copy())
        features=encoder.images(images)
        for row,vector in zip(batch,features):
            vectors[row['id']]=vector;np.save(cache/(row['crop_hash']+'.npy'),vector,allow_pickle=False)
        if offset%64==0 or offset+8>=len(pending):print('embedded',min(offset+8,len(pending)),'/',len(pending),flush=True)
    predictions=[]
    report={'created_at':datetime.now(timezone.utc).isoformat(),'manifest_sha256':hashlib.sha256((DATA/'manifest.json').read_bytes()).hexdigest(),'annotation_sha256':manifest.get('annotation_sha256',{}),'dataset':'Fashionpedia official annotations',
            'real_photo_crops':len(samples),'unique_photos':len(set.union(*groups.values())),
            'frozen_encoder':MODEL_ID,'encoder_revision':MODEL_REVISION,
            'backbone_finetuned':False,'box_detector_finetuned':False,'color_model_trained':False,
            'split_strategy':manifest['split_strategy'],'tasks':{},
            'limitations':['Sampled real-photo subset, not full Fashionpedia benchmark.','Human box crops are used; these are classification metrics, not detector mAP.',
                           'Some categories/styles are coarse or missing. No color annotations are available.',
                           'Splits separate normalized photo identities, not verified wearer or garment identities; near-duplicate views can remain.',
                           'Validation thresholds are small-sample estimates, not guaranteed or calibrated probabilities.']}
    registry={'version':1,'dataset':'Fashionpedia','tasks':{}}
    DIRECTORY.mkdir(parents=True,exist_ok=True)
    for task in ['coarse_type','pants_style','top_fit','dress_length']:
        rows=[row for row in samples if task in row['labels']]
        counts={split:Counter(row['labels'][task] for row in rows if row['split']==split) for split in groups}
        minimum=15 if task=='coarse_type' else 25
        names=sorted(name for name,n in counts['train'].items() if n>=minimum and counts['validation'][name]>=3 and counts['test'][name]>=3)
        if len(names)<2:
            report['tasks'][task]={'trained':False,'reason':'Insufficient independently grouped labelled examples','counts':counts};continue
        parts={split:[row for row in rows if row['split']==split and row['labels'][task] in names] for split in groups}
        x={split:np.stack([vectors[row['id']] for row in data]) for split,data in parts.items()}
        y={split:[row['labels'][task] for row in data] for split,data in parts.items()}
        base={split:baseline(encoder,task,names,parts[split],x[split]) for split in ['validation','test']}
        candidates=[]
        centers=normalized(np.stack([x['train'][np.asarray(y['train'])==name].mean(axis=0) for name in names]))
        centroid={'mean':np.zeros(512,dtype='float32'),'scale':np.ones(512,dtype='float32'),
                  'weights':centers.T,'bias':np.zeros(len(names),dtype='float32')}
        candidates.append(('centroid',centroid))
        for alpha in [1.,10.,100.]:candidates.append((f'balanced_ridge_{alpha}',train_linear(x['train'],y['train'],names,alpha)))
        evaluated=[(name,model,metrics(model_scores(model,x['validation']),y['validation'],names)) for name,model in candidates]
        algorithm,model,validation=max(evaluated,key=lambda item:(item[2]['macro_recall'],item[2]['top1_accuracy']))
        validation_baseline=metrics(base['validation'],y['validation'],names)
        scores={split:model_scores(model,x[split]) for split in ['validation','test']}
        test=metrics(scores['test'],y['test'],names);test_baseline=metrics(base['test'],y['test'],names)
        for index,row in enumerate(parts['test']):
            predictions.append({'task':task,'sample_id':row['id'],'image_hash':row['image_hash'],'truth':y['test'][index],
                'predicted':names[int(np.argmax(scores['test'][index]))],'baseline':names[int(np.argmax(base['test'][index]))]})
        policy=review_threshold(scores['validation'],y['validation'],names,precision=.9)
        validation_improved=validation['macro_recall']>=validation_baseline['macro_recall']+.02 and validation['top1_accuracy']>=validation_baseline['top1_accuracy']
        safety_pass=test['macro_recall']>=test_baseline['macro_recall']-.03
        selective_test=None
        if policy:
            order=np.argsort(-scores['test'],axis=1)
            guesses=np.asarray(names)[order[:,0]]
            margins=scores['test'][np.arange(len(order)),order[:,0]]-scores['test'][np.arange(len(order)),order[:,1]]
            accepted=(margins>=policy['margin_threshold'])&np.isin(guesses,policy['allowed_labels'])
            selective_test={'accepted':int(accepted.sum()),'total':len(order),'coverage':float(accepted.mean()),
                            'precision':float(np.mean(guesses[accepted]==np.asarray(y['test'])[accepted])) if accepted.any() else None}
        selective_safe=bool(selective_test and selective_test['accepted']>=10 and selective_test['precision']>=.85)
        active=bool(validation_improved and safety_pass and policy and selective_safe)
        np.savez_compressed(DIRECTORY/(task+'.npz'),labels=np.asarray(names),**model)
        config={'active':active,**(policy or {}),'algorithm':algorithm,
                'validation_improved':validation_improved,'heldout_safety_check':safety_pass, 'selective_test':selective_test}
        registry['tasks'][task]=config
        report['tasks'][task]={'trained':True,'algorithm':algorithm,'labels':names,'counts':counts,
                'selected_on':'validation macro recall then accuracy; test not used for parameter fitting',
                'candidate_validation':{name:result for name,_,result in evaluated},
                'validation':validation,'baseline_validation':validation_baseline,'test':test,'baseline_test':test_baseline,
                'activation':config}
        print(task,'classes',len(names),'test',round(test['top1_accuracy'],4),'baseline',round(test_baseline['top1_accuracy'],4),'active',active,flush=True)
    (DIRECTORY/'training-report.json').write_text(json.dumps(report,indent=2),encoding='utf-8')
    (DIRECTORY/'evaluation-predictions.json').write_text(json.dumps(predictions,indent=2),encoding='utf-8')
    (DIRECTORY/'checksums.json').write_text(json.dumps({p.name:hashlib.sha256(p.read_bytes()).hexdigest() for p in DIRECTORY.glob('*.npz')},indent=2),encoding='utf-8')
    (DIRECTORY/'registry.json').write_text(json.dumps(registry,indent=2),encoding='utf-8')
    (ROOT.parent/'outputs/bo5-fashionpedia-training.json').write_text(json.dumps(report,indent=2),encoding='utf-8')
    (DIRECTORY/'MODEL_CARD.md').write_text('# BO5 real-photo supervised heads\n\nFrozen FashionCLIP embeddings with supervised centroid/ridge classification, trained on Fashionpedia human-annotated garment crops. No original user photos are used. Grounding DINO and FashionCLIP backbone weights are unchanged.\n\nSee training-report.json for per-task held-out metrics, baseline comparisons and activation gates; inactive candidates are not deployed. Data labels do not include colors. These are crop-classification results, not bounding-box detection accuracy.\n\nSource: https://github.com/cvdfoundation/fashionpedia\nDataset terms: https://fashionpedia.github.io/home/data_license.html\nThe manifest retains original image URLs, image licenses, boxes, attributes and photo-grouped splits.\n',encoding='utf-8')
    print('training complete; report:',DIRECTORY/'training-report.json',flush=True)

if __name__=='__main__':train()
