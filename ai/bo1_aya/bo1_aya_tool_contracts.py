"""Strict, LLM-independent BO1 tool inputs and outputs."""

from __future__ import annotations

from datetime import datetime
from enum import Enum
from typing import Generic, Literal, TypeVar
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field, model_validator

from ai.bo1_aya.bo1_aya_contracts import ConfirmationAction, ConfirmationRequired, GarmentMetadata, SimilaritySearchResult
from ai.bo1_aya.bo1_aya_seasons import SeasonValue
from ai.bo1_aya.bo1_aya_models import IndexingStatus
from ai.bo1_aya.bo1_aya_visual_analyzer import BO1CategoryMatch
from ai.bo1_aya.bo1_aya_fashion_taxonomy import FASHION_CATEGORIES
from ai.bo1_aya.bo1_aya_fashion_universe_contracts import CORNERS, FashionUniverseResult


class ToolContract(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)


class ToolStatus(str, Enum):
    SUCCESS = "success"
    ERROR = "error"
    AWAITING_CONFIRMATION = "awaiting_confirmation"


class ToolError(ToolContract):
    code: str = Field(min_length=1)
    message: str = Field(min_length=1)
    cause_type: str = Field(min_length=1)
    retryable: bool = False


T = TypeVar("T")


class ToolResult(ToolContract, Generic[T]):
    status: ToolStatus
    data: T | None = None
    error: ToolError | None = None

    @model_validator(mode="after")
    def coherent_result(self) -> ToolResult[T]:
        if self.status == ToolStatus.ERROR and self.error is None:
            raise ValueError("error result requires error")
        if self.status != ToolStatus.ERROR and (self.data is None or self.error is not None):
            raise ValueError("successful result requires data and no error")
        return self


class AnalyzeGarmentInput(ToolContract):
    image_ref: str = Field(min_length=1, max_length=256)


class ClassifyFashionCornerInput(ToolContract):
    """Opaque reference resolved for the captured principal, never a user ID."""

    image_ref: str = Field(min_length=1, max_length=256)


class RequestFashionConfirmationInput(ToolContract):
    analysis_id: UUID
    garment_id: UUID


class FashionCornerData(ToolContract):
    """Consultation only: closed-set scores cannot establish taxonomy membership."""

    analysis_id: UUID
    classification: FashionUniverseResult
    taxonomy_membership: Literal["unverified"] = "unverified"
    out_of_taxonomy_detection: Literal["not_calibrated"] = "not_calibrated"
    requires_human_validation: Literal[True] = True
    storage_allowed: Literal[False] = False
    duplicate_check_required: Literal[True] = True
    note: str = (
        "Top-2 proposals only. The margin is not an out-of-taxonomy detector. "
        "classification.requires_human_validation describes margin ambiguity only; "
        "this outer human-validation requirement also covers unverified taxonomy membership. "
        "An unsupported product may still score highly. Ask the user to verify "
        "taxonomy membership and the proposed corner; do not force a corner. "
        "This classification tool cannot approve or store a corner; use the dedicated human review workflow. "
        "check_duplicates accepts this analysis_id for read-only candidate review."
    )


class AnalysisData(ToolContract):
    analysis_id: UUID
    predicted_category: str | None
    category_matches: list[BO1CategoryMatch]
    ambiguous: bool
    abstained: bool


class AddGarmentInput(ToolContract):
    analysis_id: UUID
    request_id: UUID
    garment_id: UUID


class GarmentView(ToolContract):
    metadata: GarmentMetadata
    request_id: UUID
    updated_at: datetime
    indexing_status: IndexingStatus
    indexing_error: str | None = None
    collection: dict[str, str | None] | None = None
    collection_status: Literal["confirmed", "unassigned", "unavailable"] = "unavailable"
    unavailable_attributes: list[str] = Field(default_factory=lambda: ["subcategory", "fabric", "brand", "tags"])


