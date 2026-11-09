"""BO1-owned SQLAlchemy 2.x schema; no engine or connection at import."""

from __future__ import annotations

from datetime import datetime, timezone
from enum import Enum
from typing import Any
from uuid import UUID

from sqlalchemy import CheckConstraint, DateTime, ForeignKey, Index, Integer, JSON, String, UniqueConstraint, Uuid, text
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column
from sqlalchemy.types import TypeDecorator


class IndexingStatus(str, Enum):
    PENDING = "pending"
    INDEXED = "indexed"
    FAILED = "failed"


class UTCDateTime(TypeDecorator[datetime]):
    """Keep UTC-aware Python dates even when SQLite discards timezone metadata."""

    impl = DateTime(timezone=True)
    cache_ok = True

    def process_bind_param(self, value: datetime | None, dialect: Any) -> datetime | None:
        if value is None:
            return None
        if value.tzinfo is None or value.utcoffset() is None:
            raise ValueError("database timestamps must be timezone-aware")
        return value.astimezone(timezone.utc)

    def process_result_value(self, value: datetime | None, dialect: Any) -> datetime | None:
        if value is None:
            return None
        if value.tzinfo is None:
            return value.replace(tzinfo=timezone.utc)
        return value.astimezone(timezone.utc)


class BO1Base(DeclarativeBase):
    pass


class Garment(BO1Base):
    """Durable metadata and vector-index state; no CLIP vector is stored here."""

    __tablename__ = "bo1_aya_garments"
    __table_args__ = (
        UniqueConstraint("user_id", "request_id", name="bo1_aya_uq_user_request"),
        CheckConstraint("indexing_status IN ('pending', 'indexed', 'failed')", name="bo1_aya_ck_indexing_status"),
        Index("bo1_aya_ix_user_created", "user_id", "created_at", "garment_id"),
    )

    garment_id: Mapped[UUID] = mapped_column(Uuid(as_uuid=True), primary_key=True)
    user_id: Mapped[UUID] = mapped_column(Uuid(as_uuid=True), nullable=False, index=True)
    request_id: Mapped[UUID] = mapped_column(Uuid(as_uuid=True), nullable=False)
    category: Mapped[str] = mapped_column(String(80), nullable=False)
    color: Mapped[str | None] = mapped_column(String(80))
    style: Mapped[str | None] = mapped_column(String(80))
    season: Mapped[str | None] = mapped_column(String(40))
    pattern: Mapped[str | None] = mapped_column(String(40))
    sleeve_length: Mapped[str | None] = mapped_column(String(40))
    closure: Mapped[str | None] = mapped_column(String(40))
    image_uri: Mapped[str | None] = mapped_column(String(2048))
    attribute_provenance: Mapped[dict[str, str]] = mapped_column(JSON, nullable=False, default=dict)
    created_at: Mapped[datetime] = mapped_column(UTCDateTime(), default=lambda: datetime.now(timezone.utc), nullable=False)
    updated_at: Mapped[datetime] = mapped_column(UTCDateTime(), default=lambda: datetime.now(timezone.utc), nullable=False)
    indexing_status: Mapped[str] = mapped_column(String(16), default=IndexingStatus.PENDING.value, nullable=False)
    indexing_error: Mapped[str | None] = mapped_column(String(500))
    embedding_sha256: Mapped[str | None] = mapped_column(String(64), nullable=True)
    version: Mapped[int] = mapped_column(Integer, nullable=False, default=1)
    deleted_at: Mapped[datetime | None] = mapped_column(UTCDateTime())
    deletion_sync_status: Mapped[str | None] = mapped_column(String(16))


class Confirmation(BO1Base):
    """Trusted BO1 decision record, separate from LangGraph checkpoints."""

    __tablename__ = "bo1_aya_confirmations"
    __table_args__ = (
        UniqueConstraint("user_id", "request_id", name="bo1_aya_uq_confirmation_request"),
        Index("bo1_aya_ix_confirmation_thread", "user_id", "thread_id", "status"),
    )

    confirmation_id: Mapped[UUID] = mapped_column(Uuid(as_uuid=True), primary_key=True)
    user_id: Mapped[UUID] = mapped_column(Uuid(as_uuid=True), nullable=False)
    thread_id: Mapped[str] = mapped_column(String(100), nullable=False)
    session_id: Mapped[UUID] = mapped_column(Uuid(as_uuid=True), nullable=False)
    request_id: Mapped[UUID] = mapped_column(Uuid(as_uuid=True), nullable=False)
    operation_type: Mapped[str] = mapped_column(String(32), nullable=False)
    garment_id: Mapped[UUID] = mapped_column(Uuid(as_uuid=True), nullable=False)
    expected_version: Mapped[int] = mapped_column(Integer, nullable=False)
    created_at: Mapped[datetime] = mapped_column(UTCDateTime(), nullable=False)
    expires_at: Mapped[datetime] = mapped_column(UTCDateTime(), nullable=False)
    status: Mapped[str] = mapped_column(String(16), nullable=False)
    decision: Mapped[str | None] = mapped_column(String(16))
    decided_at: Mapped[datetime | None] = mapped_column(UTCDateTime())


class FashionReview(BO1Base):
    """Append-only review history, separate from deletion grants and garment data."""

    __tablename__ = "bo1_aya_fashion_reviews"
    __table_args__ = (
        UniqueConstraint("user_id", "request_id", name="bo1_aya_uq_fashion_request"),
        UniqueConstraint("user_id", "garment_id", "review_version", name="bo1_aya_uq_fashion_revision"),
        CheckConstraint("status IN ('pending', 'rejected', 'expired', 'consumed')", name="bo1_aya_ck_fashion_status"),
        Index("bo1_aya_uq_pending_fashion", "user_id", "garment_id", unique=True,
              sqlite_where=text("status = 'pending'")),
    )
    confirmation_id: Mapped[UUID] = mapped_column(Uuid(as_uuid=True), primary_key=True)
    garment_id: Mapped[UUID] = mapped_column(ForeignKey("bo1_aya_garments.garment_id"), nullable=False)
    user_id: Mapped[UUID] = mapped_column(Uuid(as_uuid=True), nullable=False)
    thread_id: Mapped[str] = mapped_column(String(100), nullable=False)
    session_id: Mapped[UUID] = mapped_column(Uuid(as_uuid=True), nullable=False)
    request_id: Mapped[UUID] = mapped_column(Uuid(as_uuid=True), nullable=False)
    expected_version: Mapped[int] = mapped_column(Integer, nullable=False)
    review_version: Mapped[int] = mapped_column(Integer, nullable=False)
    source_image_sha256: Mapped[str] = mapped_column(String(64), nullable=False)
    proposal: Mapped[dict[str, Any]] = mapped_column(JSON, nullable=False)
    duplicate_snapshot: Mapped[dict[str, Any]] = mapped_column(JSON, nullable=False)
    config_version: Mapped[str] = mapped_column(String(71), nullable=False)
    status: Mapped[str] = mapped_column(String(16), nullable=False)
    final_universe: Mapped[str | None] = mapped_column(String(40))
    final_corner: Mapped[str | None] = mapped_column(String(80))
    decision: Mapped[str | None] = mapped_column(String(16))
    created_at: Mapped[datetime] = mapped_column(UTCDateTime(), nullable=False)
    expires_at: Mapped[datetime] = mapped_column(UTCDateTime(), nullable=False)
    decided_at: Mapped[datetime | None] = mapped_column(UTCDateTime())
    confirmed_at: Mapped[datetime | None] = mapped_column(UTCDateTime())
