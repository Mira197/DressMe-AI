"""BO1 business coordination across SQL metadata and Qdrant vectors."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime
from hashlib import sha256
from struct import pack
from typing import Sequence
from uuid import UUID

from ai.bo1_aya.bo1_aya_contracts import GarmentMetadata
from ai.bo1_aya.bo1_aya_garment_repository import GarmentConflict, GarmentNotFound, GarmentRepository
from ai.bo1_aya.bo1_aya_models import Garment, IndexingStatus
from ai.bo1_aya.bo1_aya_qdrant_service import validated_vector
from ai.bo1_aya.bo1_aya_vector_repository import AuthenticatedUser, VectorRepository


@dataclass(frozen=True)
class WardrobeGarment:
    metadata: GarmentMetadata
    request_id: UUID
    updated_at: datetime
    indexing_status: IndexingStatus
    indexing_error: str | None


def _metadata(row: Garment) -> GarmentMetadata:
    return GarmentMetadata(
        garment_id=row.garment_id, user_id=row.user_id, category=row.category,
        color=row.color, style=row.style, season=row.season, pattern=row.pattern,
        sleeve_length=row.sleeve_length, closure=row.closure, image_uri=row.image_uri,
        attribute_provenance=row.attribute_provenance, created_at=row.created_at,
    )


def _snapshot(row: Garment) -> WardrobeGarment:
    return WardrobeGarment(_metadata(row), row.request_id, row.updated_at, IndexingStatus(row.indexing_status), row.indexing_error)


def _digest(vector: list[float]) -> str:
    return sha256(pack(f"!{len(vector)}d", *vector)).hexdigest()


def _same_metadata(left: GarmentMetadata, right: GarmentMetadata) -> bool:
    fields = {"garment_id", "user_id", "category", "color", "style", "season", "pattern", "sleeve_length", "closure", "image_uri", "attribute_provenance"}
    return left.model_dump(mode="json", include=fields) == right.model_dump(mode="json", include=fields)


class WardrobeService:
    """SQL is durable first; Qdrant is verified second, never an atomic write."""

    def __init__(self, garments: GarmentRepository, vectors: VectorRepository) -> None:
        self.garments = garments
        self.vectors = vectors

    def add_analyzed(
        self, principal: AuthenticatedUser, request_id: UUID, metadata: GarmentMetadata, embedding: Sequence[float]
    ) -> WardrobeGarment:
        if not isinstance(principal, AuthenticatedUser) or metadata.user_id != principal.user_id:
            raise PermissionError("authenticated garment owner is required")
        vector = validated_vector(embedding)
        digest = _digest(vector)
        row = self.garments.get_by_request(principal, request_id)
        if row is not None and row.deleted_at is not None:
            row = self.garments.restore_deleted_garment(principal, request_id, metadata, digest)
        if row is None:
            try:
                row = self.garments.create_garment(principal, request_id, metadata, digest)
            except GarmentConflict:
                row = self.garments.get_by_request(principal, request_id)
                if row is None:
                    raise
        if row.garment_id != metadata.garment_id or row.embedding_sha256 != digest or not _same_metadata(_metadata(row), metadata):
            raise GarmentConflict(
                f"active garment already exists ({row.garment_id}); confirmed attributes differ"
            )
        if row.indexing_status == IndexingStatus.INDEXED.value and self._verified(principal, row, vector):
            return _snapshot(row)
        if row.indexing_status != IndexingStatus.PENDING.value:
            self.garments.update_indexing_status(principal, row.garment_id, IndexingStatus.PENDING)
        return self._index(principal, row, vector)

    def retry_indexing(self, principal: AuthenticatedUser, garment_id: UUID, embedding: Sequence[float]) -> WardrobeGarment:
        row = self.garments.get_garment(principal, garment_id)
        if row is None:
            raise GarmentNotFound("garment not found")
        vector = validated_vector(embedding)
        if _digest(vector) != row.embedding_sha256:
            raise GarmentConflict("retry embedding differs from original garment vector")
        if row.indexing_status == IndexingStatus.INDEXED.value and self._verified(principal, row, vector):
            return _snapshot(row)
        self.garments.update_indexing_status(principal, garment_id, IndexingStatus.PENDING)
        return self._index(principal, row, vector)

    def _verified(self, principal: AuthenticatedUser, row: Garment, vector: list[float]) -> bool:
        try:
            stored = self.vectors.get_garment_vector(principal, row.garment_id)
        except Exception:
            return False
        return (
            stored is not None and _same_metadata(stored[0], _metadata(row))
            and len(stored[1]) == len(vector)
            and all(abs(a - b) <= 1e-5 for a, b in zip(stored[1], vector))
        )

    def _index(self, principal: AuthenticatedUser, row: Garment, vector: list[float]) -> WardrobeGarment:
        try:
            self.vectors.index_garment(principal, _metadata(row), vector)
            if not self._verified(principal, row, vector):
                raise RuntimeError("Qdrant point could not be verified")
        except Exception as error:
            updated = self.garments.update_indexing_status(
                principal, row.garment_id, IndexingStatus.FAILED,
                f"{type(error).__name__}: {str(error)[:450]}",
            )
            return _snapshot(updated)
        updated = self.garments.update_indexing_status(principal, row.garment_id, IndexingStatus.INDEXED)
        return _snapshot(updated)

    def get_garment(self, principal: AuthenticatedUser, garment_id: UUID) -> WardrobeGarment | None:
        row = self.garments.get_garment(principal, garment_id)
        return _snapshot(row) if row is not None else None

    def list_garments(
        self, principal: AuthenticatedUser, *, offset: int = 0, limit: int = 20,
        category: str | None = None, color: str | None = None, season: str | None = None,
    ) -> list[WardrobeGarment]:
        return [_snapshot(row) for row in self.garments.list_garments(
            principal, offset=offset, limit=limit, category=category, color=color, season=season,
        )]

    def list_active_for_insights(self, principal: AuthenticatedUser) -> list[WardrobeGarment]:
        """Use the same SQL visibility policy as the public wardrobe list."""
        return [_snapshot(row) for row in self.garments.list_active_for_insights(principal)]

    def update_metadata(self, principal: AuthenticatedUser, garment_id: UUID, metadata: GarmentMetadata,
                        *, expected_updated_at: datetime | None = None) -> WardrobeGarment:
        row = (self.garments.update_garment(principal, garment_id, metadata)
               if expected_updated_at is None else
               self.garments.update_garment(principal, garment_id, metadata, expected_updated_at=expected_updated_at))
        try:
            if not self.vectors.sync_garment_metadata(principal, _metadata(row)):
                raise RuntimeError("Qdrant metadata update could not be verified")
        except Exception as error:
            updated = self.garments.update_indexing_status(
                principal, garment_id, IndexingStatus.FAILED,
                f"{type(error).__name__}: {str(error)[:450]}",
            )
            return _snapshot(updated)
        updated = self.garments.update_indexing_status(principal, garment_id, IndexingStatus.INDEXED)
        return _snapshot(updated)
