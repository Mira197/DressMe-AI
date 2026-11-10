"""User-scoped BO1 garment persistence; no vector or other-BO table access."""

from __future__ import annotations

from dataclasses import dataclass
from hashlib import sha256
from datetime import datetime, timezone
from typing import Callable
from uuid import UUID, uuid5

from sqlalchemy import func, select
from sqlalchemy.exc import IntegrityError

from ai.bo1_aya.bo1_aya_contracts import GarmentMetadata
from ai.bo1_aya.bo1_aya_database import BO1Database
from ai.bo1_aya.bo1_aya_models import Garment, IndexingStatus
from ai.bo1_aya.bo1_aya_vector_repository import AuthenticatedUser
from ai.bo1_aya.bo1_aya_seasons import SEASON_VALUES, season_matches


class GarmentConflict(ValueError):
    pass


class GarmentNotFound(LookupError):
    pass


@dataclass(frozen=True)
class DeletionGrant:
    """Trusted-layer authorization marker; issuance/confirmation is future work."""

    user_id: UUID
    garment_id: UUID
    confirmed_at: datetime


def _principal(principal: AuthenticatedUser) -> UUID:
    if not isinstance(principal, AuthenticatedUser):
        raise TypeError("trusted AuthenticatedUser is required")
    return principal.user_id


def _owned(session, user_id: UUID, garment_id: UUID) -> Garment | None:
    return session.scalar(select(Garment).where(
        Garment.user_id == user_id, Garment.garment_id == garment_id, Garment.deleted_at.is_(None),
    ))


