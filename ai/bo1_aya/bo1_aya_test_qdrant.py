"""BO1 vector tests; Qdrant Local tests skip only when qdrant-client is absent."""

from math import inf, nan
from pathlib import Path
from uuid import uuid4

import pytest

from ai.bo1_aya.bo1_aya_config import BO1Settings, BO1_COLLECTION_NAME
from ai.bo1_aya.bo1_aya_contracts import GarmentMetadata
from ai.bo1_aya.bo1_aya_qdrant_service import BO1QdrantService, validated_vector
from ai.bo1_aya.bo1_aya_vector_repository import AuthenticatedUser, BO1VectorRepository, VectorRepository


def vector(index: int = 0) -> list[float]:
    values = [0.0] * 512
    values[index] = 1.0
    return values


@pytest.mark.parametrize("bad", [[1.0], [0.0] * 512, [nan] + [0.0] * 511, [inf] + [0.0] * 511])
def test_invalid_vectors(bad: list[float]) -> None:
    with pytest.raises(ValueError):
        validated_vector(bad)


def test_collection_name_is_fixed() -> None:
    from pydantic import ValidationError

    with pytest.raises(ValidationError):
        BO1Settings(collection_name="another_collection")


def test_repository_requires_typed_trusted_principal() -> None:
    with pytest.raises(TypeError):
        AuthenticatedUser("untrusted")  # type: ignore[arg-type]
    repo = BO1VectorRepository(BO1QdrantService())
    with pytest.raises(TypeError):
        repo.search_similar(uuid4(), vector())  # type: ignore[arg-type]


def test_default_local_storage_is_bo1_owned_and_ignored() -> None:
    settings = BO1Settings()
    assert settings.qdrant_local_path.name == "bo1_aya_qdrant_data"
    assert settings.qdrant_local_path.is_relative_to(Path(__file__).resolve().parent)


@pytest.fixture
def service(tmp_path, monkeypatch):
    pytest.importorskip("qdrant_client")
    monkeypatch.setenv("BO1_QDRANT_MODE", "local")
    # Production path policy forbids locations outside BO1; tests substitute
    # a private temporary database after validating the production settings.
    settings = BO1Settings()
    object.__setattr__(settings, "qdrant_local_path", tmp_path / "bo1_aya_qdrant_data")
    with BO1QdrantService(settings) as opened:
        yield opened


def test_local_collection_shape_and_no_docker(service) -> None:
    from qdrant_client import models

    assert service.client.collection_exists(BO1_COLLECTION_NAME)
    params = service.client.get_collection(BO1_COLLECTION_NAME).config.params.vectors
    assert params.size == 512
    assert params.distance == models.Distance.COSINE


def test_index_upsert_search_filter_and_isolation(service, monkeypatch) -> None:
    first, second = AuthenticatedUser(uuid4()), AuthenticatedUser(uuid4())
    garment_a = GarmentMetadata(user_id=first.user_id, category="coat", color="blue")
    garment_b = GarmentMetadata(user_id=second.user_id, category="shirt")
    repo: VectorRepository = BO1VectorRepository(service)
    repo.index_garment(first, garment_a, vector())
    repo.index_garment(second, garment_b, vector())
    repo.index_garment(first, garment_a, vector())
    assert service.client.count(BO1_COLLECTION_NAME, exact=True).count == 2
    original = service.client.query_points
    filters = []

    def captured(*args, **kwargs):
        filters.append(kwargs.get("query_filter"))
        return original(*args, **kwargs)

    monkeypatch.setattr(service.client, "query_points", captured)
    hits = repo.search_similar(first, vector(), limit=1)
    assert [hit.garment_id for hit in hits] == [garment_a.garment_id]
    assert hits[0].metadata.color == "blue"
    assert filters[0].must[0].key == "user_id"
    assert filters[0].must[0].match.value == str(first.user_id)
    assert [hit.garment_id for hit in repo.search_similar(second, vector())] == [garment_b.garment_id]
    with pytest.raises(PermissionError):
        repo.index_garment(second, garment_a, vector())
    with pytest.raises(ValueError):
        repo.search_similar(first, vector(), limit=101)
    repo.delete_garment_vector(second, garment_a.garment_id)
    assert len(repo.search_similar(first, vector())) == 1
    repo.delete_garment_vector(first, garment_a.garment_id)
    assert repo.search_similar(first, vector()) == []
    assert len(repo.search_similar(second, vector())) == 1


@pytest.mark.parametrize(("size", "distance_name"), [(384, "COSINE"), (512, "DOT")])
def test_incompatible_collection_is_not_recreated(tmp_path, size: int, distance_name: str) -> None:
    qdrant = pytest.importorskip("qdrant_client")
    from qdrant_client import models

    path = tmp_path / "bo1_aya_qdrant_data"
    client = qdrant.QdrantClient(path=str(path))
    client.create_collection(BO1_COLLECTION_NAME, vectors_config=models.VectorParams(size=size, distance=getattr(models.Distance, distance_name)))
    client.close()
    settings = BO1Settings()
    object.__setattr__(settings, "qdrant_local_path", path)
    with pytest.raises(ValueError, match="incompatible"):
        BO1QdrantService(settings).open()
    client = qdrant.QdrantClient(path=str(path))
    params = client.get_collection(BO1_COLLECTION_NAME).config.params.vectors
    assert params.size == size
    assert params.distance == getattr(models.Distance, distance_name)
    client.close()
