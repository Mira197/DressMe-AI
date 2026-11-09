"""Synthetic Parquet/image fixtures only, confined to BO4 with guaranteed cleanup."""

import hashlib
import io
import json
from pathlib import Path
import shutil
from uuid import uuid4

from PIL import Image
import pyarrow as pa
import pyarrow.parquet as pq
import pytest

from ai.agents.bo4_farah_smart_shopping.data.bo4_farah_dataset_validator import BO4_ROOT
from ai.agents.bo4_farah_smart_shopping.data.bo4_farah_polyvore_parquet_inspector import (
    extract_micro_sample, inspect_parquet,
)


@pytest.fixture
def local_fixture():
    root = BO4_ROOT / ("bo4_farah_test_" + uuid4().hex)
    root.mkdir()
    try:
        yield root
    finally:
        assert root.parent.resolve() == BO4_ROOT and root.name.startswith("bo4_farah_test_")
        shutil.rmtree(root)


def image_bytes():
    stream = io.BytesIO()
    Image.new("RGB", (2, 2), (1, 2, 3)).save(stream, format="PNG")
    return stream.getvalue()


def write_parquet(root, rows):
    path = root / "bo4_farah_synthetic.parquet"
    pq.write_table(pa.Table.from_pylist(rows), path)
    return path


def test_absent_and_invalid(local_fixture):
    assert inspect_parquet(local_fixture / "bo4_farah_absent.parquet")["status"] == "parquet_absent"
    invalid = local_fixture / "bo4_farah_invalid.parquet"
    invalid.write_bytes(b"Explicitly synthetic invalid Parquet")
    assert inspect_parquet(invalid)["status"] == "parquet_unreadable"


def test_without_image_no_extraction(local_fixture):
    path = write_parquet(local_fixture, [{"item_id": "synthetic-a"}])
    report = inspect_parquet(path)
    assert report["rows"] == 1 and report["readable_images"] == 0
    target = local_fixture / "bo4_farah_sample"
    assert extract_micro_sample(path, target)["extracted"] == 0
    assert not target.exists()


def test_minimal_structure_and_invalid_embedded_image(local_fixture):
    path = write_parquet(local_fixture, [{"item_id": "synthetic-a", "image": {"bytes": b"invalid", "path": None}},
                                       {"item_id": "synthetic-b", "image": {"bytes": None, "path": "https://example.invalid/image"}}])
    report = inspect_parquet(path)
    assert report["image_errors"] == {"invalid_image_bytes": 1, "missing_embedded_bytes": 1}
    assert extract_micro_sample(path, local_fixture / "bo4_farah_sample")["extracted"] == 0


def test_extraction_and_provenance_index(local_fixture):
    blob = image_bytes()
    path = write_parquet(local_fixture, [{"item_id": "synthetic-a", "image": {"bytes": blob, "path": "untrusted"}},
                                       {"item_id": "synthetic-a", "image": {"bytes": blob, "path": None}},
                                       {"item_id": "synthetic-b", "image": {"bytes": blob, "path": None}}])
    before = path.read_bytes()
    report = inspect_parquet(path)
    assert report["readable_images"] == 3 and report["duplicate_item_id_occurrences"] == 1
    output = local_fixture / "bo4_farah_sample"
    assert extract_micro_sample(path, output, limit=2)["extracted"] == 2
    index = json.loads((output / "bo4_farah_sample_index.json").read_text())
    assert index["source_sha256"] == hashlib.sha256(before).hexdigest()
    assert [row["parquet_row"] for row in index["examples"]] == [0, 2]
    assert [row["item_id"] for row in index["examples"]] == ["synthetic-a", "synthetic-b"]
    for row in index["examples"]:
        image = output / row["local_filename"]
        assert image.name.startswith("bo4_farah_")
        assert hashlib.sha256(image.read_bytes()).hexdigest() == row["image_sha256"]
    assert path.read_bytes() == before
    with pytest.raises(ValueError):
        extract_micro_sample(path, output)


@pytest.mark.parametrize("limit", [0, 11, True, 1.5])
def test_extraction_limit(local_fixture, limit):
    path = write_parquet(local_fixture, [{"item_id": "synthetic-a"}])
    with pytest.raises(ValueError):
        extract_micro_sample(path, local_fixture / "bo4_farah_sample", limit=limit)


def test_scope_and_output_prefix(local_fixture):
    with pytest.raises(ValueError):
        inspect_parquet(BO4_ROOT.parent / "bo4_farah_outside.parquet")
    path = write_parquet(local_fixture, [{"item_id": "synthetic-a"}])
    with pytest.raises(ValueError):
        extract_micro_sample(path, local_fixture / "generic_sample")


def test_historical_joins_are_measured(local_fixture):
    path = write_parquet(local_fixture, [{"item_id": "synthetic-a", "image": {"bytes": image_bytes(), "path": None}}])
    (local_fixture / "bo4_farah_valid.json").write_text(json.dumps([
        {"set_id": "synthetic-set", "items": [{"item_id": "synthetic-a", "index": 1}]}]))
    (local_fixture / "bo4_farah_fill_in_blank_valid.json").write_text(json.dumps([
        {"question": ["synthetic-set_1"], "answers": ["synthetic-missing_1"]}]))
    (local_fixture / "bo4_farah_polyvore_item_metadata.json").write_text(json.dumps({"synthetic-a": {}}))
    report = inspect_parquet(path)
    assert report["historical_links"]["validation"]["matched_items"] == 1
    assert report["historical_links"]["fitb"]["unresolved_references"] == 1
    assert report["historical_links"]["metadata"]["missing_metadata"] == 0


def test_no_network_or_clip(local_fixture, monkeypatch):
    import socket
    import builtins
    path = write_parquet(local_fixture, [{"item_id": "synthetic-a", "image": {"bytes": image_bytes(), "path": None}}])
    def blocked(*args, **kwargs):
        raise AssertionError("Forbidden external access")
    monkeypatch.setattr(socket, "create_connection", blocked)
    monkeypatch.setattr(socket, "getaddrinfo", blocked)
    original = builtins.__import__
    def restricted(name, *args, **kwargs):
        if name.startswith(("torch", "transformers", "ai.vision", "ai.rag", "qdrant_client", "backend")):
            blocked()
        return original(name, *args, **kwargs)
    monkeypatch.setattr(builtins, "__import__", restricted)
    assert inspect_parquet(path)["readable_images"] == 1
    assert extract_micro_sample(path, local_fixture / "bo4_farah_sample", limit=1)["extracted"] == 1
