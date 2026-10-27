"""Experimental, offline-only decision variants for BO1 duplicate evaluation."""

from __future__ import annotations

from typing import Literal

from ai.bo1_aya.bo1_aya_tool_contracts import DuplicateCandidate


Strategy = Literal["baseline", "confirmed_category_gate", "structured_evidence", "strict_abstention"]
STRATEGIES: tuple[Strategy, ...] = ("baseline", "confirmed_category_gate", "structured_evidence", "strict_abstention")


def _confirmed_match(candidate: DuplicateCandidate, field: str) -> bool:
    comparison = candidate.compared_attributes.get(field)
    return comparison is not None and comparison.reliable and comparison.matches


def apply_strategy(strategy: Strategy, candidate: DuplicateCandidate) -> str:
    """Return an experimental relation; the active Radar is never changed."""
    relation = candidate.relation
    if strategy == "baseline":
        return relation
    category = candidate.compared_attributes.get("category")
    if strategy == "confirmed_category_gate":
        # Baseline already abstains here; this variant records that equivalence.
        return "uncertain" if category is not None and category.reliable and not category.matches else relation
    if relation != "probable_duplicate":
        return relation
    evidence = sum(_confirmed_match(candidate, field) for field in ("color", "pattern", "sleeve_length", "closure"))
    if strategy == "structured_evidence":
        return relation if _confirmed_match(candidate, "category") and evidence >= 2 else "uncertain"
    if strategy == "strict_abstention":
        return relation if _confirmed_match(candidate, "category") and evidence >= 3 else "uncertain"
    raise ValueError(f"unknown experimental strategy: {strategy}")


def separate_signals(candidate: DuplicateCandidate, *, very_similar_at: float = 0.82) -> dict[str, bool]:
    """Advisory signals: vector-neighbour status and plausible-duplicate status."""
    return {"visual_neighbor": candidate.visual_similarity >= very_similar_at,
            "plausible_duplicate": candidate.relation == "probable_duplicate"}
