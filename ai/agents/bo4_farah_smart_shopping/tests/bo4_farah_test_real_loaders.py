"""Synthetic fixtures only; all files confined to BO4 and removed after testing."""

import gzip
import hashlib
import io
import json
from pathlib import Path
import shutil
import tarfile
from uuid import uuid4

import pytest
from pydantic import ValidationError

from ai.agents.bo4_farah_smart_shopping.data.bo4_farah_dataset_schemas import Provenance
from ai.agents.bo4_farah_smart_shopping.data.bo4_farah_dataset_validator import (
    BO4_ROOT, ValidationPolicy, validate_dataset,
)
from ai.agents.bo4_farah_smart_shopping.data.bo4_farah_polyvore_loader import load_polyvore
from ai.agents.bo4_farah_smart_shopping.data.bo4_farah_abo_inspector import inspect_abo
from ai.agents.bo4_farah_smart_shopping.data.bo4_farah_splits import prepare_splits


@pytest.fixture
def local_fixture():
    root = BO4_ROOT / ("bo4_farah_test_" + uuid4().hex)
    root.mkdir()
    try:
        yield root
    finally:
        assert root.parent.resolve() == BO4_ROOT and root.name.startswith("bo4_farah_test_")
        shutil.rmtree(root)


def create_polyvore(root):
    metadata = {}
    for split in ("train", "valid", "test"):
        first, second, third = "synthetic-" + split + "-a", "synthetic-" + split + "-b", "synthetic-" + split + "-c"
        for identifier in (first, second, third):
            metadata[identifier] = dict(category_id="1", semantic_category="tops", title="synthetic",
                                        description="synthetic", url_name="synthetic", catgeories="", related=[])
        outfits = [dict(set_id="synthetic-" + split, items=[dict(item_id=first, index=1), dict(item_id=second, index=2)]),
                   dict(set_id="synthetic-other-" + split, items=[dict(item_id=third, index=1)])]
        prefix = "synthetic-" + split
        (root / ("bo4_farah_" + split + ".json")).write_text(json.dumps(outfits))
        questions = [dict(question=[prefix + "_1"], answers=["synthetic-other-" + split + "_1", prefix + "_2",
                                                           "synthetic-other-" + split + "_1", prefix + "_1"], blank_position=2)]
        (root / ("bo4_farah_fill_in_blank_" + split + ".json")).write_text(json.dumps(questions))
        (root / ("bo4_farah_compatibility_" + split + ".txt")).write_text(
            "1 " + prefix + "_1 " + prefix + "_2\n0 " + prefix + "_1 synthetic-other-" + split + "_1\n")
    (root / "bo4_farah_polyvore_item_metadata.json").write_text(json.dumps(metadata))
    (root / "bo4_farah_categories.csv").write_text("1,synthetic-category,synthetic-parent\n")


def synthetic_bundle(root):
    return load_polyvore(root, provenance=Provenance(is_synthetic=True, notes="Synthetic test only"))


def test_observed_loader_and_source_immutability(local_fixture):
    create_polyvore(local_fixture)
    before = {p.name: hashlib.sha256(p.read_bytes()).hexdigest() for p in local_fixture.iterdir()}
    data = synthetic_bundle(local_fixture)
    report = data.audit()
    assert report["metadata_records"] == 9
    assert report["partitions"]["train"]["fitb"]["resolved_questions"] == 1
    assert report["partitions"]["train"]["source_answer_positions_zero_based"] == {"1": 1}
    assert report["partitions"]["train"]["source_labels"] == {"1": 1, "0": 1}
    assert report["image_files"] == 0 and not report["training_ready"]
    assert before == {p.name: hashlib.sha256(p.read_bytes()).hexdigest() for p in local_fixture.iterdir()}


def test_reuses_bo4_contracts_and_missing_images(local_fixture):
    create_polyvore(local_fixture)
    data = synthetic_bundle(local_fixture)
    items = data.dataset_items("valid", image_paths={}, category_mapping={"tops": "tops"})
    assert all(item.split == "validation" and item.image_path is None and item.product_identity_id is None for item in items)
    plan = prepare_splits(items, data.outfit_records("valid"), seed=1, ratios=(0.6, 0.2, 0.2))
    report = validate_dataset(items, data.outfit_records("valid"), dataset_root=local_fixture, assignments=plan.assignments)
    assert any(issue.code == "image_path_missing" for issue in report.issues)
    assert not report.is_valid


def test_unknown_category_not_guessed(local_fixture):
    create_polyvore(local_fixture)
    assert all(item.category == "unknown" for item in synthetic_bundle(local_fixture).dataset_items("train", image_paths={}, category_mapping={}))


@pytest.mark.parametrize("mode", ["missing", "invalid_json", "unknown_label", "unexpected_metadata", "unexpected_csv"])
def test_loader_errors_are_explicit(local_fixture, mode):
    create_polyvore(local_fixture)
    if mode == "missing":
        (local_fixture / "bo4_farah_train.json").unlink()
    elif mode == "invalid_json":
        (local_fixture / "bo4_farah_train.json").write_text("{")
    elif mode == "unknown_label":
        (local_fixture / "bo4_farah_compatibility_train.txt").write_text("2 synthetic-a synthetic-b")
    elif mode == "unexpected_metadata":
        (local_fixture / "bo4_farah_polyvore_item_metadata.json").write_text("[]")
    else:
        (local_fixture / "bo4_farah_categories.csv").write_text("unexpected,header")
    with pytest.raises(ValueError):
        synthetic_bundle(local_fixture)


