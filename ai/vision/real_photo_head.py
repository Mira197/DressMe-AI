"""Small supervised heads on frozen FashionCLIP, trained on real annotated outfits."""
import json
import logging
from functools import lru_cache
from pathlib import Path
import numpy as np

DIRECTORY=Path(__file__).resolve().parents[2]/'models/bo5/fashionpedia'
TASKS={'coarse_type','pants_style','top_fit','dress_length'}
KIND_COARSE={
    **dict.fromkeys(['shirts','blouses'],'shirt, blouse'),
    **dict.fromkeys(['tshirts','tank_tops','sweatshirts','hoodies'],'top, t-shirt, sweatshirt'),
    'sweaters':'sweater','cardigans':'cardigan','jackets':'jacket','blazers':'jacket','coats':'coat',
    **dict.fromkeys(['jeans','trousers','track_pants','capris','leggings'],'pants'),
    'shorts':'shorts','skirts':'skirt','dresses':'dress','sunglasses':'glasses',
    'hats':'hat','caps':'hat','gloves':'glove','watches':'watch','belts':'belt','socks':'sock',
    **dict.fromkeys(['shoes','sneakers','boots','sandals','slippers','heels','flats','loafers'],'shoe'),
    **dict.fromkeys(['bags','handbags','backpacks','wallets'],'bag, wallet'),'scarves':'scarf'}


def task_for_kind(kind):
    if kind in {'jeans','trousers','track_pants','capris','leggings'}:return 'pants_style'
    if kind in {'shirts','blouses','tshirts','tank_tops','sweatshirts','hoodies','sweaters','cardigans','jackets','coats','blazers'}:return 'top_fit'
    if kind in {'dresses','skirts'}:return 'dress_length'
    return None


def train_linear(vectors,labels,names,alpha):
    x=np.asarray(vectors,dtype=np.float64)
    ids=np.asarray([names.index(label) for label in labels])
    counts=np.bincount(ids,minlength=len(names))
    weights=len(x)/(len(names)*counts[ids])
    mean=np.average(x,axis=0,weights=weights)
    scale=np.sqrt(np.average((x-mean)**2,axis=0,weights=weights)).clip(.005)
    z=(x-mean)/scale
    y=np.eye(len(names))[ids]
    bias=np.average(y,axis=0,weights=weights)
    matrix=z.T@(z*weights[:,None])+alpha*np.eye(z.shape[1])
    coefficients=np.linalg.solve(matrix,z.T@((y-bias)*weights[:,None]))
    return {'mean':mean.astype('float32'),'scale':scale.astype('float32'),
            'weights':coefficients.astype('float32'),'bias':bias.astype('float32')}


def model_scores(model,vectors):
    return ((np.asarray(vectors)-model['mean'])/model['scale'])@model['weights']+model['bias']


def metrics(scores,labels,names):
    guesses=np.asarray(names)[np.argmax(scores,axis=1)]
    actual=np.asarray(labels)
    return {'samples':len(labels),'top1_accuracy':float(np.mean(guesses==actual)),
            'macro_recall':float(np.mean([np.mean(guesses[actual==label]==label) for label in names if np.any(actual==label)])),
            'per_class_recall':{label:float(np.mean(guesses[actual==label]==label)) for label in names if np.any(actual==label)}}


def review_threshold(scores,labels,names,precision=.9):
    order=np.argsort(-scores,axis=1)
    margins=scores[np.arange(len(scores)),order[:,0]]-scores[np.arange(len(scores)),order[:,1]]
    predicted=np.asarray(names)[order[:,0]]
    actual=np.asarray(labels)
    best=None
    for threshold in np.unique(np.concatenate(([0.],np.quantile(margins,np.arange(.1,1,.1))))):
        selected=margins>=threshold
        allowed=[];class_evidence={}
        for name in names:
            mask=selected&(predicted==name)
            if int(mask.sum())>=3:
                rate=float(np.mean(actual[mask]==name))
                class_evidence[name]={'validation_predictions':int(mask.sum()),'precision':rate}
                if rate>=precision:allowed.append(name)
        accepted=selected&np.isin(predicted,allowed)
        if accepted.sum()<20 or len(allowed)<2:continue
        candidate={'margin_threshold':float(threshold),'allowed_labels':allowed,
                   'validation_accepted':int(accepted.sum()),'validation_precision':float(np.mean(actual[accepted]==predicted[accepted])),
                   'validation_coverage':float(accepted.mean()),'per_class_evidence':class_evidence}
        if best is None or candidate['validation_coverage']>best['validation_coverage']:best=candidate
    return best


@lru_cache(maxsize=1)
def load_heads():
    path=DIRECTORY/'registry.json'
    if not path.is_file():return {}
    try:
        registry=json.loads(path.read_text(encoding='utf-8'))
        heads={}
        for task,config in registry.get('tasks',{}).items():
            if task not in TASKS or not config.get('active'):continue
            with np.load(DIRECTORY/(task+'.npz'),allow_pickle=False) as raw:
                model={key:raw[key].copy() for key in ['mean','scale','weights','bias','labels']}
            if (model['labels'].ndim!=1 or len(model['labels'])<2
                    or model['bias'].shape!=(len(model['labels']),)
                    or not isinstance(config.get('allowed_labels'),list)
                    or not set(config['allowed_labels']).issubset(set(model['labels'].tolist()))
                    or not np.isfinite(config['margin_threshold']) or config['margin_threshold']<0
                    or model['weights'].shape!=(512,len(model['labels'])) or model['mean'].shape!=(512,)
                    or model['scale'].shape!=(512,) or np.any(model['scale']<=0)
                    or not all(np.isfinite(model[key]).all() for key in ['mean','scale','weights','bias'])):
                raise ValueError('Invalid supervised head')
            heads[task]=(model,config)
        return heads
    except (OSError,ValueError,KeyError,TypeError):
        logging.getLogger(__name__).warning('Supervised real-photo heads unavailable; using existing models')
        return {}


def predict_real(task,vector):
    loaded=load_heads().get(task)
    if loaded is None or len(vector)!=512:return None
    model,config=loaded
    scores=model_scores(model,np.asarray(vector)[None])[0]
    order=np.argsort(-scores)
    label=str(model['labels'][order[0]])
    margin=float(scores[order[0]]-scores[order[1]])
    if label not in config['allowed_labels'] or margin<config['margin_threshold']:return None
    return {'label':label,'margin':margin,'score':float(scores[order[0]]),'source':'fashionpedia_supervised'}


def predict_style(kind,vector,baseline_style=None,requested_style=None):
    task=task_for_kind(kind)
    loaded=load_heads().get(task)
    if loaded is None:return None
    labels=set(loaded[0]['labels'].tolist())
    # Partial training vocabularies must never replace unsupported styles.
    if baseline_style and baseline_style not in labels:return None
    if requested_style and requested_style not in labels:return None
    return predict_real(task,vector)


def verify_kind(kind,vector,known_kind=None,known_score=0,known_margin=0):
    expected=KIND_COARSE.get(kind)
    loaded=load_heads().get('coarse_type')
    if loaded is None or expected not in loaded[1]['allowed_labels']:return None
    prediction=predict_real('coarse_type',vector)
    if prediction is None:return None
    agrees=prediction['label']==expected
    # A new domain head is supporting evidence, not a lone authority against
    # an existing detection. Require the independent catalogue head to agree
    # before surfacing a contradictory family suggestion.
    if not agrees and not (KIND_COARSE.get(known_kind)==prediction['label'] and known_score>=.65 and known_margin>=.08):
        return None
    return {**prediction,'expected':expected,'agrees':agrees}
