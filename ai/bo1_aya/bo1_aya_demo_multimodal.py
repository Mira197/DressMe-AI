"""Isolated, human-reviewed image workflow for the BO1 demo CLI."""

from __future__ import annotations

from ai.bo1_aya.bo1_aya_seasons import SEASON_VALUES

from dataclasses import dataclass
from hashlib import sha256
from pathlib import Path
from uuid import UUID, uuid5

from ai.bo1_aya.bo1_aya_contracts import AttributeProvenance, GarmentMetadata, SimilaritySearchResult
from ai.bo1_aya.bo1_aya_duplicate_radar import BO1DuplicateRadar
from ai.bo1_aya.bo1_aya_tool_contracts import DuplicateCandidate
from ai.bo1_aya.bo1_aya_garment_repository import GarmentRepository
from ai.bo1_aya.bo1_aya_models import IndexingStatus
from ai.bo1_aya.bo1_aya_multimodal_search import search_image, search_text
from ai.bo1_aya.bo1_aya_vector_repository import AuthenticatedUser, BO1VectorRepository
from ai.bo1_aya.bo1_aya_visual_analyzer import BO1VisualAnalysis, BO1VisualAnalyzer
from ai.bo1_aya.bo1_aya_wardrobe_service import WardrobeGarment, WardrobeService


class DuplicateRadarSourceUnavailable(ValueError):
    """The owned garment exists, but cannot be searched by the radar yet."""


class DuplicateRadarBackendUnavailable(RuntimeError):
    """The vector backend could not complete the radar query."""


@dataclass(frozen=True)
class PendingDemoImage:
    path: Path
    sha256_hex: str
    analysis: BO1VisualAnalysis


