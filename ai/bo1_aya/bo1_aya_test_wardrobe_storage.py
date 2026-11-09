"""Real temporary SQLite + Qdrant Local BO1 storage tests."""

from datetime import datetime, timedelta, timezone
from pathlib import Path
from tempfile import TemporaryDirectory
from uuid import uuid4

import pytest
from sqlalchemy import inspect
from sqlalchemy import select

from ai.bo1_aya.bo1_aya_config import BO1Settings
from ai.bo1_aya.bo1_aya_contracts import GarmentMetadata
from ai.bo1_aya.bo1_aya_database import BO1Database, BO1_ROOT
from ai.bo1_aya.bo1_aya_dataset_loader import PRIVATE_CACHE
from ai.bo1_aya.bo1_aya_garment_repository import DeletionGrant, GarmentConflict, GarmentNotFound, GarmentRepository
from ai.bo1_aya.bo1_aya_models import Garment, IndexingStatus
from ai.bo1_aya.bo1_aya_qdrant_service import BO1QdrantService
from ai.bo1_aya.bo1_aya_vector_repository import AuthenticatedUser, BO1VectorRepository
from ai.bo1_aya.bo1_aya_wardrobe_service import WardrobeService


def _vector() -> list[float]:
    return [1.0] + [0.0] * 511


@pytest.fixture
def storage():
    PRIVATE_CACHE.mkdir(parents=True, exist_ok=True)
    with TemporaryDirectory(prefix="bo1_aya_storage_", dir=PRIVATE_CACHE) as temporary:
        root = Path(temporary)
        settings = BO1Settings.model_validate({
            "BO1_QDRANT_MODE": "local",
            "BO1_QDRANT_LOCAL_PATH": root / "bo1_aya_qdrant_data",
        })
        with BO1Database(root / "bo1_aya_test.sqlite3") as database, BO1QdrantService(settings) as qdrant:
            garments = GarmentRepository(database)
            vectors = BO1VectorRepository(qdrant)
            yield database, qdrant, garments, vectors, WardrobeService(garments, vectors)


def test_schema_and_local_paths(storage) -> None:
    database, qdrant, *_ = storage
    assert database.path.is_relative_to(BO1_ROOT)
    assert database.path.name.startswith("bo1_aya_")
    assert qdrant.settings.qdrant_local_path != BO1_ROOT / ".cache" / "bo1_aya_qdrant_data"
    assert set(inspect(database._engine).get_table_names()) == {"bo1_aya_garments", "bo1_aya_confirmations", "bo1_aya_fashion_reviews"}
    columns = {column["name"] for column in inspect(database._engine).get_columns("bo1_aya_garments")}
    assert "embedding" not in columns
    assert {"user_id", "indexing_status", "indexing_error", "created_at", "updated_at"} <= columns


def test_create_get_user_isolation_and_pagination(storage) -> None:
    _, _, garments, _, service = storage
    alice, bob = AuthenticatedUser(uuid4()), AuthenticatedUser(uuid4())
    first = GarmentMetadata(user_id=alice.user_id, category="coat")
    second = GarmentMetadata(user_id=alice.user_id, category="shirt")
    result = service.add_analyzed(alice, uuid4(), first, _vector())
    service.add_analyzed(alice, uuid4(), second, _vector())
    assert result.indexing_status is IndexingStatus.INDEXED
    assert result.metadata.created_at.utcoffset() == timedelta(0)
    assert service.get_garment(alice, first.garment_id).metadata.garment_id == first.garment_id
    assert service.get_garment(bob, first.garment_id) is None
    assert garments.list_garments(bob, limit=1) == []
    page1 = service.list_garments(alice, offset=0, limit=1)
    page2 = service.list_garments(alice, offset=1, limit=1)
    assert len(page1) == len(page2) == 1
    assert page1[0].metadata.garment_id != page2[0].metadata.garment_id
    with pytest.raises(ValueError):
        service.list_garments(alice, limit=101)
    with pytest.raises(GarmentNotFound):
        service.retry_indexing(alice, uuid4(), _vector())


def test_idempotence_and_replayed_conflict(storage) -> None:
    _, qdrant, _, _, service = storage
    alice = AuthenticatedUser(uuid4())
    garment = GarmentMetadata(user_id=alice.user_id, category="coat")
    request_id = uuid4()
    first = service.add_analyzed(alice, request_id, garment, _vector())
    second = service.add_analyzed(alice, request_id, garment, _vector())
    assert first.metadata.garment_id == second.metadata.garment_id
    assert qdrant.client.count(qdrant.settings.collection_name, exact=True).count == 1
    with pytest.raises(GarmentConflict):
        service.add_analyzed(alice, request_id, garment.model_copy(update={"category": "shirt"}), _vector())
    with pytest.raises(GarmentConflict):
        service.add_analyzed(alice, uuid4(), garment, _vector())


def test_deleted_image_is_restored_for_same_owner_without_duplicate(storage) -> None:
    database, _, garments, vectors, service = storage
    alice, bob = AuthenticatedUser(uuid4()), AuthenticatedUser(uuid4())
    garment = GarmentMetadata(user_id=alice.user_id, category="shirt", color="white")
    request_id = uuid4()
    first = service.add_analyzed(alice, request_id, garment, _vector())
    vectors.delete_garment_vector(alice, garment.garment_id)
    with database.transaction() as session:
        row = session.scalar(select(Garment).where(Garment.garment_id == garment.garment_id))
        row.deleted_at = datetime.now(timezone.utc)
        row.version += 1
        row.deletion_sync_status = "synced"
    assert service.get_garment(alice, garment.garment_id) is None
    assert service.get_garment(bob, garment.garment_id) is None
    restored = service.add_analyzed(alice, request_id, garment, _vector())
    assert restored.metadata.garment_id == first.metadata.garment_id
    assert restored.indexing_status is IndexingStatus.INDEXED
    assert service.get_garment(alice, garment.garment_id) is not None
    assert vectors.get_garment_vector(alice, garment.garment_id) is not None
    listed = garments.list_garments(alice)
    assert len(listed) == 1
    assert listed[0].garment_id == garment.garment_id