class ListWardrobeInput(ToolContract):
    offset: int = Field(default=0, ge=0)
    limit: int = Field(default=20, ge=1, le=100)
    category: str | None = Field(default=None, min_length=1, max_length=80)
    color: str | None = Field(default=None, min_length=1, max_length=80)
    season: SeasonValue | None = None
    garment_id: UUID | None = None

    @model_validator(mode="after")
    def category_must_use_bo1_taxonomy(self) -> ListWardrobeInput:
        if self.category is not None and self.category.casefold() not in {item.key for item in FASHION_CATEGORIES}:
            raise ValueError("category must use a BO1 fashion taxonomy value")
        return self


class WardrobeListData(ToolContract):
    items: list[GarmentView]
    offset: int
    limit: int
    total: int | None = None
    next_offset: int | None = None
    has_more: bool = False
    filters: dict[str, str] = Field(default_factory=dict)


class GetWardrobeInsightsInput(ToolContract):
    """Optional BO1 season; identity is always captured by the trusted tool facade."""

    season: Literal["spring", "summer", "autumn", "winter"] | None = None


class SearchWardrobeInput(ToolContract):
    modality: Literal["image", "text"]
    query: str = Field(min_length=1, max_length=4096)
    top_k: int = Field(default=5, ge=1, le=99)


class FindSimilarInput(ToolContract):
    garment_id: UUID
    top_k: int = Field(default=5, ge=1, le=99)


class SearchData(ToolContract):
    results: list[SimilaritySearchResult]


class AttributeComparison(ToolContract):
    incoming_value: str
    candidate_value: str
    matches: bool
    reliable: bool


class CheckDuplicatesInput(ToolContract):
    analysis_id: UUID
    top_k: int = Field(default=5, ge=1, le=99)


class DuplicateCandidate(ToolContract):
    garment: GarmentMetadata
    visual_similarity: float = Field(ge=-1, le=1)
    same_category: bool
    relation: Literal["probable_duplicate", "very_similar", "distinct", "uncertain"] = "uncertain"
    compared_attributes: dict[str, AttributeComparison] = Field(default_factory=dict)
    uncertain: bool = True
    reasons: list[str] = Field(default_factory=list)
    duplicate_confirmed: Literal[False] = False
    reason: str


class DuplicateData(ToolContract):
    candidates: list[DuplicateCandidate]
    interpretation: str = "Visual neighbours are candidates for review, not proven duplicates."


class UpdateGarmentInput(ToolContract):
    garment_id: UUID
    category: str | None = Field(default=None, min_length=1, max_length=80)
    color: str | None = Field(default=None, max_length=80)
    style: str | None = Field(default=None, max_length=80)
    season: SeasonValue | None = None
    pattern: Literal["solid", "striped", "checked", "floral", "polka_dot"] | None = None
    sleeve_length: Literal["sleeveless", "short", "long", "not_applicable"] | None = None
    closure: Literal["zipper", "buttons", "open_front", "pullover", "not_applicable"] | None = None

    @model_validator(mode="after")
    def has_change(self) -> UpdateGarmentInput:
        if not self.model_fields_set.intersection({"category", "color", "style", "season", "pattern", "sleeve_length", "closure"}):
            raise ValueError("at least one metadata field must be supplied")
        if "category" in self.model_fields_set and self.category is None:
            raise ValueError("category cannot be cleared")
        if self.category is not None and self.category.casefold() in {
            corner.casefold() for corners in CORNERS.values() for corner in corners
        }:
            raise ValueError("Fashion corners are not business categories")
        return self


class RequestConfirmationInput(ToolContract):
    action: ConfirmationAction
    target_garment_ids: list[UUID] = Field(min_length=1, max_length=100)
    reason: str = Field(min_length=1, max_length=500)
    expires_in_minutes: int = Field(default=5, ge=1, le=15)


class ConfirmationData(ToolContract):
    challenge: ConfirmationRequired
    actionable: Literal[False] = False
