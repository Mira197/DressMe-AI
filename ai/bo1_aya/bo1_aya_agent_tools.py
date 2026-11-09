"""LangChain adapters around the existing BO1 tools and Fashion consultation."""

from __future__ import annotations

from collections.abc import Callable
from typing import Any

from pydantic import BaseModel, ValidationError

from ai.bo1_aya.bo1_aya_tool_contracts import (
    AddGarmentInput, AnalyzeGarmentInput, CheckDuplicatesInput, ClassifyFashionCornerInput, FindSimilarInput,
    GetWardrobeInsightsInput, ListWardrobeInput, RequestConfirmationInput, RequestFashionConfirmationInput, SearchWardrobeInput, ToolError,
    ToolResult, ToolStatus, UpdateGarmentInput,
)
from ai.bo1_aya.bo1_aya_tools import BO1Tools


TOOL_SPECS: tuple[tuple[str, type[BaseModel], str], ...] = (
    ("request_fashion_confirmation", RequestFashionConfirmationInput, "Request human review of a prior Fashion analysis for an existing owned active article. The server verifies its image, runs existing Duplicate Radar and interrupts for a dedicated structured decision. Cannot approve, create an article, change its category or write Qdrant. Never use request_confirmation (deletion) to confirm a corner."),
    ("classify_fashion_corner", ClassifyFashionCornerInput, "Read-only Fashion Universe Top-2 classification of an authorized opaque image_ref. Returns an analysis_id accepted by check_duplicates. Proposals are not approved: taxonomy membership remains unverified even for a large margin. Ask for human verification; this phase cannot file or save a corner. Never use corner names as garment categories."),
    ("analyze_garment", AnalyzeGarmentInput, "Analyze a trusted staged garment image reference with CLIP; returns an analysis_id."),
    ("add_garment", AddGarmentInput, "Add a garment from an existing analysis_id; category is only predicted, not confirmed."),
    ("list_wardrobe", ListWardrobeInput, "Read this authenticated user's active SQLite wardrobe with bounded pagination and optional exact category, color, and season filters. A named season also includes all_seasons garments. Use filters for exact attribute matches; search_wardrobe is semantic CLIP retrieval, not exact attribute filtering."),
    ("get_wardrobe_insights", GetWardrobeInsightsInput, "Read this authenticated user's exact active SQLite wardrobe composition and X-Ray metadata-quality statistics. Optional season is spring, summer, autumn, or winter; all_seasons garments count as compatible. Returns structured distributions, counts, denominators, nullable completeness rates, predicted attributes to review, and SQLite indexing states. Read-only; no Qdrant duplicate scan."),
    ("search_wardrobe", SearchWardrobeInput, "Search this user's wardrobe by image reference or text using CLIP and Qdrant."),
    ("find_similar", FindSimilarInput, "Find visually similar garments to an owned indexed garment."),
    ("check_duplicates", CheckDuplicatesInput, "Return possible visual duplicates for an analysis; no score proves duplication."),
    ("update_garment", UpdateGarmentInput, "Update one owned garment's metadata; never delete or replace its image."),
    ("request_confirmation", RequestConfirmationInput, "Propose a non-actionable confirmation challenge; this cannot execute deletion."),
)


def _validation_error(error: ValidationError) -> str:
    result = ToolResult[dict[str, Any]](
        status=ToolStatus.ERROR,
        error=ToolError(
            code="INVALID_INPUT", message=str(error)[:500],
            cause_type="ValidationError", retryable=False,
        ),
    )
    return result.model_dump_json()


def build_agent_tools(business: BO1Tools) -> list[Any]:
    """Bind only BO1 Pydantic schemas; identity stays in the captured facade."""
    try:
        from langchain_core.tools import StructuredTool
    except ImportError as error:
        raise RuntimeError("langchain-core is required for BO1 agent tools") from error
    tools = []
    for name, schema, description in TOOL_SPECS:
        method: Callable[[Any], Any] = getattr(business, name)

        def execute(_method: Callable[[Any], Any] = method, _schema: type[BaseModel] = schema, **kwargs: Any) -> str:
            arguments = _schema.model_validate(kwargs)
            result = _method(arguments)
            return result.model_dump_json()

        tools.append(StructuredTool.from_function(
            func=execute, name=name, description=description,
            args_schema=schema, infer_schema=False,
            handle_validation_error=_validation_error,
        ))
    return tools
