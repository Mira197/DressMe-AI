"""Trusted-layer confirmation payloads; never exposed as LLM tool inputs."""

from __future__ import annotations

from datetime import datetime, timezone
from enum import Enum
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field, field_validator


class Decision(str, Enum):
    APPROVE = "approve"
    REJECT = "reject"
    CANCEL = "cancel"


class ConfirmationState(str, Enum):
    PENDING = "pending"
    APPROVED = "approved"
    REJECTED = "rejected"
    EXPIRED = "expired"
    CONSUMED = "consumed"


class ConfirmationRecord(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)

    confirmation_id: UUID
    user_id: UUID
    thread_id: str = Field(min_length=1)
    session_id: UUID
    request_id: UUID
    operation_type: str
    garment_id: UUID
    expected_version: int = Field(ge=1)
    created_at: datetime
    expires_at: datetime
    status: ConfirmationState
    decision: Decision | None = None
    decided_at: datetime | None = None

    @field_validator("created_at", "expires_at", "decided_at")
    @classmethod
    def utc_aware(cls, value: datetime | None) -> datetime | None:
        if value is not None and (value.tzinfo is None or value.utcoffset() != timezone.utc.utcoffset(value)):
            raise ValueError("confirmation timestamps must be aware UTC")
        return value


class ConfirmationOutcome(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)

    confirmation_id: UUID
    status: ConfirmationState
    garment_deleted: bool = False
    vector_synchronized: bool = False
    message: str
