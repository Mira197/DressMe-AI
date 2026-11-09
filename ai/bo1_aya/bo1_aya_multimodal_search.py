"""Image/text retrieval over projected BO1 CLIP vectors."""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
from uuid import UUID

from ai.bo1_aya.bo1_aya_contracts import SimilaritySearchResult
from ai.bo1_aya.bo1_aya_multimodal_indexer import ExperimentalCatalog, IndexedItem
from ai.bo1_aya.bo1_aya_vector_repository import AuthenticatedUser, BO1VectorRepository, encode_text_query
from ai.bo1_aya.bo1_aya_visual_analyzer import BO1VisualAnalyzer


def _limit(top_k: int) -> None:
    if type(top_k) is not int or not 1 <= top_k <= 99:
        raise ValueError("top_k must be an integer between 1 and 99")


def _search_vector(
    repository: BO1VectorRepository,
    principal: AuthenticatedUser,
    vector: list[float],
    top_k: int,
    exclude_garment_id: UUID | None,
) -> list[SimilaritySearchResult]:
    _limit(top_k)
    hits = repository.search_similar(principal, vector, top_k + int(exclude_garment_id is not None))
    return [hit for hit in hits if hit.garment_id != exclude_garment_id][:top_k]


def search_image(
    repository: BO1VectorRepository,
    principal: AuthenticatedUser,
    image_path: str | Path,
    *,
    top_k: int = 5,
    exclude_garment_id: UUID | None = None,
    analyzer: BO1VisualAnalyzer | None = None,
) -> list[SimilaritySearchResult]:
    """Production path: principal must come from trusted authentication."""
    _limit(top_k)
    vision = analyzer if analyzer is not None else BO1VisualAnalyzer()
    vector = vision.analyze(image_path).embedding
    return _search_vector(repository, principal, vector, top_k, exclude_garment_id)


def search_text(
    repository: BO1VectorRepository,
    principal: AuthenticatedUser,
    description: str,
    *,
    top_k: int = 5,
) -> list[SimilaritySearchResult]:
    """Production path: use the shared CLIP projected text embedding."""
    _limit(top_k)
    if not description.strip() or len(description) > 1000:
        raise ValueError("description must contain 1 to 1000 non-whitespace characters")
    return _search_vector(repository, principal, encode_text_query(description), top_k, None)


@dataclass(frozen=True)
class ExperimentalHit:
    result: SimilaritySearchResult
    source: IndexedItem


def _experimental_hits(catalog: ExperimentalCatalog, results: list[SimilaritySearchResult]) -> list[ExperimentalHit]:
    return [ExperimentalHit(result, catalog.source_by_garment[result.garment_id]) for result in results]


def search_experimental_image(
    catalog: ExperimentalCatalog,
    image_path: str | Path,
    *,
    top_k: int = 5,
    exclude_garment_id: UUID | None = None,
    analyzer: BO1VisualAnalyzer | None = None,
) -> list[ExperimentalHit]:
    results = search_image(
        catalog.repository, catalog.principal, image_path,
        top_k=top_k, exclude_garment_id=exclude_garment_id, analyzer=analyzer,
    )
    return _experimental_hits(catalog, results)


def search_experimental_text(catalog: ExperimentalCatalog, description: str, *, top_k: int = 5) -> list[ExperimentalHit]:
    return _experimental_hits(catalog, search_text(catalog.repository, catalog.principal, description, top_k=top_k))