class BO1DemoMultimodal:
    """Uses only the fixed demo principal, isolated stores and reviewed metadata."""

    def __init__(self, principal: AuthenticatedUser, image_root: Path, garments: GarmentRepository,
                 vectors: BO1VectorRepository, *, analyzer: BO1VisualAnalyzer | None = None) -> None:
        self.principal = principal
        self.image_root = image_root.resolve()
        self.garments = garments
        self.vectors = vectors
        self.wardrobe = WardrobeService(garments, vectors)
        self.analyzer = analyzer if analyzer is not None else BO1VisualAnalyzer()
        self.pending: PendingDemoImage | None = None
        self.duplicate_radar = BO1DuplicateRadar()

    def authorized_image(self, supplied: str) -> Path:
        path = Path(supplied).resolve()
        if not path.is_relative_to(self.image_root) or not path.is_file():
            raise PermissionError("Image must be a local file inside the isolated BO1 demo image directory")
        self.analyzer._validate_image(path)
        return path

    def stage(self, supplied: str) -> PendingDemoImage:
        path = self.authorized_image(supplied)
        analysis = self.analyzer.analyze(path)
        staged = PendingDemoImage(path, sha256(path.read_bytes()).hexdigest(), analysis)
        self.pending = staged
        return staged

    def save(self, category: str, color: str | None = None, style: str | None = None,
             season: str | None = None, pattern: str | None = None,
             sleeve_length: str | None = None, closure: str | None = None) -> WardrobeGarment:
        staged = self.pending
        if staged is None:
            raise ValueError("Run /add-image before /confirm-image")
        path = self.authorized_image(str(staged.path))
        if sha256(path.read_bytes()).hexdigest() != staged.sha256_hex:
            raise ValueError("Image changed after analysis; run /add-image again")
        if season is not None and season not in SEASON_VALUES:
            raise ValueError("season must be a supported BO1 season or season combination, or unknown")
        garment_id = uuid5(self.principal.user_id, f"bo1_aya_image:{staged.sha256_hex}")
        request_id = uuid5(garment_id, "bo1_aya_reviewed_add")
        attributes = {"category": category, "color": color, "style": style, "season": season,
                      "pattern": pattern, "sleeve_length": sleeve_length, "closure": closure}
        provenance = {key: AttributeProvenance.CONFIRMED for key, value in attributes.items() if value is not None}
        metadata = GarmentMetadata(
            garment_id=garment_id, user_id=self.principal.user_id,
            category=category, color=color, style=style, season=season,
            pattern=pattern, sleeve_length=sleeve_length, closure=closure,
            attribute_provenance=provenance,
        )
        item = self.wardrobe.add_analyzed(self.principal, request_id, metadata, staged.analysis.embedding)
        if item.indexing_status is IndexingStatus.INDEXED:
            self.pending = None
        return item

    def _current_hits(self, hits: list[SimilaritySearchResult]) -> list[SimilaritySearchResult]:
        current = []
        for hit in hits:
            item = self.wardrobe.get_garment(self.principal, hit.garment_id)
            if item is not None and item.indexing_status is IndexingStatus.INDEXED:
                current.append(SimilaritySearchResult(
                    garment_id=hit.garment_id, user_id=self.principal.user_id,
                    score=hit.score, metadata=item.metadata,
                ))
        return current

    def duplicate_candidates(
        self, embedding: list[float], attributes: dict[str, str | None] | None = None,
        *, top_k: int = 10,
    ) -> list[DuplicateCandidate]:
        """Return structured, principal-scoped candidates before add confirmation."""
        if not 1 <= top_k <= 100:
            raise ValueError("top_k must be between 1 and 100")
        hits = self.vectors.search_similar(self.principal, embedding, top_k)
        current = self._current_hits(hits)
        return self.duplicate_radar.rank(attributes or {}, set(), current)

    def search_image(self, supplied: str, *, top_k: int = 5) -> list[SimilaritySearchResult]:
        hits = search_image(self.vectors, self.principal, self.authorized_image(supplied),
                            top_k=top_k, analyzer=self.analyzer)
        return self._current_hits(hits)

    def search_text(self, query: str, *, top_k: int = 5) -> list[SimilaritySearchResult]:
        return self._current_hits(search_text(self.vectors, self.principal, query, top_k=top_k))

    def similar(self, garment_id: UUID, *, top_k: int = 5) -> list[SimilaritySearchResult]:
        item = self.wardrobe.get_garment(self.principal, garment_id)
        if item is None or item.indexing_status is not IndexingStatus.INDEXED:
            raise ValueError("Owned indexed garment is required")
        stored = self.vectors.get_garment_vector(self.principal, garment_id)
        if stored is None:
            raise ValueError("Garment vector is missing")
        hits = self.vectors.search_similar(self.principal, stored[1], top_k + 1)
        return [hit for hit in self._current_hits(hits) if hit.garment_id != garment_id][:top_k]

    def duplicates(self, garment_id: UUID, *, top_k: int = 5) -> list[DuplicateCandidate]:
        """Classify stored neighbours using SQL-confirmed attributes and stored CLIP vectors.

        This is read-only. Source ownership/activity is established from SQL first;
        Qdrant is used only for its stored vector and user-filtered neighbours.
        Candidate metadata and provenance are then refreshed from SQL before the
        existing radar classifies them.
        """
        if type(top_k) is not int or not 1 <= top_k <= 20:
            raise ValueError("top_k must be between 1 and 20")
        source = self.wardrobe.get_garment(self.principal, garment_id)
        if source is None:
            # Same result for missing, deleted, and another user's garment.
            raise ValueError("Owned active garment is required")
        if source.indexing_status is not IndexingStatus.INDEXED:
            raise DuplicateRadarSourceUnavailable("Source garment is not indexed")
        try:
            stored = self.vectors.get_garment_vector(self.principal, garment_id)
        except Exception as error:
            raise DuplicateRadarBackendUnavailable("Vector backend is unavailable") from error
        if stored is None:
            raise DuplicateRadarSourceUnavailable("Source embedding is missing")
        try:
            # Query the existing BO1 collection with its repository-enforced owner
            # filter. Pull extra hits so stale/deleted SQL records do not displace
            # every active result from a small requested top_k.
            hits = self.vectors.search_similar(self.principal, stored[1], 100)
        except Exception as error:
            raise DuplicateRadarBackendUnavailable("Vector backend is unavailable") from error
        current = [hit for hit in self._current_hits(hits)
                   if hit.garment_id != garment_id and hit.user_id == self.principal.user_id]
        confirmed = {
            field for field, provenance in source.metadata.attribute_provenance.items()
            if provenance is AttributeProvenance.CONFIRMED
        }
        attributes = {
            field: getattr(source.metadata, field)
            for field in ("category", "color", "style", "pattern", "sleeve_length", "closure")
        }
        return self.duplicate_radar.rank(attributes, confirmed, current)[:top_k]
