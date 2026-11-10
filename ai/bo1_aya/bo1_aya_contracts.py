"""Pydantic contracts for BO1 Smart Wardrobe agent exchanges."""

from __future__ import annotations

from datetime import datetime, timezone
from enum import Enum
from typing import Any, Literal
from uuid import UUID, uuid4

from pydantic import BaseModel, ConfigDict, Field, HttpUrl, field_validator, model_validator

from ai.bo1_aya.bo1_aya_confirmation_contracts import ConfirmationRecord
from ai.bo1_aya.bo1_aya_fashion_review_contracts import FashionReviewRecord, fashion_corner_choices as _fashion_choices


class ExecutionStatus(str, Enum):
    PENDING = "pending"
    RUNNING = "running"
    COMPLETED = "completed"
    FAILED = "failed"
    AWAITING_CONFIRMATION = "awaiting_confirmation"


class ConfirmationAction(str, Enum):
    DELETE_GARMENT = "delete_garment"
    REPLACE_IMAGE = "replace_image"
    BULK_UPDATE = "bulk_update"


class AttributeProvenance(str, Enum):
    PREDICTED = "predicted"
    CONFIRMED = "confirmed"


class ConfirmationStatus(str, Enum):
    PENDING = "pending"
    CONFIRMED = "confirmed"
    REJECTED = "rejected"
    EXPIRED = "expired"


class BO1Contract(BaseModel):
    """Base for strict public payloads; new fields require an explicit schema change."""

    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)


class GarmentMetadata(BO1Contract):
    garment_id: UUID = Field(default_factory=uuid4)
    user_id: UUID
    category: str = Field(min_length=1, max_length=80)
    color: str | None = Field(default=None, max_length=80)
    style: str | None = Field(default=None, max_length=80)
    brand: str | None = Field(default=None, max_length=120)
    season: str | None = Field(default=None, max_length=40)
    pattern: Literal["solid", "striped", "checked", "floral", "polka_dot"] | None = None
    sleeve_length: Literal["sleeveless", "short", "long", "not_applicable"] | None = None
    closure: Literal["zipper", "buttons", "open_front", "pullover", "not_applicable"] | None = None
    attribute_provenance: dict[
        Literal["category", "color", "style", "season", "pattern", "sleeve_length", "closure"], AttributeProvenance
    ] = Field(default_factory=dict)
    tags: list[str] = Field(default_factory=list, max_length=30)
    image_uri: HttpUrl | None = None
    created_at: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))

    @field_validator("created_at")
    @classmethod
    def created_at_must_be_utc(cls, value: datetime) -> datetime:
        if value.tzinfo is None or value.utcoffset() != timezone.utc.utcoffset(value):
            raise ValueError("created_at must be timezone-aware UTC")
        return value.astimezone(timezone.utc)

    @model_validator(mode="after")
    def provenance_requires_an_attribute(self) -> GarmentMetadata:
        for attribute in self.attribute_provenance:
            if getattr(self, attribute) is None:
                raise ValueError(f"attribute_provenance refers to missing {attribute}")
        return self

    @field_validator("tags")
    @classmethod
    def tags_must_be_nonempty_and_unique(cls, tags: list[str]) -> list[str]:
        normalized = [tag.strip() for tag in tags]
        if any(not tag for tag in normalized):
            raise ValueError("tags cannot contain blank values")
        if len(set(normalized)) != len(normalized):
            raise ValueError("tags must be unique")
        return normalized


class VisualAnalysisResult(BO1Contract):
    garment: GarmentMetadata
    clip_model: str
    embedding_dimension: int = Field(ge=1)
    detected_attributes: dict[str, str | float] = Field(default_factory=dict)
    confidence: float | None = Field(default=None, ge=0, le=1)


class SimilaritySearchResult(BO1Contract):
    garment_id: UUID
    user_id: UUID
    score: float = Field(ge=-1, le=1)
    metadata: GarmentMetadata

    @model_validator(mode="after")
    def identifiers_match_metadata(self) -> SimilaritySearchResult:
        if self.user_id != self.metadata.user_id:
            raise ValueError("user_id must match metadata.user_id")
        if self.garment_id != self.metadata.garment_id:
            raise ValueError("garment_id must match metadata.garment_id")
        return self


