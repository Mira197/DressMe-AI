"""Interchangeable future evaluated Colab engine; no default ML prediction."""
from typing import Literal, Protocol
from .scoring.bo4_farah_compatibility import (
    CompatibilityEngine, CompatibilityInput, CompatibilityResult, evaluate_compatibility,
)


class ReferenceAwareCompatibilityEngine(CompatibilityEngine, Protocol):
    """Explicit future opt-in: reference items are in metadata, never wardrobe_items."""
    supports_reference_outfit: Literal[True]


def compatibility_tool(request, engine: CompatibilityEngine | None = None, *,
                       reference_context=None, exploratory_encoder=None):
    metadata = {} if reference_context is None else {
        'context_role': reference_context.role, 'split': reference_context.split,
        'reference_items': [m.item.model_dump(mode='json') for m in reference_context.visible_items]}
    if engine is not None and reference_context is None and not request.outfit_context:
        # A wardrobe is a pool of possibilities, never one implicit outfit.
        # Automatic proposals are evaluated individually by the wardrobe tool.
        return CompatibilityResult(product_id=request.product.product_id,status='not_evaluated',
                                   reasons=('explicit_outfit_context_required',)).model_dump(mode='json')
    if engine is None and (exploratory_encoder is not None or request.outfit_context is not None):
        from .scoring.bo4_farah_clip_context_baseline import explore_context_similarity
        return explore_context_similarity(request.product, request.outfit_context, exploratory_encoder)
    if request.outfit_context is not None:
        metadata={**metadata,'context_role':'manual_outfit','intended_occasion':request.intended_occasion}
    if reference_context is None and engine is not None and callable(getattr(engine,'rank_items',None)):
        context_items=request.outfit_context or []
        context_ids={i.product_id for i in context_items}
        options=[request.product]+[i for i in request.wardrobe_items or []
            if i.category==request.product.category and i.product_id not in context_ids
            and i.product_id!=request.product.product_id]
        if not request.product.category or not context_items or any(not i.category for i in context_items):
            return {'status':'not_evaluated','score':None,'reason':'known_categories_and_outfit_context_required'}
        if len(options)<2:
            return {'status':'not_evaluated','score':None,'reason':'no_substitutable_candidates'}
        try:
            ranked=engine.rank_items(options,context_items)
            return {'status':'ranked','score':None,'relative_ranking':ranked,
                    'evaluation_scope':'held_out_polyvore_fitb','output_semantics':'raw_ranking_logit_not_probability',
                    'calibrated':False,'style_occasion_validated':False,
                    'context_items':[{'product_id':i.product_id,'category':i.category} for i in context_items]}
        except Exception:
            return {'status':'unavailable','score':None,'reason':'trained_ranker_or_input_unavailable'}
    context = CompatibilityInput(candidate=request.product,
        wardrobe_items=request.outfit_context,
        metadata=metadata)
    if reference_context is not None and engine is not None and getattr(engine, 'supports_reference_outfit', False) is not True:
        return CompatibilityResult(product_id=request.product.product_id, status='not_evaluated',
                                   reasons=('engine_not_configured_for_reference_outfit',)).model_dump(mode='json')
    result = evaluate_compatibility(context) if engine is None else engine.evaluate(context)
    result = CompatibilityResult.model_validate(result.model_dump())
    if result.product_id != request.product.product_id:
        raise ValueError('Compatibility observation belongs to another product')
    value = result.model_dump(mode='json')
    if engine is not None and getattr(engine,'evaluation_scope',None)=='held_out_polyvore_fitb':
        value.update(evaluation_scope='held_out_polyvore_fitb',output_semantics='ranking_utility_not_probability',
                     calibrated=False,style_occasion_validated=False)
    if reference_context is not None:
        value['context_role'] = reference_context.role
    return value
