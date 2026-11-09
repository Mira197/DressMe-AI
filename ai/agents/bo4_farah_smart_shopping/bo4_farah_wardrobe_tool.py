"""Read-only wardrobe boundary; dataset outfits never represent user possessions."""
import json
from pathlib import Path
from typing import Protocol

from .bo4_farah_schemas import WardrobeItem
from .data.bo4_farah_polyvore_parquet_inspector import _local


class WardrobeProvider(Protocol):
    """Future authorized BO1 public read-only adapter implements this boundary."""
    def read(self, user_id: str) -> list[WardrobeItem] | None: ...


class LocalWardrobeProvider:
    """Explicit BO4 JSON mapping user IDs to arrays; missing user is unknown."""
    def __init__(self, path: Path):
        self.path = _local(path)

    def read(self, user_id: str) -> list[WardrobeItem] | None:
        with self.path.open(encoding='utf-8') as stream:
            raw = json.load(stream)
        if not isinstance(raw, dict):
            raise ValueError('Wardrobe file must map user IDs to item lists')
        rows = raw.get(user_id)
        if rows is None:
            return None
        if not isinstance(rows, list):
            raise ValueError('Wardrobe entries must be lists')
        items = [WardrobeItem.model_validate(row) for row in rows]
        if len({item.product_id for item in items}) != len(items):
            raise ValueError('Duplicate wardrobe product IDs')
        return items


