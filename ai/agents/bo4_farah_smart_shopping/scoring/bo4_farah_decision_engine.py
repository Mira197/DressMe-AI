"""Conservative business rules, separate from observations and future learned policy."""

from typing import Literal

from pydantic import ConfigDict

from ..bo4_farah_schemas import BO4Contract, NonEmptyText, ShoppingDecision, ShoppingRequest
from .bo4_farah_budget import BudgetEvaluation, evaluate_budget
from .bo4_farah_compatibility import (
    CompatibilityInput, CompatibilityResult, evaluate_compatibility,
)
from .bo4_farah_redundancy import RedundancyResult


class PreliminaryDecisionReport(BO4Contract):
    model_config = ConfigDict(strict=True, extra="forbid", frozen=True)

    measured_budget: BudgetEvaluation
    measured_redundancy: RedundancyResult | None
    measured_compatibility: CompatibilityResult
    applied_rules: tuple[Literal[
        "budget_overrun_veto",
        "abstain_without_evaluated_compatibility",
        "confirmed_overlap_veto",
        "confirmed_purchase_criteria",
        "evidence_supported_purchase",
    ], ...]
    policy_version: str = 'bo4_purchase_v2'
    criteria: dict = {}
    interpretations: tuple[NonEmptyText, ...]
    decision: ShoppingDecision


def evaluate_preliminary_decision(
    request: ShoppingRequest,
    *,
    redundancy: RedundancyResult | None = None,
    exact_image_match: bool = False,
    compatibility: CompatibilityResult | dict | None = None,
    wardrobe_proposals: dict | None = None,
) -> PreliminaryDecisionReport:
    """Conservative, explainable business rules using budget, redundancy, compatibility and wardrobe coverage.

    Recompute budget from request. Optional user purchase_assessment is honored if present,
    while generated combinations and uncalibrated ranks are retained as observations,
    not promoted to verified purchase suitability. The LLM evaluates them separately.
    """
    request = ShoppingRequest.model_validate(request.model_dump())
    if redundancy is not None and redundancy.product_id != request.product.product_id:
        raise ValueError("Redundancy result belongs to a different candidate")
    budget = evaluate_budget(request.product, request.budget)

    if isinstance(compatibility, CompatibilityResult):
        measured_comp = compatibility
    elif isinstance(compatibility, dict) and compatibility.get("status") in ("evaluated", "not_evaluated", "unavailable", "ranked"):
        try:
            measured_comp = CompatibilityResult(
                product_id=request.product.product_id,
                status=compatibility["status"],
                score=compatibility.get("score"),
                method_reference=compatibility.get("method_reference") or compatibility.get("evaluation_scope"),
                reasons=tuple(compatibility.get("reasons", ())) or ("compatibility_observed",),
            )
        except Exception:
            measured_comp = evaluate_compatibility(CompatibilityInput(
                candidate=request.product, wardrobe_items=request.wardrobe_items,
            ))
    else:
        measured_comp = evaluate_compatibility(CompatibilityInput(
            candidate=request.product, wardrobe_items=request.wardrobe_items,
        ))

    assessment = request.purchase_assessment
    wardrobe_available = request.wardrobe_items is not None
    wardrobe_count = len(request.wardrobe_items or [])
    outfit_context_available = bool(request.outfit_context)
    
    outfit_ideas = (wardrobe_proposals or {}).get("ideas", [])
    has_valid_outfits = len(outfit_ideas) > 0

    comp_dict = compatibility if isinstance(compatibility, dict) else (compatibility.model_dump() if compatibility else {})
    polyvore_ranked = (
        comp_dict.get("status") in ("ranked", "evaluated")
        or (wardrobe_proposals or {}).get("ranking_evaluated") is True
        or any(idea.get("ranking_evaluated") for idea in outfit_ideas)
    )

    best_cosine = None
    matches = (redundancy.matches if redundancy else ()) or ()
    if matches:
        best_cosine = max(m.cosine_similarity for m in matches)
    
    criteria = {
        'budget_affordable': budget.status == 'affordable',
        'wardrobe_available': wardrobe_available,
        'wardrobe_item_count': wardrobe_count,
        'outfit_proposals_count': len(outfit_ideas),
        'outfit_context_available': outfit_context_available,
        'has_valid_outfits': has_valid_outfits,
        'outfit_compositions_generated': has_valid_outfits,
        'style_compatibility_validated': False,
        'polyvore_ranked': polyvore_ranked,
        'best_visual_cosine': best_cosine,
        'evidence_source': None if assessment is None else assessment.source,
        'added_value_reason': None if assessment is None else assessment.added_value_reason,
        'outfit_acceptable': None if assessment is None else assessment.outfit_acceptable,
        'concerning_overlap': None if assessment is None else assessment.concerning_overlap,
        'overlap_reason': None if assessment is None else assessment.overlap_reason,
        'exact_image_requires_review': exact_image_match,
        'ml_scores_used_as_purchase_thresholds': False,
    }

    # RULE 1: Budget overrun veto (SKIP)
    if budget.status == "exceeded":
        recommendation = "skip"
        rules = ("budget_overrun_veto",)
        interpretations = ("The purchase violates the stated available budget.",)
        explanation = budget.explanation + " Compatibility remains unevaluated."

    # RULE 3: User confirmed redundant overlap veto (SKIP)
    elif assessment and assessment.concerning_overlap is True and assessment.overlap_reason and request.wardrobe_items:
        recommendation = "skip"
        rules = ("confirmed_overlap_veto",)
        interpretations = ("Concerning wardrobe overlap explicitly confirmed by the user, not inferred from cosine.",)
        explanation = "Achat deconseille : recouvrement inutile confirme par vous. " + assessment.overlap_reason

    # RULE 4: User-confirmed criteria (BUY)
    elif (budget.status == 'affordable' and request.wardrobe_items is not None and request.outfit_context
          and assessment and assessment.added_value_reason and assessment.outfit_acceptable is True
          and assessment.concerning_overlap is False and not exact_image_match):
        recommendation = "buy"
        rules = ("confirmed_purchase_criteria",)
        interpretations = ("Affordable budget and explicit user confirmation of value, outfit suitability and absence of concerning overlap.",)
        explanation = "Achat conseille selon votre evaluation explicite et le budget calcule. " + assessment.added_value_reason

    # Generated category combinations and relative FITB rankings remain measured
    # observations. Neither constitutes validated purchase suitability. The old
    # structural-only BUY branch incorrectly called them verified compatibility.
    else:
        recommendation = "insufficient_information"
        rules = ("abstain_without_evaluated_compatibility",)
        interpretations = ("Final purchase relevance cannot be established without evaluated compatibility.",)
        explanation = budget.explanation + " No evaluated compatibility method is available."

    decision = ShoppingDecision(
        user_id=request.user_id,
        product_id=request.product.product_id,
        recommendation=recommendation,
        explanation=explanation,
        compatibility_score=None,
        redundancy_score=None,
        budget_score=None,
        confidence=None,
    )
    return PreliminaryDecisionReport(
        measured_budget=budget,
        measured_redundancy=redundancy,
        measured_compatibility=measured_comp,
        applied_rules=rules,
        interpretations=interpretations,
        decision=decision,
        criteria=criteria,
    )
