"""Business-facing BO1 vector interface, independent of Qdrant client types."""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
from typing import Protocol, Sequence
from uuid import UUID

from ai.bo1_aya.bo1_aya_contracts import GarmentMetadata, SimilaritySearchResult
from ai.bo1_aya.bo1_aya_qdrant_service import BO1QdrantService, validated_vector
from ai.bo1_aya.bo1_aya_visual_analyzer import BO1VisualAnalyzer


@dataclass(frozen=True)
class AuthenticatedUser:
    """Identity supplied by a trusted authentication layer, never by request body."""

    user_id: UUID

    def __post_init__(self) -> None:
        if not isinstance(self.user_id, UUID):
            raise TypeError("authenticated user_id must be a UUID")


class VectorRepository(Protocol):
    def index_garment(self, principal: AuthenticatedUser, garment: GarmentMetadata, embedding: Sequence[float]) -> None: ...

    def search_similar(self, principal: AuthenticatedUser, embedding: Sequence[float], limit: int = 10) -> list[SimilaritySearchResult]: ...

    def delete_garment_vector(self, principal: AuthenticatedUser, garment_id: UUID) -> None: ...

    def get_garment_vector(self, principal: AuthenticatedUser, garment_id: UUID) -> tuple[GarmentMetadata, list[float]] | None: ...

    def sync_garment_metadata(self, principal: AuthenticatedUser, garment: GarmentMetadata) -> bool: ...


class BO1VectorRepository:
    """Adapter for a trusted principal and BO1 vector service."""

    def __init__(self, service: BO1QdrantService) -> None:
        self._service = service

    def index_garment(self, principal: AuthenticatedUser, garment: GarmentMetadata, embedding: Sequence[float]) -> None:
        self._require_principal(principal)
        self._service.index(principal.user_id, garment, embedding)

    def search_similar(self, principal: AuthenticatedUser, embedding: Sequence[float], limit: int = 10) -> list[SimilaritySearchResult]:
        self._require_principal(principal)
        return self._service.search(principal.user_id, embedding, limit)

    def delete_garment_vector(self, principal: AuthenticatedUser, garment_id: UUID) -> None:
        self._require_principal(principal)
        self._service.delete(principal.user_id, garment_id)

    def get_garment_vector(self, principal: AuthenticatedUser, garment_id: UUID) -> tuple[GarmentMetadata, list[float]] | None:
        self._require_principal(principal)
        return self._service.get(principal.user_id, garment_id)

    def sync_garment_metadata(self, principal: AuthenticatedUser, garment: GarmentMetadata) -> bool:
        self._require_principal(principal)
        return self._service.update_metadata(principal.user_id, garment)

    @staticmethod
    def _require_principal(principal: AuthenticatedUser) -> None:
        if not isinstance(principal, AuthenticatedUser):
            raise TypeError("a trusted AuthenticatedUser principal is required")

    def search_by_image(self, principal: AuthenticatedUser, image_path: str | Path, limit: int = 10) -> list[SimilaritySearchResult]:
        analysis = BO1VisualAnalyzer().analyze(image_path)
        return self.search_similar(principal, analysis.embedding, limit)

    def search_by_text(self, principal: AuthenticatedUser, description: str, limit: int = 10) -> list[SimilaritySearchResult]:
        return self.search_similar(principal, encode_text_query(description), limit)


def encode_text_query(description: str) -> list[float]:
    """Encode free text with the same shared projected CLIP model as BO1 images."""
    if not description.strip() or len(description) > 1000:
        raise ValueError("description must contain 1 to 1000 non-whitespace characters")
    import torch
    from ai.vision.clip_model import get_clip_model, get_clip_processor, get_device

    inputs = get_clip_processor()(text=[description], padding=True, truncation=True, return_tensors="pt")
    inputs = {name: value.to(get_device()) for name, value in inputs.items()}
    with torch.inference_mode():
        features = get_clip_model().get_text_features(**inputs)
        if hasattr(features, "pooler_output"):
            features = features.pooler_output  # Transformers 5 projected output.
        rows = features.detach().cpu().tolist()
    if len(rows) != 1:
        raise ValueError("CLIP returned an unexpected number of text vectors")
    return validated_vector(rows[0])