def wardrobe_tool(request, provider: WardrobeProvider | None = None, *, reference_context=None,
                  compatibility_engine=None, occasion_ranker=None):
    items = request.wardrobe_items
    source = 'request'
    if items is None and provider is not None:
        items, source = provider.read(request.user_id), 'authorized_read_only_provider'
    result = {'status': 'unavailable' if items is None else 'available',
            'items': None if items is None else [i.model_dump(mode='json') for i in items],
            'source': source, 'reason': 'wardrobe_unavailable' if items is None else None}
    # Automatic proposals use the whole authorized snapshot, not outfit_context.
    # Missing images never turn into fictional outfit members.
    from types import SimpleNamespace
    import hashlib
    from .data.bo4_farah_polyvore_parquet_inspector import _decode
    from .scoring.bo4_farah_purchase_assessment import (
        propose_outfits, select_diverse_ideas, select_evidence_ideas,
    )
    proposals={'status':'unavailable','ideas':[], 'wardrobe_item_count':len(items or []),
               'scope':'entire_authorized_wardrobe','manual_selection_required':False,
               'compatibility_validated':False}
    if items is not None and request.product.image_path:
        try:
            candidate_path=_local(Path(request.product.image_path))
            def image_hash(path):
                if path.stat().st_size > 32*1024*1024:
                    raise ValueError('Image size limit')
                blob,_,error=_decode(path.read_bytes())
                if error:
                    raise ValueError('Unreadable image')
                return hashlib.sha256(blob).hexdigest()
            hashes={request.product.product_id:image_hash(candidate_path)}
            available=[]
            # Content order is reproducible across uploads with new opaque IDs.
            for item in items:
                if not item.image_path:
                    continue
                try:
                    hashes[item.product_id]=image_hash(_local(Path(item.image_path)))
                except (ValueError,OSError):
                    continue
                available.append(SimpleNamespace(image_id=item.product_id,category=item.category,
                                                 garment_evidence=item.garment_evidence))
            candidate=SimpleNamespace(image_id=request.product.product_id,category=request.product.category)
            profiles={i.product_id:i.garment_evidence for i in items}
            profiles[request.product.product_id]=request.product.garment_evidence
            # Keep inference bounded even with a larger wardrobe. This pool is
            # not an exhaustive enumeration of every possible combination.
            proposals.update(status='available',ideas=propose_outfits(
                             candidate,available,hashes,pool_limit=64,profiles=profiles,
                             intended_occasion=request.intended_occasion),
                             usable_wardrobe_item_count=len(available))
            for idea in proposals['ideas']:
                idea['garment_evidence']=[None if profiles[i] is None else profiles[i].model_dump() for i in idea['image_ids']]
                idea['style_evaluation_status']='not_validated'
                idea['occasion_evidence']=None
            proposals['profiled_item_count']=sum(p is not None and p.garment_type is not None for p in profiles.values())
        except (ValueError,OSError):
            proposals['reason']='candidate_image_unavailable'
    proposals['candidate_pool_count']=len(proposals['ideas'])
    proposals['intended_occasion']=request.intended_occasion
    proposals['ranking_status']='not_evaluated'
    proposals['selection_method']='category_coverage_diversity_v1'
    proposals['occasion_status']='not_requested' if not request.intended_occasion else 'unavailable'
    if request.intended_occasion and proposals['ideas'] and occasion_ranker is None:
        proposals['occasion_status']='constraint_filter_only'
    # Unusual requests do not inherit unrelated dress-code exclusions. Known
    # evidence-backed blocking constraints were already applied by the generator.
    if request.intended_occasion in ('experimental_streetwear','other'):
        proposals['occasion_status']='unrestricted_diversity'
    elif request.intended_occasion and occasion_ranker is not None and proposals['ideas']:
        import math
        paths={i.product_id:i.image_path for i in items}
        paths[request.product.product_id]=request.product.image_path
        try:
            evaluated=[]
            for idea in proposals['ideas']:
                evidence=occasion_ranker(request.intended_occasion,[paths[i] for i in idea['image_ids']])
                score=evidence['score']
                if isinstance(score,bool) or not isinstance(score,(int,float)) or not math.isfinite(score) or not -1<=score<=1:
                    raise ValueError('Invalid occasion relevance')
                weakest=evidence.get('weakest_item_score',score)
                if isinstance(weakest,bool) or not isinstance(weakest,(int,float)) or not math.isfinite(weakest) or not -1<=weakest<=1:
                    raise ValueError('Invalid weakest constituent relevance')
                evaluated.append({**idea,'occasion_evidence':evidence})
            proposals['ideas']=sorted(evaluated,key=lambda i:-i['occasion_evidence']['score'])
            proposals['occasion_status']='exploratory_relevance'
            proposals['selection_method']='occasion_relevance_v1'
        except (OSError,TypeError,ValueError):
            proposals['occasion_reason']='occasion_model_unavailable_or_invalid'
            proposals['occasion_status']='constraint_filter_only'
    if request.intended_occasion and items is not None and not proposals['ideas']:
        proposals['occasion_status']='no_admissible_or_complete_outfit'
    if compatibility_engine is not None and proposals['ideas']:
        from .bo4_farah_schemas import ShoppingProduct
        from .scoring.bo4_farah_compatibility import CompatibilityInput, CompatibilityResult
        by_id={i.product_id:i for i in items}
        ranking_cache={}
        ranked=[]
        rank_candidates=[request.product]+[
            ShoppingProduct(product_id=i.product_id,image_path=i.image_path,
                            image_reference=i.image_reference,category=i.category,
                            garment_evidence=i.garment_evidence)
            for i in items if i.category==request.product.category and i.image_path
        ]
        # Type-Aware is used only for substitutions sharing one exact context.
        # Its utilities are not a leaderboard across different full outfits.
        if request.product.category and len(rank_candidates)>1:
            for idea in select_diverse_ideas(proposals['ideas'], limit=24):
                context_items=[by_id[i] for i in idea['image_ids'][1:]
                               if i in by_id and by_id[i].category!=request.product.category]
                if not context_items or len(context_items)>12:
                    continue
                context_key=tuple(sorted(i.product_id for i in context_items))
                results=[]
                try:
                    if callable(getattr(compatibility_engine,'rank_items',None)):
                        raw=compatibility_engine.rank_items(rank_candidates,context_items)
                        candidate_result=next(row for row in raw['ranking'] if row['product_id']==request.product.product_id)
                        ranked.append({**idea,'score':candidate_result['score'],
                            'candidate_rank':candidate_result['rank'],'candidate_count':len(rank_candidates),
                            'method_reference':raw['method_reference'],'ranking_evaluated':True,
                            'compatibility_validated':False,'evaluation_scope':'held_out_polyvore_fitb',
                            'output_semantics':'raw_ranking_logit_not_probability',
                            'ranking_comparison':'same_context_candidates'})
                        continue
                    for candidate_option in rank_candidates:
                        cache_key=(candidate_option.product_id,context_key,
                                   getattr(compatibility_engine,'evaluation_scope','unknown'),
                                   getattr(compatibility_engine,'output_semantics','unknown'))
                        if cache_key not in ranking_cache:
                            context=CompatibilityInput(
                                candidate=candidate_option, wardrobe_items=context_items,
                                metadata={'context_role':'automatic_substitution_ranking',
                                          'intended_occasion':request.intended_occasion})
                            measured=CompatibilityResult.model_validate(
                                compatibility_engine.evaluate(context).model_dump())
                            if measured.status!='evaluated' or measured.score is None:
                                raise ValueError('No evaluated substitution result')
                            ranking_cache[cache_key]=measured
                        results.append(ranking_cache[cache_key])
                    results.sort(key=lambda result:(-result.score,result.product_id))
                    candidate_result=next(result for result in results
                                          if result.product_id==request.product.product_id)
                    candidate_rank=1+next(n for n,result in enumerate(results)
                                          if result.product_id==request.product.product_id)
                    ranked.append({**idea,'score':candidate_result.score,
                                   'candidate_rank':candidate_rank,
                                   'candidate_count':len(results),
                                   'method_reference':candidate_result.method_reference,
                                   'ranking_evaluated':True,
                                   'compatibility_validated':False,
                                   'evaluation_scope':getattr(compatibility_engine,'evaluation_scope','injected_ranker'),
                                   'output_semantics':'ranking_utility_not_probability',
                                   'ranking_comparison':'same_context_candidates'})
                except (OSError,RuntimeError):
                    proposals['ranking_status']='unavailable'
                    proposals['ranking_reason']='trained_ranker_unavailable'
                    break
                except (StopIteration,TypeError,ValueError):
                    continue
            if ranked:
                proposals['ideas']=ranked
                proposals.update(ranking_status='evaluated',
                                 ranking_comparison='same_context_candidates',
                                 selection_method='same_context_type_aware_plus_diversity',
                                 compatibility_validated=False,ranking_evaluated=True)
            elif proposals['ranking_status']!='unavailable':
                proposals['ranking_status']='not_applicable'
                proposals['ranking_reason']='no_valid_substitution_context'
        else:
            proposals['ranking_status']='not_applicable'
            proposals['ranking_reason']='no_substitutable_candidates'
    if callable(getattr(compatibility_engine,'rank_items',None)) and proposals['ranking_status']=='evaluated':
        # Raw utilities from different contexts are not comparable. Occasion
        # ordering stays separate; select diversity without mixing those logits.
        proposals['ideas']=select_diverse_ideas(proposals['ideas'],limit=3)
        proposals['ranking_comparison']='per_context_only'
        proposals['selection_method']='separate_occasion_and_diversity_with_relative_context_ranks'
    elif proposals['occasion_status']=='exploratory_relevance':
        proposals['ideas']=select_evidence_ideas(proposals['ideas'])
        proposals['selection_method']='pareto_context_compatibility_diversity_v1'
    elif proposals['ranking_status'] in ('evaluated','evaluated_per_context'):
        proposals['ideas']=select_diverse_ideas(proposals['ideas'], limit=3)
    else:
        # Prefer different constituent garments, never a fake compatibility score.
        proposals['ideas']=select_diverse_ideas(proposals['ideas'])
    result['outfit_proposals']=proposals
    if reference_context is not None:
        result['reference_outfit'] = {'role': reference_context.role,
                                      'visible_items': [m.item.model_dump(mode='json') for m in reference_context.visible_items]}
        result['reference_outfit_available'] = True
    return result