class GarmentRepository:
    def __init__(
        self, database: BO1Database,
        *, authorizer: Callable[[AuthenticatedUser, UUID, DeletionGrant], bool] | None = None,
    ) -> None:
        self.database = database
        self._authorizer = authorizer

    def create_garment(
        self, principal: AuthenticatedUser, request_id: UUID, metadata: GarmentMetadata, embedding_sha256: str
    ) -> Garment:
        user_id = _principal(principal)
        if metadata.user_id != user_id:
            raise PermissionError("garment owner does not match authenticated user")
        if not isinstance(request_id, UUID) or len(embedding_sha256) != 64:
            raise ValueError("request_id or embedding digest is invalid")
        row = Garment(
            garment_id=metadata.garment_id, user_id=user_id, request_id=request_id,
            category=metadata.category, color=metadata.color, style=metadata.style,
            season=metadata.season, pattern=metadata.pattern, sleeve_length=metadata.sleeve_length,
            closure=metadata.closure, image_uri=str(metadata.image_uri) if metadata.image_uri else None,
            attribute_provenance={key: value.value for key, value in metadata.attribute_provenance.items()},
            created_at=metadata.created_at, updated_at=datetime.now(timezone.utc),
            indexing_status=IndexingStatus.PENDING.value, embedding_sha256=embedding_sha256,
        )
        try:
            with self.database.transaction() as session:
                session.add(row)
        except IntegrityError as error:
            raise GarmentConflict("garment_id or request_id already exists") from error
        return row

    def restore_deleted_garment(
        self, principal: AuthenticatedUser, request_id: UUID, metadata: GarmentMetadata, embedding_sha256: str
    ) -> Garment:
        """Restore an owner-scoped image identity and refresh its current embedding."""
        user_id = _principal(principal)
        if metadata.user_id != user_id or not isinstance(request_id, UUID) or len(embedding_sha256) != 64:
            raise PermissionError("garment restore scope is invalid")
        with self.database.transaction(immediate=True) as session:
            row = session.scalar(select(Garment).where(
                Garment.user_id == user_id, Garment.request_id == request_id,
            ))
            if row is None or row.deleted_at is None:
                raise GarmentConflict("deleted garment is unavailable for restoration")
            if row.garment_id != metadata.garment_id:
                raise GarmentConflict("restored image does not match the deleted garment")
            row.category = metadata.category
            row.color = metadata.color
            row.style = metadata.style
            row.season = metadata.season
            row.pattern = metadata.pattern
            row.sleeve_length = metadata.sleeve_length
            row.closure = metadata.closure
            row.attribute_provenance = {key: value.value for key, value in metadata.attribute_provenance.items()}
            row.image_uri = str(metadata.image_uri) if metadata.image_uri else None
            row.deleted_at = None
            row.deletion_sync_status = None
            row.indexing_status = IndexingStatus.PENDING.value
            row.indexing_error = None
            row.embedding_sha256 = embedding_sha256
            row.version += 1
            row.updated_at = datetime.now(timezone.utc)
            return row

    def seed_demo_metadata(self, principal: AuthenticatedUser) -> list[Garment]:
        """Create stable synthetic, non-indexed garments only in the isolated demo DB."""
        from ai.bo1_aya.bo1_aya_demo_cli import DEMO_BUSINESS_PATH, DEMO_PRINCIPAL_ID

        expected_path = DEMO_BUSINESS_PATH.resolve()
        if (
            self.database.path != expected_path or not isinstance(principal, AuthenticatedUser)
            or principal.user_id != DEMO_PRINCIPAL_ID
        ):
            raise PermissionError("synthetic seeding is restricted to the BO1 demo database")
        specs = (("jacket", "black"), ("shirt", "white"), ("trousers", "blue"))
        rows: list[Garment] = []
        with self.database.transaction() as session:
            for category, color in specs:
                garment_id = uuid5(principal.user_id, f"bo1_aya_demo:{category}:{color}")
                row = session.scalar(select(Garment).where(
                    Garment.user_id == principal.user_id, Garment.garment_id == garment_id,
                ))
                if row is None:
                    row = Garment(
                        garment_id=garment_id, user_id=principal.user_id,
                        request_id=uuid5(garment_id, "seed"), category=category, color=color,
                        style=None, season=None, attribute_provenance={},
                        indexing_status=IndexingStatus.FAILED.value,
                        indexing_error="Synthetic demo metadata only; no CLIP image or embedding",
                        embedding_sha256=None,
                    )
                    session.add(row)
                rows.append(row)
        return rows

    def get_garment(self, principal: AuthenticatedUser, garment_id: UUID) -> Garment | None:
        user_id = _principal(principal)
        with self.database.transaction() as session:
            return _owned(session, user_id, garment_id)

    def get_by_request(self, principal: AuthenticatedUser, request_id: UUID) -> Garment | None:
        user_id = _principal(principal)
        with self.database.transaction() as session:
            return session.scalar(select(Garment).where(Garment.user_id == user_id, Garment.request_id == request_id))

    def list_garments(
        self, principal: AuthenticatedUser, *, offset: int = 0, limit: int = 20,
        category: str | None = None, color: str | None = None, season: str | None = None,
    ) -> list[Garment]:
        user_id = _principal(principal)
        if type(offset) is not int or offset < 0 or type(limit) is not int or not 1 <= limit <= 100:
            raise ValueError("offset must be nonnegative and limit between 1 and 100")
        if category is not None and (not isinstance(category, str) or not category.strip()):
            raise ValueError("category filter must be a nonempty string")
        if color is not None and (not isinstance(color, str) or not color.strip()):
            raise ValueError("color filter must be a nonempty string")
        if season is not None and season not in SEASON_VALUES:
            raise ValueError("season filter must use a BO1 season value")
        statement = select(Garment).where(Garment.user_id == user_id, Garment.deleted_at.is_(None))
        if category is not None:
            statement = statement.where(func.lower(func.trim(Garment.category)) == category.strip().lower())
        if color is not None:
            statement = statement.where(func.lower(func.trim(Garment.color)) == color.strip().lower())
        if season is not None:
            statement = statement.where(Garment.season.in_([
                value for value in SEASON_VALUES if season_matches(value, season)
            ]))
        with self.database.transaction() as session:
            return list(session.scalars(
                statement.order_by(Garment.created_at, Garment.garment_id).offset(offset).limit(limit)
            ))

    def count_garments(self, principal: AuthenticatedUser, *, category=None, color=None, season=None) -> int:
        statement = select(func.count()).select_from(Garment).where(
            Garment.user_id == _principal(principal), Garment.deleted_at.is_(None))
        if category is not None:
            statement = statement.where(func.lower(func.trim(Garment.category)) == category.strip().lower())
        if color is not None:
            statement = statement.where(func.lower(func.trim(Garment.color)) == color.strip().lower())
        if season is not None:
            statement = statement.where(Garment.season.in_([s for s in SEASON_VALUES if season_matches(s, season)]))
        with self.database.transaction() as session:
            return session.scalar(statement)

    def list_active_for_insights(self, principal: AuthenticatedUser) -> list[Garment]:
        """Read all active rows for exact, user-scoped aggregate statistics."""
        user_id = _principal(principal)
        with self.database.transaction() as session:
            return list(session.scalars(select(Garment).where(
                Garment.user_id == user_id, Garment.deleted_at.is_(None),
            ).order_by(Garment.garment_id)))

    def wardrobe_revision(self, principal: AuthenticatedUser) -> str:
        """User-scoped SQL fingerprint, including tombstones and metadata edits."""
        user_id = _principal(principal)
        with self.database.transaction() as session:
            rows = session.scalars(select(Garment).where(Garment.user_id == user_id).order_by(Garment.garment_id))
            digest = sha256()
            for row in rows:
                digest.update(f"{row.garment_id}:{row.version}:{row.updated_at.isoformat()}:"
                              f"{row.deleted_at.isoformat() if row.deleted_at else ''}:{row.indexing_status}|".encode())
            return digest.hexdigest()

    def update_garment(self, principal: AuthenticatedUser, garment_id: UUID, metadata: GarmentMetadata,
                       *, expected_updated_at: datetime | None = None) -> Garment:
        user_id = _principal(principal)
        if metadata.user_id != user_id or metadata.garment_id != garment_id:
            raise PermissionError("metadata identifiers do not match authenticated garment")
        with self.database.transaction() as session:
            row = _owned(session, user_id, garment_id)
            if row is None:
                raise GarmentNotFound("garment not found")
            if expected_updated_at is not None and row.updated_at != expected_updated_at:
                raise GarmentConflict("garment changed before metadata update")
            row.category = metadata.category
            row.color = metadata.color
            row.style = metadata.style
            row.season = metadata.season
            row.pattern = metadata.pattern
            row.sleeve_length = metadata.sleeve_length
            row.closure = metadata.closure
            row.image_uri = str(metadata.image_uri) if metadata.image_uri else None
            row.attribute_provenance = {key: value.value for key, value in metadata.attribute_provenance.items()}
            row.indexing_status = IndexingStatus.PENDING.value
            row.indexing_error = None
            row.updated_at = datetime.now(timezone.utc)
            row.version += 1
            return row

    def update_indexing_status(
        self, principal: AuthenticatedUser, garment_id: UUID, status: IndexingStatus, error: str | None = None
    ) -> Garment:
        user_id = _principal(principal)
        if not isinstance(status, IndexingStatus):
            raise ValueError("invalid indexing status")
        if status == IndexingStatus.FAILED and not error:
            raise ValueError("failed indexing requires an error")
        with self.database.transaction() as session:
            row = _owned(session, user_id, garment_id)
            if row is None:
                raise GarmentNotFound("garment not found")
            row.indexing_status = status.value
            row.indexing_error = error[:500] if status == IndexingStatus.FAILED and error else None
            row.updated_at = datetime.now(timezone.utc)
            return row

    def delete_garment_record(
        self, principal: AuthenticatedUser, garment_id: UUID, *, grant: DeletionGrant
    ) -> None:
        user_id = _principal(principal)
        if not isinstance(grant, DeletionGrant) or grant.user_id != user_id or grant.garment_id != garment_id:
            raise PermissionError("matching trusted deletion grant is required")
        if grant.confirmed_at.tzinfo is None or grant.confirmed_at.utcoffset() is None or grant.confirmed_at > datetime.now(timezone.utc):
            raise PermissionError("deletion grant timestamp is invalid")
        if self._authorizer is None or not self._authorizer(principal, garment_id, grant):
            raise PermissionError("trusted deletion authorization is not configured or denied")
        with self.database.transaction() as session:
            row = _owned(session, user_id, garment_id)
            if row is None:
                raise GarmentNotFound("garment not found")
            session.delete(row)

    def deletion_state(self, principal: AuthenticatedUser, garment_id: UUID) -> tuple[bool, str | None]:
        with self.database.transaction() as session:
            row = session.scalar(select(Garment).where(
                Garment.user_id == _principal(principal), Garment.garment_id == garment_id,
            ))
            if row is None:
                raise GarmentNotFound("garment not found")
            return row.deleted_at is not None, row.deletion_sync_status

    def set_deletion_sync_status(self, principal: AuthenticatedUser, garment_id: UUID, status: str) -> None:
        if status not in {"synced", "failed"}:
            raise ValueError("invalid deletion sync status")
        with self.database.transaction() as session:
            row = session.scalar(select(Garment).where(
                Garment.user_id == _principal(principal), Garment.garment_id == garment_id,
                Garment.deleted_at.is_not(None),
            ))
            if row is None:
                raise GarmentNotFound("deleted garment not found")
            row.deletion_sync_status = status
