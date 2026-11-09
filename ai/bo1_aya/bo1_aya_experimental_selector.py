"""Offline evidence selector. No model, API, wardrobe write or default replacement.

Strict Pareto comparisons, no calibrated quality cutoffs or weighted score.
Roughness/topology counts are descriptors, never synonymous with accuracy.
"""
from dataclasses import dataclass,field,asdict
from typing import Mapping
import math

GEOMETRY_DIRECTIONS={'silhouette_iou':1,'top_iou':1,'upper_mid_iou':1,
                     'lower_mid_iou':1,'bottom_iou':1,'aspect_error':-1}
APPEARANCE_DIRECTIONS={'photo_mae':-1,'detail_correlation':1}
FAMILIES={
 'clothing':('dress','shirt','jacket','jeans','textile'),
 'bags':('bag',), 'footwear':('shoe','shoes'), 'fragrance':('perfume',),
 'cosmetics':('lipstick','cosmetic','makeup'), 'eyewear':('glasses','eyewear'),
 'jewelry':('jewelry','earrings','bracelet','necklace'),
}


@dataclass(frozen=True)
class CandidateEvidence:
    candidate_id:str
    source_sha256:str
    geometry:Mapping[str,float|None]
    appearance:Mapping[str,float|None]
    technically_valid:bool=True
    appearance_scope:str='raw_prediction_only'
    uv_degenerate_faces:int|None=None
    constructed_repetition:bool|None=None
    multi_view_quality_reviewed:bool|None=None
    descriptors:Mapping=field(default_factory=dict)


def family_for(category):
    return next((name for name,aliases in FAMILIES.items() if category in aliases),'unclassified')


def stage(candidates,attribute,directions):
    if not candidates:
        return {'status':'abstain','candidate_id':None,'reason':'no_technically_valid_candidate','pareto_front':[]}
    missing={c.candidate_id:[k for k in directions if getattr(c,attribute).get(k) is None or
             not math.isfinite(getattr(c,attribute).get(k))] for c in candidates}
    if any(missing.values()):
        return {'status':'abstain','candidate_id':None,'reason':'incomplete_or_nonfinite_evidence',
                'missing':{k:v for k,v in missing.items() if v},'pareto_front':[]}
    def dominates(a,b):
        delta=[(getattr(a,attribute)[key]-getattr(b,attribute)[key])*direction
               for key,direction in directions.items()]
        # Only floating-point tolerance, NOT a validated perceptual improvement margin.
        return all(d>=-1e-12 for d in delta) and any(d>1e-12 for d in delta)
    dominated={c.candidate_id:[o.candidate_id for o in candidates if o is not c and dominates(o,c)]
               for c in candidates}
    front=[name for name,others in dominated.items() if not others]
    unique=front[0] if len(front)==1 else None
    return {'status':'recommend_for_review' if unique else 'abstain','candidate_id':unique,
            'reason':'unique_pareto_candidate' if unique else 'tradeoffs_or_equal_candidates',
            'pareto_front':front,'dominated_by':dominated,'directions':directions,
            'limitations':'Strict numeric dominance is not proof of visible or 3D improvement.'}


def select(candidates,category,geometry_scenarios=None):
    ids=[c.candidate_id for c in candidates]
    if len(set(ids))!=len(ids):raise ValueError('Duplicate candidate ID')
    if len({c.source_sha256 for c in candidates})>1:raise ValueError('Candidates use different photographs')
    valid=[c for c in candidates if c.technically_valid]
    geometry=stage(valid,'geometry',GEOMETRY_DIRECTIONS)
    sensitivity=[]
    for name,scenario in (geometry_scenarios or {}).items():
        if {c.candidate_id for c in scenario}!=set(ids):raise ValueError('Scenario candidates differ')
        if any(c.source_sha256!=candidates[0].source_sha256 for c in scenario):raise ValueError('Scenario source differs')
        result=stage([c for c in scenario if c.technically_valid],'geometry',GEOMETRY_DIRECTIONS)
        sensitivity.append({'scenario':name,'status':result['status'],'candidate_id':result['candidate_id']})
    if geometry['candidate_id'] and any(s['candidate_id']!=geometry['candidate_id'] for s in sensitivity):
        geometry={**geometry,'status':'abstain','candidate_id':None,'reason':'measurement_sensitivity_disagreement'}
    appearance=stage(valid,'appearance',APPEARANCE_DIRECTIONS)
    reasons=[]
    if not geometry['candidate_id']:reasons.append('no_clear_geometry_recommendation')
    if not appearance['candidate_id']:reasons.append('no_clear_appearance_recommendation')
    if geometry['candidate_id']!=appearance['candidate_id']:reasons.append('geometry_appearance_disagree')
    if any(c.appearance_scope!='composed_uv_evaluated' for c in valid):reasons.append('final_composed_appearance_not_evaluated_for_all')
    if any(c.uv_degenerate_faces is None or c.constructed_repetition is None for c in valid):reasons.append('uv_or_repetition_evidence_missing')
    if any(c.multi_view_quality_reviewed is not True for c in valid):reasons.append('multi_view_quality_not_certified')
    winner=next((c for c in valid if c.candidate_id==geometry['candidate_id']),None)
    if winner and (winner.uv_degenerate_faces or winner.constructed_repetition):reasons.append('selected_composition_has_uv_or_constructed_repeat_issue')
    return {'prototype':'BO1 geometry/appearance Pareto evidence selector',
        'category':category,'family':family_for(category),'geometry':geometry,
        'geometry_sensitivity':sensitivity,'appearance':appearance,
        'final':{'status':'abstain' if reasons else 'recommend_for_review',
                 'candidate_id':None if reasons else geometry['candidate_id'],'reasons':reasons,
                 'production_write_allowed':False,'human_review_required':True},
        'technical_exclusions':[c.candidate_id for c in candidates if not c.technically_valid],
        'evidence':[asdict(c) for c in candidates]}
