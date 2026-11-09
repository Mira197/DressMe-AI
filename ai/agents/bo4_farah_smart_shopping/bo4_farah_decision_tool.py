"""Existing conservative policy remains authoritative, independently of the LLM."""
import json
import hashlib
from .scoring.bo4_farah_decision_engine import evaluate_preliminary_decision
from .scoring.bo4_farah_redundancy import RedundancyResult


def decision_tool(request, redundancy=None, compatibility=None, wardrobe_proposals=None):
    observation = None
    if redundancy is not None and 'product_id' in redundancy:
        try:
            observation = RedundancyResult.model_validate_json(json.dumps(redundancy))
        except Exception:
            observation = None
    
    exact_match = bool((redundancy or {}).get('exact_image_match_ids'))
    if not exact_match and request.product.image_path and request.wardrobe_items:
        try:
            from .data.bo4_farah_polyvore_parquet_inspector import _local
            cand_p = _local(request.product.image_path)
            if cand_p.is_file():
                cand_hash = hashlib.sha256(cand_p.read_bytes()).hexdigest()
                for item in request.wardrobe_items:
                    if item.image_path:
                        it_p = _local(item.image_path)
                        if it_p.is_file() and hashlib.sha256(it_p.read_bytes()).hexdigest() == cand_hash:
                            exact_match = True
                            break
        except Exception:
            pass

    return evaluate_preliminary_decision(
        request,
        redundancy=observation,
        exact_image_match=exact_match,
        compatibility=compatibility,
        wardrobe_proposals=wardrobe_proposals,
    ).model_dump(mode='json')
