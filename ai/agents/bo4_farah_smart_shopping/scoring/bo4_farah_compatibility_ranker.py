"""Shared Colab/runtime type-aware ranker. Import never loads a vision model.

Raw logit is a relative ranking utility. sigmoid(logit) only adapts the existing
[0,1] tool contract; it is NOT calibrated compatibility probability/confidence.
"""
import hashlib
import json
from pathlib import Path
import torch
from torch import nn

CATEGORIES=['unknown','tops','bottoms','dresses','outerwear','footwear','bags','accessories']
SOURCE_CATEGORY_MAP={'tops':'tops','bottoms':'bottoms','all-body':'dresses','outerwear':'outerwear',
    'shoes':'footwear','bags':'bags','accessories':'accessories','hats':'accessories',
    'jewellery':'accessories','scarves':'accessories','sunglasses':'accessories'}


def category_index(value):
    value=SOURCE_CATEGORY_MAP.get(value,value)
    return CATEGORIES.index(value) if value in CATEGORIES else 0


class TypeAwareRanker(nn.Module):
    def __init__(self, dimension=512, hidden=64, type_dimension=16):
        super().__init__()
        self.dimension,self.hidden,self.type_dimension=dimension,hidden,type_dimension
        self.types=nn.Embedding(len(CATEGORIES),type_dimension)
        self.relation=nn.Sequential(nn.Linear(4*dimension+2*type_dimension,hidden),nn.ReLU(),nn.Linear(hidden,1))

    def forward(self,candidate,context,candidate_type,context_types,mask):
        if candidate.ndim!=2 or context.ndim!=3 or candidate.shape[1]!=self.dimension or context.shape[2]!=self.dimension:
            raise ValueError('Invalid embedding dimensions')
        if candidate.shape[0]!=context.shape[0] or mask.shape!=context.shape[:2] or not bool(mask.any(dim=1).all()):
            raise ValueError('Invalid or empty context mask')
        if candidate_type.shape!=candidate.shape[:1] or context_types.shape!=mask.shape:
            raise ValueError('Invalid garment-type dimensions')
        for values in (candidate,context):
            if not bool(torch.isfinite(values).all()):raise ValueError('Nonfinite features')
        left=candidate[:,None,:].expand_as(context)
        ct=self.types(candidate_type)[:,None,:].expand(-1,context.shape[1],-1)
        rt=self.types(context_types)
        relation=torch.cat([left,context,(left-context).abs(),left*context,ct,rt],dim=-1)
        scores=self.relation(relation).squeeze(-1)
        return (scores*mask).sum(dim=1)/mask.sum(dim=1)


def ranking_metrics(scores,targets,categories=None):
    """Ties use average rank; top-1 ties are incorrect, not answer-position wins."""
    if len(scores)!=len(targets) or not scores:raise ValueError('Missing evaluation rows')
    rows=[]
    for values,target in zip(scores,targets):
        values=torch.as_tensor(values,dtype=torch.float64)
        if values.ndim!=1 or len(values)!=4 or not 0<=target<4 or not bool(torch.isfinite(values).all()):
            raise ValueError('Invalid candidate ranking')
        truth=values[target];above=int((values>truth).sum());ties=int((values==truth).sum())
        rank=1+above+(ties-1)/2
        rows.append({'correct':above==0 and ties==1,'rank':rank,'reciprocal_rank':1/rank,'tied':ties>1})
    def aggregate(indices):
        return {'n':len(indices),'top1_accuracy':sum(rows[i]['correct'] for i in indices)/len(indices),
                'mrr':sum(rows[i]['reciprocal_rank'] for i in indices)/len(indices),
                'ties':sum(rows[i]['tied'] for i in indices)}
    report=aggregate(list(range(len(rows))))
    if categories is not None:
        if len(categories)!=len(rows):raise ValueError('Category count mismatch')
        report['by_category']={category:aggregate([i for i,c in enumerate(categories) if c==category]) for category in sorted(set(categories))}
    return report,rows


def export_ranker(model,destination,metadata):
    """New version directory only, safe tensors; no executable pickle artifacts."""
    from safetensors.torch import save_file
    if metadata.get('protocol') not in ('bo4_polyvore_v1','bo4_polyvore_derived_v2_test_first_pixel_disjoint') or not metadata.get('independent_test_count',0)>0:
        raise ValueError('Independent held-out evaluation required before export')
    metrics=metadata.get('metrics',{})
    if metrics.get('n')!=metadata['independent_test_count'] or any(
        type(metrics.get(name)) not in (float,int) or not 0<=metrics[name]<=1
        for name in ('top1_accuracy','mrr')):
        raise ValueError('Actual metric denominators and bounded values required')
    if not metadata.get('strict_product_disjoint') or not metadata.get('rights_evidence') or not metadata.get('source_revision'):
        raise ValueError('Data/provenance gates not satisfied')
    if not metadata.get('encoder_revision') or not metadata.get('preprocessing_sha256'):
        raise ValueError('Encoder/preprocessing provenance required')
    from ..data.bo4_farah_polyvore_parquet_inspector import _local
    destination=_local(Path(destination))
    if not destination.name.startswith('bo4_farah_') or destination.exists():raise ValueError('New prefixed artifact directory required')
    destination.mkdir(parents=True)
    weights=destination/'bo4_farah_ranker.safetensors'
    save_file({k:v.detach().cpu().contiguous() for k,v in model.state_dict().items()},str(weights))
    record={**metadata,'artifact_schema':'bo4_ranker_v1','model_version':destination.name,
        'architecture':{'dimension':model.dimension,'hidden':model.hidden,'type_dimension':model.type_dimension},
        'category_vocabulary':CATEGORIES,'source_category_map':SOURCE_CATEGORY_MAP,
        'weights_sha256':hashlib.sha256(weights.read_bytes()).hexdigest(),
        'output_semantics':'sigmoid_ranking_logit_not_probability','calibrated':False,'confidence':None,
        'style_occasion_support':False}
    (destination/'bo4_farah_ranker_metadata.json').write_text(json.dumps(record,indent=2),encoding='utf-8')
    return record
