"""Atomic, owner-scoped Fashion review decisions; no Qdrant dependency."""

from datetime import datetime, timedelta, timezone
from hashlib import file_digest
from pathlib import Path
from typing import Callable
from uuid import UUID, uuid4

from sqlalchemy import func, select, update

from ai.bo1_aya.bo1_aya_confirmation_contracts import Decision
from ai.bo1_aya.bo1_aya_database import BO1Database
from ai.bo1_aya.bo1_aya_fashion_review_contracts import FashionReviewDecision, FashionReviewRecord, PreparedFashionReview
from ai.bo1_aya.bo1_aya_fashion_universe_contracts import FashionUniverseResult
from ai.bo1_aya.bo1_aya_memory import thread_id_for
from ai.bo1_aya.bo1_aya_models import FashionReview, Garment
from ai.bo1_aya.bo1_aya_vector_repository import AuthenticatedUser


class FashionReviewConflict(ValueError):
    pass


def image_sha256(path: Path) -> str:
    """Stream the image and close the handle explicitly (including on Windows)."""
    with path.open("rb") as stream:
        return file_digest(stream, "sha256").hexdigest()


def _record(row: FashionReview) -> FashionReviewRecord:
    values = {name: getattr(row, name) for name in FashionReviewRecord.model_fields
              if name not in {"classification", "operation_type"}}
    return FashionReviewRecord(classification=FashionUniverseResult.model_validate(row.proposal), **values)


