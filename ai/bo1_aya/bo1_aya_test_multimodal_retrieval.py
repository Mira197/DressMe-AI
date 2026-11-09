"""Fast unit/Local tests and opt-in real CLIP + Qdrant retrieval test."""

from math import isclose
import os
from pathlib import Path
from uuid import uuid4

import pytest

from ai.bo1_aya.bo1_aya_config import BO1_LOCAL_PATH
from ai.bo1_aya.bo1_aya_contracts import GarmentMetadata
from ai.bo1_aya.bo1_aya_dataset_loader import DATASET_REVISION, DatasetRecord, DatasetSample
from ai.bo1_aya.bo1_aya_multimodal_indexer import ExperimentalCatalog, index_sample, open_experimental_catalog, source_garment_id
from ai.bo1_aya.bo1_aya_multimodal_search import search_experimental_image, search_experimental_text, search_image, search_text
from ai.bo1_aya.bo1_aya_retrieval_evaluation import calculate_retrieval_metrics, load_cached_100, run_retrieval_evaluation
from ai.bo1_aya.bo1_aya_vector_repository import AuthenticatedUser, BO1VectorRepository


def _vector() -> list[float]:
    return [1.0] + [0.0] * 511


class FakeAnalyzer:
    def analyze(self, path: Path):
        if str(path).endswith("bad"):
            raise ValueError("invalid image")
        return type("Analysis", (), {"embedding": _vector()})()


class InvalidDimensionAnalyzer:
    def analyze(self, path: Path):
        return type("Analysis", (), {"embedding": [1.0] * 511})()


def _sample() -> DatasetSample:
    records = (
        DatasetRecord(1, 101, "Tshirts", "t_shirt", "Apparel", None),
        DatasetRecord(2, 102, "Tshirts", "t_shirt", "Apparel", None),
        DatasetRecord(3, 103, "Shirts", "shirt", "Apparel", None),
    )
    return DatasetSample(records, 3, {}, 1, DATASET_REVISION)


def test_metrics_precision_recall_mrr_and_empty() -> None:
    a, b, c = uuid4(), uuid4(), uuid4()
    result = calculate_retrieval_metrics([([b, a, c], {a, c}, 0.2)], top_k=3)
    assert result.queries == 1
    assert isclose(result.precision_at_k, 2 / 3)
    assert result.recall_at_k == 1
    assert result.mrr_at_k == 0.5
    assert result.mean_latency_seconds == 0.2
    assert calculate_retrieval_metrics([], top_k=5).queries == 0
    with pytest.raises(ValueError):
        calculate_retrieval_metrics([([a], set(), 0.1)], top_k=1)


def test_source_id_is_stable_and_revision_sensitive() -> None:
    record = _sample().records[0]
    assert source_garment_id(record, DATASET_REVISION) == source_garment_id(record, DATASET_REVISION)
    assert source_garment_id(record, DATASET_REVISION) != source_garment_id(record, "other")


def test_indexer_rejects_invalid_embedding_without_stopping() -> None:
    pytest.importorskip("qdrant_client")
    with open_experimental_catalog() as catalog:
        outcome = index_sample(_sample(), catalog, image_provider=lambda _: Path("good"), analyzer=InvalidDimensionAnalyzer())
        assert outcome.indexed_count == 0
        assert len(outcome.rejected) == 3
        assert catalog.service.client.count(catalog.service.settings.collection_name, exact=True).count == 0


def test_experiment_isolation_indexing_idempotence_and_search(monkeypatch) -> None:
    pytest.importorskip("qdrant_client")
    with open_experimental_catalog() as catalog:
        assert catalog.service.settings.qdrant_local_path != BO1_LOCAL_PATH
        assert catalog.service.settings.qdrant_local_path.name == "bo1_aya_qdrant_data"
        sample = _sample()
        provider = lambda record: Path("bad" if record.row_idx == 3 else "good")
        first = index_sample(sample, catalog, image_provider=provider, analyzer=FakeAnalyzer())
        second = index_sample(sample, catalog, image_provider=provider, analyzer=FakeAnalyzer())
        assert first.indexed_count == second.indexed_count == 2
        assert len(first.rejected) == 1
        assert catalog.service.client.count(catalog.service.settings.collection_name, exact=True).count == 2
        hits = search_experimental_image(catalog, "good", top_k=2, analyzer=FakeAnalyzer())
        assert len(hits) == 2
        assert {hit.source.product_id for hit in hits} == {101, 102}
        assert all(-1 <= hit.result.score <= 1 for hit in hits)
        excluded = search_experimental_image(catalog, "good", top_k=2, exclude_garment_id=hits[0].result.garment_id, analyzer=FakeAnalyzer())
        assert hits[0].result.garment_id not in {hit.result.garment_id for hit in excluded}
        monkeypatch.setattr("ai.bo1_aya.bo1_aya_multimodal_search.encode_text_query", lambda _: _vector())
        assert len(search_experimental_text(catalog, "t-shirt", top_k=2)) == 2
        other = AuthenticatedUser(uuid4())
        other_garment = GarmentMetadata(user_id=other.user_id, category="shirt")
        catalog.repository.index_garment(other, other_garment, _vector())
        assert len(search_image(catalog.repository, other, "good", top_k=2, analyzer=FakeAnalyzer())) == 1
        assert len(search_text(catalog.repository, other, "shirt", top_k=2)) == 1
        assert all(hit.result.user_id == catalog.principal.user_id for hit in search_experimental_text(catalog, "shirt"))
        with pytest.raises(ValueError):
            search_experimental_image(catalog, "good", top_k=100, analyzer=FakeAnalyzer())
        with pytest.raises(ValueError):
            search_experimental_text(catalog, " ")


def test_real_clip_qdrant_smoke() -> None:
    if os.environ.get("BO1_RUN_RETRIEVAL_INTEGRATION") != "1":
        pytest.skip("opt in with BO1_RUN_RETRIEVAL_INTEGRATION=1")
    pytest.importorskip("qdrant_client")
    outcome = run_retrieval_evaluation(load_cached_100(), catalogue_size=8, query_count=2, top_k=3)
    assert outcome.indexed == 8
    assert outcome.rejected == 0
    assert outcome.image.queries == outcome.text.queries == 2
    assert not outcome.failed_queries
