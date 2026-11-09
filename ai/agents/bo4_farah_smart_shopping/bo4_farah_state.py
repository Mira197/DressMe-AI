"""Typed state for future LangGraph nodes; no graph or inference is executed."""

from typing import TypedDict

from pydantic import JsonValue

from .bo4_farah_schemas import Score, ShoppingDecision, ShoppingRequest, WardrobeItem


class BO4ToolResult(TypedDict):
    call_id: str
    tool_name: str
    arguments: dict[str, JsonValue]
    status: str
    result: JsonValue
    error: str | None


class BO4RetrievedKnowledge(TypedDict):
    document_id: str
    content: str
    source: str | None
    # Retrieval similarity is not automatically a normalized decision score.
    retrieval_score: float | None


class BO4ComputedScores(TypedDict):
    compatibility_score: Score | None
    redundancy_score: Score | None
    budget_score: Score | None


class BO4ExecutionStep(TypedDict):
    step_name: str
    status: str
    tool_call_id: str | None
    details: str | None


class BO4FarahState(TypedDict):
    request: ShoppingRequest
    product_features: dict[str, JsonValue] | None
    wardrobe_context: list[WardrobeItem] | None
    retrieved_knowledge: list[BO4RetrievedKnowledge]
    tool_results: list[BO4ToolResult]
    computed_scores: BO4ComputedScores
    decision: ShoppingDecision | None
    errors: list[str]
    execution_steps: list[BO4ExecutionStep]


def create_bo4_farah_state(request: ShoppingRequest) -> BO4FarahState:
    """Allocate independent containers per execution without infrastructure access."""
    return BO4FarahState(
        request=request.model_copy(deep=True),
        product_features=None,
        wardrobe_context=(
            None if request.wardrobe_items is None
            else [item.model_copy(deep=True) for item in request.wardrobe_items]
        ),
        retrieved_knowledge=[],
        tool_results=[],
        computed_scores=BO4ComputedScores(
            compatibility_score=None, redundancy_score=None, budget_score=None
        ),
        decision=None,
        errors=[],
        execution_steps=[],
    )
