"""BO4-only integration boundary for visual retrieval, outfit compatibility and budget.

No model weights are bundled or downloaded. The caller injects trusted, loaded
model adapters; missing evidence yields an explicit REVIEW verdict, never a fake score.
"""
from dataclasses import dataclass, asdict
from typing import Callable, Optional, Sequence
import math

@dataclass(frozen=True)
class WardrobeHit:
    item_id: str
    cosine_similarity: float
    same_catalog_item: Optional[bool] = None

@dataclass(frozen=True)
class ShoppingRequest:
    candidate_id: str
    price: float
    available_budget: Optional[float]
    outfit_context_ids: tuple[str, ...] = ()

@dataclass(frozen=True)
class ShoppingEvidence:
    candidate_id: str
    price: float
    budget_sufficient: Optional[bool]
    nearest_wardrobe_items: tuple[WardrobeHit, ...]
    compatibility_score: Optional[float]
    decision: str
    reasons: tuple[str, ...]

# Integration contracts. Provide real, project-approved model implementations at runtime.
VisualRetriever = Callable[[str], Sequence[WardrobeHit]]
CompatibilityScorer = Callable[[str, Sequence[str]], float]


def evaluate_purchase(
    request: ShoppingRequest,
    *,
    visual_retriever: VisualRetriever,
    compatibility_scorer: Optional[CompatibilityScorer] = None,
    max_hits: int = 5,
) -> ShoppingEvidence:
    """Return evidence-based triage; no arbitrary similarity threshold as identity."""
    if not request.candidate_id or not request.candidate_id.strip():
        raise ValueError('candidate_id is required')
    if not math.isfinite(request.price) or request.price < 0:
        raise ValueError('price must be a finite nonnegative number')
    if request.available_budget is not None and (
        not math.isfinite(request.available_budget) or request.available_budget < 0
    ):
        raise ValueError('available_budget must be nonnegative or None')
    if max_hits < 1:
        raise ValueError('max_hits must be positive')

    raw_hits = list(visual_retriever(request.candidate_id))
    if any(not isinstance(hit, WardrobeHit) for hit in raw_hits):
        raise TypeError('visual_retriever must return WardrobeHit values')
    if any(not math.isfinite(h.cosine_similarity) or not -1 <= h.cosine_similarity <= 1 for h in raw_hits):
        raise ValueError('Invalid cosine similarity from visual retriever')
    hits = tuple(sorted(raw_hits, key=lambda x: -x.cosine_similarity)[:max_hits])

    compatibility = None
    if compatibility_scorer is not None and request.outfit_context_ids:
        compatibility = float(compatibility_scorer(request.candidate_id, request.outfit_context_ids))
        if not math.isfinite(compatibility):
            raise ValueError('Invalid compatibility score')

    budget_ok = None if request.available_budget is None else request.price <= request.available_budget
    reasons = []
    if budget_ok is False:
        reasons.append('Price exceeds the provided budget.')
    elif budget_ok is None:
        reasons.append('Budget not supplied.')
    else:
        reasons.append('Price is within the provided budget.')

    exact_catalog_hits = [h for h in hits if h.same_catalog_item is True]
    if exact_catalog_hits:
        reasons.append('Catalog-level evidence indicates an already-owned reference.')
    elif hits:
        reasons.append('Visual neighbors found; cosine similarity alone does not prove redundancy.')
    else:
        reasons.append('No visual neighbors supplied by the retrieval adapter.')
    if compatibility is None:
        reasons.append('No validated outfit compatibility score available for this context.')
    else:
        reasons.append('Compatibility ranking score available; interpretation depends on candidate set and model.')

    # Only unequivocal grounds trigger an advisory action; no fictitious thresholds.
    if budget_ok is False:
        decision = 'OVER_BUDGET'
    elif exact_catalog_hits:
        decision = 'ALREADY_OWNED_REVIEW'
    else:
        decision = 'REVIEW'
    return ShoppingEvidence(request.candidate_id, request.price, budget_ok,
                            hits, compatibility, decision, tuple(reasons))


def evidence_to_dict(evidence: ShoppingEvidence) -> dict:
    return asdict(evidence)