class GallerySelection(BO1Contract):
    """Current-turn garment IDs verified by the authenticated BO1 server."""

    garment_ids: list[UUID] = Field(max_length=100)
    source: Literal["list_wardrobe", "search_wardrobe", "find_similar"]
    match_count: int = Field(ge=0, le=100)

    @model_validator(mode="after")
    def selection_count_and_ids_are_consistent(self) -> GallerySelection:
        if len(self.garment_ids) != len(set(self.garment_ids)):
            raise ValueError("gallery garment_ids must be unique")
        if self.match_count != len(self.garment_ids):
            raise ValueError("match_count must equal the number of verified garment_ids")
        return self


class ConfirmationRequired(BO1Contract):
    """A scoped confirmation challenge; issuing and verifying it are future work."""

    user_id: UUID
    action: ConfirmationAction
    target_garment_ids: list[UUID] = Field(min_length=1, max_length=100)
    reason: str = Field(min_length=1, max_length=500)
    expires_at: datetime
    status: ConfirmationStatus = ConfirmationStatus.PENDING
    confirmation_token: UUID = Field(default_factory=uuid4)

    @field_validator("target_garment_ids")
    @classmethod
    def targets_must_be_unique(cls, targets: list[UUID]) -> list[UUID]:
        if len(targets) != len(set(targets)):
            raise ValueError("target_garment_ids must be unique")
        return targets

    @field_validator("expires_at")
    @classmethod
    def expiration_must_be_future_utc(cls, value: datetime) -> datetime:
        if value.tzinfo is None or value.utcoffset() != timezone.utc.utcoffset(value):
            raise ValueError("expires_at must be timezone-aware UTC")
        if value <= datetime.now(timezone.utc):
            raise ValueError("expires_at must be in the future")
        return value.astimezone(timezone.utc)

    @field_validator("status")
    @classmethod
    def challenge_must_start_pending(cls, value: ConfirmationStatus) -> ConfirmationStatus:
        if value != ConfirmationStatus.PENDING:
            raise ValueError("confirmation challenge must start pending")
        return value


class AgentRequest(BO1Contract):
    user_id: UUID
    session_id: UUID
    message: str = Field(min_length=1, max_length=4_000)
    request_id: UUID = Field(default_factory=uuid4)
    garment_id: UUID | None = None
    image_uri: HttpUrl | None = None
    context: dict[str, Any] = Field(default_factory=dict)


class AgentResponse(BO1Contract):
    request_id: UUID
    user_id: UUID
    session_id: UUID
    status: ExecutionStatus
    message: str
    visual_analysis: VisualAnalysisResult | None = None
    similarity_results: list[SimilaritySearchResult] = Field(default_factory=list)
    gallery_selection: GallerySelection | None = None
    confirmation_required: ConfirmationRequired | None = None
    confirmation: ConfirmationRecord | None = None
    fashion_review: FashionReviewRecord | None = None
    fashion_corner_choices: dict[str, list[str]] | None = None
    error_code: str | None = None
    wardrobe_page: dict[str, Any] | None = None

    @model_validator(mode="after")
    def nested_data_belongs_to_user(self) -> AgentResponse:
        if self.fashion_review is not None:
            if (self.fashion_review.user_id != self.user_id or self.fashion_review.session_id != self.session_id
                    or self.fashion_review.request_id != self.request_id or self.fashion_review.status != "pending"
                    or self.status != ExecutionStatus.AWAITING_CONFIRMATION
                    or self.confirmation is not None or self.confirmation_required is not None):
                raise ValueError("Fashion review must match its response owner/session and remain separate from deletion")
            if self.fashion_corner_choices != _fashion_choices():
                raise ValueError("Fashion review must expose the exact fifteen correction choices")
        elif self.fashion_corner_choices is not None:
            raise ValueError("Fashion choices require a pending authenticated review")
        if self.confirmation_required is not None:
            if self.confirmation_required.user_id != self.user_id:
                raise ValueError("confirmation user_id must match response user_id")
            if self.status != ExecutionStatus.AWAITING_CONFIRMATION:
                raise ValueError("confirmation requires awaiting_confirmation status")
        if self.confirmation is not None:
            if self.confirmation.user_id != self.user_id or self.confirmation.session_id != self.session_id:
                raise ValueError("confirmation must match response user and session")
            if self.status != ExecutionStatus.AWAITING_CONFIRMATION:
                raise ValueError("confirmation requires awaiting_confirmation status")
        if any(result.user_id != self.user_id for result in self.similarity_results):
            raise ValueError("similarity result user_id must match response user_id")
        if self.visual_analysis is not None and self.visual_analysis.garment.user_id != self.user_id:
            raise ValueError("visual analysis user_id must match response user_id")
        return self
