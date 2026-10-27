"""Index a labelled dataset sample into a short-lived, isolated BO1 Local DB."""

from __future__ import annotations

from contextlib import contextmanager
from dataclasses import dataclass
from pathlib import Path
from tempfile import TemporaryDirectory
from time import perf_counter
from typing import Callable, Iterator
from uuid import UUID, uuid5

from ai.bo1_aya.bo1_aya_config import BO1Settings
from ai.bo1_aya.bo1_aya_contracts import GarmentMetadata
from ai.bo1_aya.bo1_aya_dataset_loader import DatasetRecord, DatasetSample, PRIVATE_CACHE, cached_image_for_record
from ai.bo1_aya.bo1_aya_qdrant_service import BO1QdrantService, validated_vector
from ai.bo1_aya.bo1_aya_vector_repository import AuthenticatedUser, BO1VectorRepository
from ai.bo1_aya.bo1_aya_visual_analyzer import BO1VisualAnalyzer


EXPERIMENT_USER_ID = UUID("e79b372e-cb55-4a38-a803-6572f37af93b")
ImageProvider = Callable[[DatasetRecord], Path]


@dataclass(frozen=True)
class IndexedItem:
    garment_id: UUID
    row_idx: int
    product_id: int
    original_article_type: str
    bo1_category: str


@dataclass(frozen=True)
class IndexingOutcome:
    items: tuple[IndexedItem, ...]
    rejected: tuple[tuple[int, str], ...]
    elapsed_seconds: float

    @property
    def indexed_count(self) -> int:
        return len(self.items)


class ExperimentalCatalog:
    """Owns only a temporary Local collection; never accepts a production DB."""

    def __init__(self, service: BO1QdrantService) -> None:
        if service.settings.qdrant_mode != "local":
            raise ValueError("experimental catalog requires Qdrant Local")
        if not getattr(service, "_bo1_experimental", False):
            raise ValueError("experimental catalog requires an isolated temporary service")
        self.service = service
        self.repository = BO1VectorRepository(service)
        self.principal = AuthenticatedUser(EXPERIMENT_USER_ID)
        self.source_by_garment: dict[UUID, IndexedItem] = {}


@contextmanager
def open_experimental_catalog() -> Iterator[ExperimentalCatalog]:
    """Create, close and remove a separate ignored Qdrant Local database."""
    PRIVATE_CACHE.mkdir(parents=True, exist_ok=True)
    with TemporaryDirectory(prefix="bo1_aya_retrieval_", dir=PRIVATE_CACHE) as temporary:
        settings = BO1Settings.model_validate({
            "BO1_QDRANT_MODE": "local",
            "BO1_QDRANT_LOCAL_PATH": Path(temporary) / "bo1_aya_qdrant_data",
        })
        service = BO1QdrantService(settings)
        service._bo1_experimental = True
        with service:
            yield ExperimentalCatalog(service)


def source_garment_id(record: DatasetRecord, revision: str) -> UUID:
    """Stable within the pinned dataset revision, independent of index order."""
    return uuid5(EXPERIMENT_USER_ID, f"{revision}:{record.row_idx}:{record.product_id}")


def index_sample(
    sample: DatasetSample,
    catalog: ExperimentalCatalog,
    *,
    image_provider: ImageProvider = cached_image_for_record,
    analyzer: BO1VisualAnalyzer | None = None,
) -> IndexingOutcome:
    if not sample.records:
        raise ValueError("sample must not be empty")
    vision = analyzer if analyzer is not None else BO1VisualAnalyzer()
    started = perf_counter()
    items: list[IndexedItem] = []
    rejected: list[tuple[int, str]] = []
    for record in sample.records:
        try:
            path = image_provider(record)
            analysis = vision.analyze(path)  # Performs real image validation and CLIP inference.
            vector = validated_vector(analysis.embedding)
            garment_id = source_garment_id(record, sample.revision)
            garment = GarmentMetadata(
                garment_id=garment_id,
                user_id=catalog.principal.user_id,
                category=record.bo1_category,
                image_uri=record.image_url,
            )
            catalog.repository.index_garment(catalog.principal, garment, vector)
            item = IndexedItem(garment_id, record.row_idx, record.product_id, record.original_article_type, record.bo1_category)
            catalog.source_by_garment[garment_id] = item
            items.append(item)
        except Exception as error:
            rejected.append((record.row_idx, f"{type(error).__name__}: {str(error)[:200]}"))
    return IndexingOutcome(tuple(items), tuple(rejected), perf_counter() - started)
