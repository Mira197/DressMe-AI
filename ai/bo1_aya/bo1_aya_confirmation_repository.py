"""Atomic, user-scoped confirmation decisions in BO1 business SQLite."""

from __future__ import annotations

from datetime import datetime, timedelta, timezone
from uuid import UUID, uuid4

from sqlalchemy import select, update

from ai.bo1_aya.bo1_aya_confirmation_contracts import ConfirmationRecord, ConfirmationState, Decision
from ai.bo1_aya.bo1_aya_database import BO1Database
from ai.bo1_aya.bo1_aya_models import Confirmation, Garment
from ai.bo1_aya.bo1_aya_vector_repository import AuthenticatedUser


class ConfirmationConflict(ValueError):
    """Wrong owner, thread, version, expiry or a replayed decision."""


def _record(row: Confirmation) -> ConfirmationRecord:
    return ConfirmationRecord.model_validate({name: getattr(row, name) for name in ConfirmationRecord.model_fields})


class ConfirmationRepository:
    def __init__(self, database: BO1Database) -> None:
        self.database = database

    def propose(
        self, principal: AuthenticatedUser, *, thread_id: str, session_id: UUID,
        request_id: UUID, garment_id: UUID, expires_at: datetime,
    ) -> ConfirmationRecord:
        now = datetime.now(timezone.utc)
        if (
            not isinstance(principal, AuthenticatedUser)
            or expires_at.tzinfo is None or expires_at.utcoffset() != timezone.utc.utcoffset(expires_at)
            or not now < expires_at <= now + timedelta(minutes=15, seconds=5)
        ):
            raise ValueError("trusted principal and bounded UTC expiry are required")
        with self.database.transaction() as session:
            existing = session.scalar(select(Confirmation).where(
                Confirmation.user_id == principal.user_id, Confirmation.request_id == request_id,
            ))
            if existing is not None:
                if existing.thread_id != thread_id or existing.session_id != session_id or existing.garment_id != garment_id:
                    raise ConfirmationConflict("replayed request has different confirmation scope")
                return _record(existing)
            garment = session.scalar(select(Garment).where(
                Garment.user_id == principal.user_id, Garment.garment_id == garment_id,
                Garment.deleted_at.is_(None),
            ))
            if garment is None:
                raise ConfirmationConflict("target garment is unavailable to the authenticated user")
            row = Confirmation(
                confirmation_id=uuid4(), user_id=principal.user_id,
                thread_id=thread_id, session_id=session_id, request_id=request_id,
                operation_type="delete_garment", garment_id=garment_id,
                expected_version=garment.version, created_at=now,
                expires_at=expires_at,
                status=ConfirmationState.PENDING.value,
            )
            session.add(row)
            session.flush()
            return _record(row)

    def get_by_request(self, principal: AuthenticatedUser, *, request_id: UUID, thread_id: str, session_id: UUID) -> ConfirmationRecord:
        with self.database.transaction() as session:
            row = session.scalar(select(Confirmation).where(
                Confirmation.user_id == principal.user_id,
                Confirmation.request_id == request_id,
                Confirmation.thread_id == thread_id,
                Confirmation.session_id == session_id,
            ))
            if row is None:
                raise ConfirmationConflict("confirmation not found for authenticated request")
            return _record(row)

    def get(self, principal: AuthenticatedUser, confirmation_id: UUID, *, thread_id: str, session_id: UUID) -> ConfirmationRecord:
        if not isinstance(principal, AuthenticatedUser):
            raise TypeError("trusted principal required")
        with self.database.transaction() as session:
            row = session.scalar(select(Confirmation).where(
                Confirmation.confirmation_id == confirmation_id,
                Confirmation.user_id == principal.user_id,
                Confirmation.thread_id == thread_id,
                Confirmation.session_id == session_id,
            ))
            if row is None:
                raise ConfirmationConflict("confirmation not found for authenticated thread")
            return _record(row)

    def require_active(self, principal: AuthenticatedUser, confirmation_id: UUID, *,
                       thread_id: str, session_id: UUID, request_id: UUID | None = None,
                       garment_id: UUID | None = None) -> ConfirmationRecord:
        """Read-only check of the current challenge and its still-live target."""
        record = self.get(principal, confirmation_id, thread_id=thread_id, session_id=session_id)
        if (record.status is not ConfirmationState.PENDING
                or record.expires_at <= datetime.now(timezone.utc)
                or record.operation_type != "delete_garment"
                or (request_id is not None and record.request_id != request_id)
                or (garment_id is not None and record.garment_id != garment_id)):
            raise ConfirmationConflict("confirmation is not active for this request")
        with self.database.transaction() as session:
            garment = session.scalar(select(Garment).where(
                Garment.user_id == principal.user_id,
                Garment.garment_id == record.garment_id,
                Garment.deleted_at.is_(None),
                Garment.version == record.expected_version,
            ))
            if garment is None:
                raise ConfirmationConflict("garment version changed or target unavailable")
        return record

    def decide(
        self, principal: AuthenticatedUser, confirmation_id: UUID, *,
        thread_id: str, session_id: UUID, decision: Decision,
    ) -> ConfirmationRecord:
        if not isinstance(decision, Decision):
            raise ValueError("explicit trusted decision required")
        now = datetime.now(timezone.utc)
        with self.database.transaction() as session:
            row = session.scalar(select(Confirmation).where(
                Confirmation.confirmation_id == confirmation_id,
                Confirmation.user_id == principal.user_id,
                Confirmation.thread_id == thread_id,
                Confirmation.session_id == session_id,
            ))
            if row is None:
                raise ConfirmationConflict("confirmation not found for authenticated thread")
            if row.status != ConfirmationState.PENDING.value:
                raise ConfirmationConflict("confirmation is no longer pending")
            if row.expires_at <= now:
                row.status = ConfirmationState.EXPIRED.value
                row.decided_at = now
                session.flush()
                return _record(row)
            claimed = session.execute(update(Confirmation).where(
                Confirmation.confirmation_id == confirmation_id,
                Confirmation.status == ConfirmationState.PENDING.value,
            ).values(status=ConfirmationState.APPROVED.value if decision is Decision.APPROVE else ConfirmationState.REJECTED.value)).rowcount
            if claimed != 1:
                raise ConfirmationConflict("confirmation was decided concurrently")
            if decision is Decision.APPROVE:
                changed = session.execute(update(Garment).where(
                    Garment.user_id == principal.user_id,
                    Garment.garment_id == row.garment_id,
                    Garment.version == row.expected_version,
                    Garment.deleted_at.is_(None),
                ).values(
                    deleted_at=now, version=Garment.version + 1,
                    deletion_sync_status="pending", updated_at=now,
                )).rowcount
                if changed != 1:
                    raise ConfirmationConflict("garment version changed or target unavailable")
                row.status = ConfirmationState.CONSUMED.value
            else:
                row.status = ConfirmationState.REJECTED.value
            row.decision = decision.value
            row.decided_at = now
            session.flush()
            return _record(row)
