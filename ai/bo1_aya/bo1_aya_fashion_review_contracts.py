"""Fashion decisions belong to the authenticated application, never the LLM."""

from datetime import datetime, timezone
from typing import Any, Literal
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field, StrictBool, field_validator, model_validator

from ai.bo1_aya.bo1_aya_confirmation_contracts import Decision
from ai.bo1_aya.bo1_aya_fashion_universe_contracts import CORNERS, FashionUniverseResult


class FashionReviewDecision(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)
    confirmation_id: UUID
    session_id: UUID
    garment_id: UUID
    decision: Decision
    universe: Literal["Wardrobe Studio", "Vanity Lounge"] | None = None
    corner: str | None = None
    acknowledge_duplicates: StrictBool = False

    @model_validator(mode="after")
    def explicit_choice(self):
        if self.decision is Decision.APPROVE:
            if self.universe is None or self.corner not in CORNERS[self.universe] or not self.acknowledge_duplicates:
                raise ValueError("approval requires an exact universe/corner and explicit duplicate-warning acknowledgment")
        elif self.universe is not None or self.corner is not None or self.acknowledge_duplicates:
            raise ValueError("refusal/cancellation cannot contain an approved corner")
        return self


class PreparedFashionReview(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)
    garment_id: UUID
    expected_version: int = Field(ge=1)
    source_image_sha256: str = Field(pattern=r"^[0-9a-f]{64}$")
    classification: FashionUniverseResult
    duplicate_snapshot: dict[str, Any]


class FashionReviewRecord(PreparedFashionReview):
    confirmation_id: UUID
    user_id: UUID
    thread_id: str
    session_id: UUID
    request_id: UUID
    review_version: int = Field(ge=1)
    operation_type: Literal["validate_fashion_corner"] = "validate_fashion_corner"
    status: Literal["pending", "rejected", "expired", "consumed"]
    final_universe: str | None = None
    final_corner: str | None = None
    decision: Decision | None = None
    created_at: datetime
    expires_at: datetime
    decided_at: datetime | None = None
    confirmed_at: datetime | None = None
    config_version: str

    @field_validator("created_at", "expires_at", "decided_at", "confirmed_at")
    @classmethod
    def utc(cls, value):
        if value is not None and (value.tzinfo is None or value.utcoffset() != timezone.utc.utcoffset(value)):
            raise ValueError("Fashion dates must be UTC-aware")
        return value

    @model_validator(mode="after")
    def coherent_record(self):
        if self.config_version != self.classification.config_version:
            raise ValueError("review configuration must match its immutable proposal")
        if self.status == "consumed":
            if (self.final_universe not in CORNERS or self.final_corner not in CORNERS[self.final_universe]
                    or self.confirmed_at is None or self.decision is not Decision.APPROVE):
                raise ValueError("consumed Fashion review requires a valid confirmed choice")
        elif self.final_universe is not None or self.final_corner is not None or self.confirmed_at is not None:
            raise ValueError("unapproved reviews cannot contain a confirmed assignment")
        return self


def fashion_corner_choices() -> dict[str, list[str]]:
    """Exact fifteen correction choices, built by the application, not the LLM."""
    return {universe: list(corners) for universe, corners in CORNERS.items()}