def test_deleted_image_restores_when_embedding_digest_changed(storage) -> None:
    database, _, garments, vectors, service = storage
    alice = AuthenticatedUser(uuid4())
    garment = GarmentMetadata(user_id=alice.user_id, category="shirt", color="white")
    request_id = uuid4()
    service.add_analyzed(alice, request_id, garment, _vector())
    vectors.delete_garment_vector(alice, garment.garment_id)
    with database.transaction() as session:
        row = session.scalar(select(Garment).where(Garment.garment_id == garment.garment_id))
        row.deleted_at = datetime.now(timezone.utc)
        row.version += 1
        row.deletion_sync_status = "synced"
    changed_vector = [0.0, 1.0] + [0.0] * 510
    restored = service.add_analyzed(alice, request_id, garment, changed_vector)
    assert restored.indexing_status is IndexingStatus.INDEXED
    assert restored.metadata.garment_id == garment.garment_id
    stored = vectors.get_garment_vector(alice, garment.garment_id)
    assert stored is not None and stored[1] == changed_vector
    assert garments.get_garment(alice, garment.garment_id).deleted_at is None


def test_qdrant_failure_then_retry_and_vector_identity(storage, monkeypatch) -> None:
    _, _, _, vectors, service = storage
    alice = AuthenticatedUser(uuid4())
    garment = GarmentMetadata(user_id=alice.user_id, category="jacket")
    original = vectors.index_garment

    def unavailable(*args):
        raise ConnectionError("temporary vector outage")

    monkeypatch.setattr(vectors, "index_garment", unavailable)
    failed = service.add_analyzed(alice, uuid4(), garment, _vector())
    assert failed.indexing_status is IndexingStatus.FAILED
    assert "temporary vector outage" in failed.indexing_error
    assert service.get_garment(alice, garment.garment_id).indexing_status is IndexingStatus.FAILED
    monkeypatch.setattr(vectors, "index_garment", original)
    repaired = service.retry_indexing(alice, garment.garment_id, _vector())
    assert repaired.indexing_status is IndexingStatus.INDEXED
    stored = vectors.get_garment_vector(alice, garment.garment_id)
    assert stored is not None and stored[0].garment_id == repaired.metadata.garment_id
    assert len(stored[1]) == 512
    with pytest.raises(GarmentConflict):
        service.retry_indexing(alice, garment.garment_id, [0.0, 1.0] + [0.0] * 510)


def test_metadata_sync_and_missing_vector_is_failed(storage) -> None:
    _, _, _, vectors, service = storage
    alice = AuthenticatedUser(uuid4())
    garment = GarmentMetadata(user_id=alice.user_id, category="coat", color="red")
    service.add_analyzed(alice, uuid4(), garment, _vector())
    changed = garment.model_copy(update={"color": "blue", "style": "casual"})
    updated = service.update_metadata(alice, garment.garment_id, changed)
    assert updated.indexing_status is IndexingStatus.INDEXED
    assert updated.metadata.color == "blue"
    assert vectors.get_garment_vector(alice, garment.garment_id)[0].color == "blue"
    vectors.delete_garment_vector(alice, garment.garment_id)
    failed = service.update_metadata(alice, garment.garment_id, changed.model_copy(update={"color": "green"}))
    assert failed.indexing_status is IndexingStatus.FAILED
    assert service.get_garment(alice, garment.garment_id).metadata.color == "green"
    assert service.retry_indexing(alice, garment.garment_id, _vector()).indexing_status is IndexingStatus.INDEXED


def test_delete_record_requires_matching_explicit_grant(storage) -> None:
    database, _, garments, _, service = storage
    alice, bob = AuthenticatedUser(uuid4()), AuthenticatedUser(uuid4())
    garment = GarmentMetadata(user_id=alice.user_id, category="shirt")
    service.add_analyzed(alice, uuid4(), garment, _vector())
    grant = DeletionGrant(alice.user_id, garment.garment_id, datetime.now(timezone.utc))
    with pytest.raises(PermissionError):
        garments.delete_garment_record(alice, garment.garment_id, grant=grant)
    authorized = GarmentRepository(database, authorizer=lambda principal, garment_id, challenge: True)
    with pytest.raises(PermissionError):
        authorized.delete_garment_record(bob, garment.garment_id, grant=grant)
    with pytest.raises(PermissionError):
        authorized.delete_garment_record(alice, garment.garment_id, grant=DeletionGrant(bob.user_id, garment.garment_id, grant.confirmed_at))
    authorized.delete_garment_record(alice, garment.garment_id, grant=grant)
    assert service.get_garment(alice, garment.garment_id) is None


def test_no_connection_on_construction_and_path_restriction() -> None:
    database = BO1Database()
    assert database._engine is None
    with pytest.raises(RuntimeError):
        with database.transaction():
            pass
    with pytest.raises(ValueError):
        BO1Database(Path.cwd() / "other.sqlite3")