class FashionReviewRepository:
    def __init__(self, database: BO1Database, *,
                 garment_image_resolver: Callable[[AuthenticatedUser, UUID], Path] | None = None,
                 clock: Callable[[], datetime] | None = None):
        self.database = database
        self.image_resolver = garment_image_resolver
        self.clock = clock or (lambda: datetime.now(timezone.utc))

    @staticmethod
    def _scope(principal, session_id, thread_id):
        if not isinstance(principal, AuthenticatedUser) or thread_id != thread_id_for(principal, session_id):
            raise FashionReviewConflict("trusted principal and matching session thread required")

    @staticmethod
    def _owned(session, principal, garment_id):
        row = session.scalar(select(Garment).where(Garment.garment_id == garment_id,
            Garment.user_id == principal.user_id, Garment.deleted_at.is_(None)))
        if row is None:
            raise FashionReviewConflict("article unavailable to the authenticated owner")
        return row

    def _verify_image(self, principal, garment_id, expected_hash):
        if self.image_resolver is None:
            raise FashionReviewConflict("trusted article-image resolver is required")
        path = self.image_resolver(principal, garment_id)
        if not isinstance(path, Path) or not path.is_file() or image_sha256(path) != expected_hash:
            raise FashionReviewConflict("article image changed or does not match the classification")

    def prepare(self, principal: AuthenticatedUser, garment_id: UUID, classification: FashionUniverseResult,
                source_hash: str, duplicate_snapshot: dict) -> PreparedFashionReview:
        if not isinstance(principal, AuthenticatedUser):
            raise TypeError("trusted principal required")
        with self.database.transaction() as session:
            row = self._owned(session, principal, garment_id)
            self._verify_image(principal, garment_id, source_hash)
            return PreparedFashionReview(garment_id=garment_id, expected_version=row.version,
                classification=classification, source_image_sha256=source_hash, duplicate_snapshot=duplicate_snapshot)

    def propose(self, principal: AuthenticatedUser, prepared: PreparedFashionReview, *,
                thread_id: str, session_id: UUID, request_id: UUID) -> FashionReviewRecord:
        self._scope(principal, session_id, thread_id)
        now = self.clock()
        with self.database.transaction(immediate=True) as session:
            existing = session.scalar(select(FashionReview).where(FashionReview.user_id == principal.user_id,
                FashionReview.request_id == request_id))
            if existing is not None:
                record = _record(existing)
                if (record.thread_id != thread_id or record.session_id != session_id
                        or any(getattr(record, k) != v for k, v in prepared.__dict__.items())):
                    raise FashionReviewConflict("request replay has different Fashion scope")
                return record  # Needed for LangGraph interrupt replay, not an approval.
            garment = self._owned(session, principal, prepared.garment_id)
            if garment.version != prepared.expected_version:
                raise FashionReviewConflict("article changed before review")
            self._verify_image(principal, prepared.garment_id, prepared.source_image_sha256)
            session.execute(update(FashionReview).where(FashionReview.user_id == principal.user_id,
                FashionReview.garment_id == prepared.garment_id, FashionReview.status == "pending").where(
                    (FashionReview.expires_at <= now) | (FashionReview.expected_version != garment.version)
                ).values(status="expired", decided_at=now))
            active = session.scalar(select(FashionReview).where(FashionReview.user_id == principal.user_id,
                FashionReview.garment_id == prepared.garment_id, FashionReview.status == "pending",
                FashionReview.expected_version == garment.version))
            if active is not None:
                raise FashionReviewConflict("another Fashion review for this article is already pending")
            row = FashionReview(confirmation_id=uuid4(), user_id=principal.user_id,
                garment_id=prepared.garment_id, thread_id=thread_id, session_id=session_id,
                request_id=request_id, expected_version=prepared.expected_version,
                source_image_sha256=prepared.source_image_sha256,
                proposal=prepared.classification.model_dump(mode="json"),
                duplicate_snapshot=prepared.duplicate_snapshot, config_version=prepared.classification.config_version,
                review_version=1 + (session.scalar(select(func.max(FashionReview.review_version)).where(
                    FashionReview.user_id == principal.user_id, FashionReview.garment_id == prepared.garment_id)) or 0),
                status="pending", created_at=now, expires_at=now + timedelta(minutes=5))
            session.add(row)
            session.flush()
            return _record(row)

    def get(self, principal: AuthenticatedUser, confirmation_id: UUID, *, thread_id: str, session_id: UUID) -> FashionReviewRecord:
        self._scope(principal, session_id, thread_id)
        with self.database.transaction() as session:
            row = session.scalar(select(FashionReview).where(FashionReview.confirmation_id == confirmation_id,
                FashionReview.user_id == principal.user_id, FashionReview.thread_id == thread_id,
                FashionReview.session_id == session_id))
            if row is None:
                raise FashionReviewConflict("Fashion review unavailable for this authenticated session")
            return _record(row)

    def decide(self, principal: AuthenticatedUser, command: FashionReviewDecision, *, thread_id: str) -> FashionReviewRecord:
        if not isinstance(command, FashionReviewDecision):
            raise TypeError("structured trusted Fashion decision required")
        self._scope(principal, command.session_id, thread_id)
        now = self.clock()
        with self.database.transaction(immediate=True) as session:
            row = session.scalar(select(FashionReview).where(FashionReview.confirmation_id == command.confirmation_id,
                FashionReview.user_id == principal.user_id, FashionReview.thread_id == thread_id,
                FashionReview.session_id == command.session_id, FashionReview.garment_id == command.garment_id))
            if row is None or row.status != "pending":
                raise FashionReviewConflict("Fashion review not pending for this owner/article/session")
            if row.expires_at <= now:
                row.status, row.decided_at = "expired", now
                session.flush()
                return _record(row)
            if command.decision is Decision.APPROVE:
                garment = self._owned(session, principal, row.garment_id)
                if garment.version != row.expected_version:
                    raise FashionReviewConflict("article was changed after the proposal")
                self._verify_image(principal, row.garment_id, row.source_image_sha256)
                row.final_universe, row.final_corner = command.universe, command.corner
                row.confirmed_at = now
                row.status = "consumed"
            else:
                row.status = "rejected"
            row.decision, row.decided_at = command.decision.value, now
            session.flush()
            return _record(row)

    def require_active(self, principal: AuthenticatedUser, confirmation_id: UUID, *, thread_id: str, session_id: UUID) -> FashionReviewRecord:
        record = self.get(principal, confirmation_id, thread_id=thread_id, session_id=session_id)
        if record.status != "pending" or record.expires_at <= self.clock():
            raise FashionReviewConflict("Fashion review is expired or already resolved")
        with self.database.transaction() as session:
            garment = self._owned(session, principal, record.garment_id)
            if garment.version != record.expected_version:
                raise FashionReviewConflict("article changed after the proposal")
            self._verify_image(principal, record.garment_id, record.source_image_sha256)
        return record

    def confirmed_for_article(self, principal: AuthenticatedUser, garment_id: UUID) -> FashionReviewRecord | None:
        if not isinstance(principal, AuthenticatedUser):
            raise TypeError("trusted principal required")
        with self.database.transaction() as session:
            garment = self._owned(session, principal, garment_id)
            row = session.scalar(select(FashionReview).where(FashionReview.user_id == principal.user_id,
                FashionReview.garment_id == garment_id, FashionReview.status == "consumed",
                FashionReview.expected_version == garment.version).order_by(FashionReview.review_version.desc()))
            if row is None:
                return None
            self._verify_image(principal, garment_id, row.source_image_sha256)
            return _record(row)
