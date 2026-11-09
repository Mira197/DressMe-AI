"""Reuse raw cosine ranking; inject shared CLIP or an exported Colab encoder."""
from collections.abc import Callable, Sequence
import os

from .data.bo4_farah_polyvore_parquet_inspector import _local
from .scoring.bo4_farah_redundancy import EmbeddedWardrobeItem, rank_visual_redundancy, comparable_garments


def shared_clip_encoder(image_path: str) -> list[float]:
    """Opt-in unchanged shared encoder. Caller must configure its local offline cache.

    Current Transformers API incompatibility may raise; agent records unavailable,
    never substitutes an embedding. No download or model import at module import.
    """
    if os.environ.get('HF_HUB_OFFLINE') != '1' or os.environ.get('TRANSFORMERS_OFFLINE') != '1':
        raise RuntimeError('Shared CLIP requires explicit offline environment')
    from ai.vision.image_encoder import encode_image
    return encode_image(str(_local(image_path)))


def redundancy_tool(request, encoder: Callable[[str], Sequence[float]] | None = None, *, reference_context=None,
                    visual_index=None, authenticated_owner_id=None):
    if reference_context is not None:
        # Explicit comparison scope; never forwarded as personal-wardrobe evidence.
        reference_request = request.model_copy(deep=True)
        reference_request.wardrobe_items = [m.item for m in reference_context.visible_items]
        measured = redundancy_tool(reference_request, encoder)
        return {'status': measured['status'], 'comparison_scope': reference_context.role,
                'measurement': measured, 'score': None,
                'reason': measured.get('reason')}
    if visual_index is not None:
        return _indexed_resemblance(request, visual_index, encoder, authenticated_owner_id)
    if encoder is None:
        return {'status': 'unavailable', 'reason': 'no_compatible_local_encoder', 'score': None}
    items = request.wardrobe_items
    if items is None or not items:
        return {'status': 'wardrobe_unavailable' if items is None else 'empty_wardrobe', 'matches': []}
    comparable = [i for i in items if comparable_garments(request.product, i)]
    if not comparable:
        return {'status': 'no_comparable_items', 'matches': []}
    if request.product.image_path is None or any(i.image_path is None for i in comparable):
        return {'status': 'unavailable', 'reason': 'missing_local_images', 'score': None}
    try:
        candidate = encoder(str(_local(request.product.image_path)))
        wardrobe = [EmbeddedWardrobeItem(item=i, embedding=tuple(encoder(str(_local(i.image_path))))) for i in comparable]
    except RuntimeError as error:
        from .vision.bo4_farah_clip_adapter import ClipUnavailableError
        if not isinstance(error, ClipUnavailableError):
            raise
        return {'status': 'unavailable', 'reason': str(error), 'score': None}
    return rank_visual_redundancy(request.product, candidate, wardrobe).model_dump(mode='json')


def _indexed_resemblance(request, index, encoder, owner):
    """Join search hits to the authoritative snapshot, not Qdrant image paths."""
    import hashlib
    if not owner or request.user_id!=owner:raise PermissionError('Visual owner mismatch')
    base={'source':'bo4_owner_scoped_visual_index','score':None,'matches':[],
          'catalog_identity_status':'not_established','redundancy_status':'not_established',
          'exact_image_match_ids':[]}
    if request.wardrobe_items is None:return {**base,'status':'wardrobe_unavailable'}
    if not request.wardrobe_items:return {**base,'status':'empty_wardrobe'}
    if not request.product.category:return {**base,'status':'not_evaluated','reason':'candidate_category_missing'}
    allowed={i.product_id:i for i in request.wardrobe_items if comparable_garments(request.product,i)}
    if not allowed:return {**base,'status':'no_comparable_items'}
    if not request.product.image_path:return {**base,'status':'unavailable','reason':'missing_local_images'}
    try:
        path=str(_local(request.product.image_path))
        if encoder is None:
            hits=index.search_image(owner_id=owner,image_path=path,category=request.product.category,top_k=50,item_ids=list(allowed))
        else:
            hits=index.search_embedding(owner_id=owner,embedding=encoder(path),category=request.product.category,top_k=50,item_ids=list(allowed))
        digest=hashlib.sha256(_local(path).read_bytes()).hexdigest()
        matches=[];exact=[]
        for hit in hits:
            item=allowed.get(hit['item_id'])
            if item is None or hit['category']!=item.category:continue
            matches.append({'product_id':item.product_id,'rank':len(matches)+1,
                            'cosine_similarity':hit['cosine_similarity'],'image_reference':item.image_reference})
            if item.image_path:
                try:
                    if hashlib.sha256(_local(item.image_path).read_bytes()).hexdigest()==digest:exact.append(item.product_id)
                except (OSError,ValueError):pass
        return {**base,'status':'ranked','matches':matches,'exact_image_match_ids':exact,
                'reason':None if matches else 'no_index_results_in_authorized_snapshot'}
    except Exception:
        return {**base,'status':'unavailable','reason':'visual_index_or_encoder_unavailable'}