def test_repeated_items_not_silently_removed(local_fixture):
    create_polyvore(local_fixture)
    path = local_fixture / "bo4_farah_train.json"
    records = json.loads(path.read_text())
    records[0]["items"][1]["item_id"] = records[0]["items"][0]["item_id"]
    path.write_text(json.dumps(records))
    data = synthetic_bundle(local_fixture)
    assert data.audit()["partitions"]["train"]["repeated_item_occurrences"] == 1
    with pytest.raises(ValidationError):
        data.outfit_records("train")


def test_unresolved_refs_and_negative_source_collision(local_fixture):
    create_polyvore(local_fixture)
    path = local_fixture / "bo4_farah_compatibility_train.txt"
    path.write_text("0 synthetic-train_1 synthetic-train_2\n1 synthetic-missing_1 synthetic-train_2\n")
    report = synthetic_bundle(local_fixture).audit()["partitions"]["train"]
    assert report["label_zero_matches_source"] == 1 and report["compatibility_unresolved_tokens"] == 1


def create_tar(root, rows, member="bo4_farah_synthetic.json.gz", kind=None):
    path = root / "bo4_farah_synthetic.tar"
    payload = gzip.compress(b"\n".join(json.dumps(row).encode() for row in rows))
    with tarfile.open(path, "w") as archive:
        info = tarfile.TarInfo(member)
        if kind is not None:
            info.type = kind; info.linkname = "../bo4_farah_external"
            archive.addfile(info)
        else:
            info.size = len(payload); archive.addfile(info, io.BytesIO(payload))
    return path


def test_abo_absent(local_fixture):
    assert inspect_abo(local_fixture / "bo4_farah_missing.tar") == {"present": False, "training_ready": False}


@pytest.mark.parametrize("member,kind", [("../bo4_farah_bad.json.gz", None), ("/bo4_farah_bad.json.gz", None),
                                        ("C:/bo4_farah_bad.json.gz", None), ("bo4_farah_link", tarfile.SYMTYPE),
                                        ("bo4_farah_link", tarfile.LNKTYPE)])
def test_abo_rejects_unsafe_inventory(local_fixture, member, kind):
    path = create_tar(local_fixture, [], member, kind)
    with pytest.raises(ValueError):
        inspect_abo(path)
    assert list(local_fixture.iterdir()) == [path]


def test_abo_identity_image_refs_and_ambiguous_categories(local_fixture):
    rows = [dict(item_id="synthetic-a", product_type=[{"value": "SHOES"}], main_image_id="synthetic-image-1",
                 other_image_id=["synthetic-image-1", "synthetic-image-2"]),
            dict(item_id="synthetic-b", product_type=[{"value": "SHOES"}], main_image_id="synthetic-image-1"),
            dict(item_id="synthetic-c", product_type=[{"value": "ACCESSORY"}])]
    path = create_tar(local_fixture, rows)
    before = path.read_bytes()
    report = inspect_abo(path)
    assert report["counts"]["records"] == 3
    assert report["candidate_records"] == {"footwear": 2}
    assert report["candidate_multi_image_records"] == {"footwear": 1}
    assert report["candidate_image_ids_shared_by_products"] == 1
    assert not report["training_ready"] and before == path.read_bytes()
    assert len(list(local_fixture.iterdir())) == 1


@pytest.mark.parametrize("row", [{"item_id": 1, "product_type": []},
                                 {"item_id": "synthetic", "product_type": "SHOES"},
                                 {"item_id": "synthetic", "product_type": [], "other_image_id": [1]}])
def test_abo_unexpected_schema(local_fixture, row):
    with pytest.raises(ValueError):
        inspect_abo(create_tar(local_fixture, [row]))


def test_no_network_download_pickle_clip_or_qdrant(local_fixture, monkeypatch):
    import socket
    import pickle
    import builtins
    create_polyvore(local_fixture)
    path = create_tar(local_fixture, [{"item_id": "synthetic-a", "product_type": [{"value": "SHOES"}]}])
    def blocked(*args, **kwargs):
        raise AssertionError("Forbidden infrastructure access")
    monkeypatch.setattr(socket, "create_connection", blocked)
    monkeypatch.setattr(socket, "getaddrinfo", blocked)
    monkeypatch.setattr(pickle, "load", blocked)
    original = builtins.__import__
    def restricted(name, *args, **kwargs):
        if name.startswith(("torch", "transformers", "qdrant_client", "ai.vision", "ai.rag", "backend", "langgraph")):
            blocked()
        return original(name, *args, **kwargs)
    monkeypatch.setattr(builtins, "__import__", restricted)
    assert synthetic_bundle(local_fixture).audit()["metadata_records"] == 9
    assert inspect_abo(path)["counts"]["records"] == 1
