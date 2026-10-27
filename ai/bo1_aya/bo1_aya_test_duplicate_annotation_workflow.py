"""Synthetic-only intake tests; no CLIP, Groq, database or real garment data."""

from __future__ import annotations

from pathlib import Path
from tempfile import TemporaryDirectory

import pytest
from PIL import Image
from pydantic import ValidationError

from ai.bo1_aya.bo1_aya_database import BO1_ROOT
from ai.bo1_aya.bo1_aya_duplicate_annotation_workflow import (
    PairDraft, PairDrafts, Photo, PhotoInventory, _bo1_path, build_manifest, main,
)
from ai.bo1_aya.bo1_aya_duplicate_eval import validate_manifest


@pytest.fixture
def workspace():
    with TemporaryDirectory(prefix="bo1_aya_annotation_", dir=BO1_ROOT) as directory:
        root = Path(directory)
        for name in ("front", "back", "other", "fourth"):
            Image.new("RGB", (4, 4), "white").save(root / f"bo1_aya_{name}.png")
        yield root


def photo(name: str, product: str = "product-a", **updates) -> Photo:
    fields = dict(product_id=product, photo_id=name, image=f"bo1_aya_{name}.png",
                  category="jacket", view_angle="front", provenance="synthetic photographer",
                  rights="authorized_for_evaluation", rights_evidence="synthetic test consent",
                  identity_evidence="synthetic test identity", identity_verified=True,
                  rights_verified=True, human_validation_status="validated", split="calibration")
    fields.update(updates)
    return Photo(**fields)


def pair(a="front", b="back", **updates) -> PairDraft:
    fields = dict(pair_id="pair1", photo_id_a=a, photo_id_b=b, reference_label="same_item",
                  annotation_status="validated", annotation_note="synthetic human fixture",
                  annotator_1_label="same_item", annotator_2_label="same_item")
    fields.update(updates)
    return PairDraft(**fields)


def build(root: Path, photos=None, pairs=None):
    return build_manifest(PhotoInventory(photos=photos or [photo("front"), photo("back")]),
                          PairDrafts(pairs=pairs or [pair()]), root)


def test_validated_pair_matches_phase_4d_a_contract(workspace):
    manifest = build(workspace)
    assert len(manifest.pairs) == 1
    assert manifest.pairs[0].synthetic is False  # Schema only; test images are synthetic.
    assert manifest.pairs[0].identity_group_a == "product-a"
    assert len(validate_manifest(manifest, workspace)) == 2


def test_pending_drafts_and_empty_inventory_never_create_manifest(workspace):
    with pytest.raises(ValidationError):
        build_manifest(PhotoInventory(), PairDrafts(), workspace)
    with pytest.raises(ValidationError):
        build(workspace, pairs=[pair(annotation_status="pending", reference_label=None)])


@pytest.mark.parametrize("override", [
    {"identity_verified": False}, {"rights_verified": False}, {"rights": "unverified"},
    {"rights_evidence": None}, {"identity_evidence": None},
    {"human_validation_status": "pending"}, {"split": None},
])
def test_unverified_photos_are_refused(workspace, override):
    with pytest.raises(ValueError, match="identity, rights|split"):
        build(workspace, photos=[photo("front", **override), photo("back")])


def test_missing_image_and_missing_photo_are_refused(workspace):
    with pytest.raises(ValueError, match="unavailable"):
        build(workspace, photos=[photo("front", image="bo1_aya_missing.png"), photo("back")])
    with pytest.raises(ValueError, match="missing photo"):
        build(workspace, pairs=[pair(b="absent")])


def test_duplicate_pairs_photos_and_contradictory_categories_are_refused(workspace):
    with pytest.raises(ValueError, match="duplicate or identical"):
        build(workspace, pairs=[pair(), pair(a="back", b="front", pair_id="pair2")])
    with pytest.raises(ValueError, match="duplicate photo"):
        build(workspace, photos=[photo("front"), photo("front")])
    with pytest.raises(ValueError, match="contradictory categories"):
        build(workspace, photos=[photo("front"), photo("back", category="shirt")])


def test_identity_label_and_partition_contradictions_are_refused(workspace):
    with pytest.raises(ValueError, match="same_item requires one identity group"):
        build(workspace, photos=[photo("front"), photo("back", product="product-b")])
    with pytest.raises(ValueError, match="identity leaks across partitions"):
        build(workspace, photos=[photo("front"), photo("back", split="test")])
    with pytest.raises(ValueError, match="share one split"):
        build(workspace, photos=[photo("front"), photo("back", product="product-b", split="test")],
              pairs=[pair(reference_label="different_item", annotator_1_label="different_item",
                          annotator_2_label="different_item")])


def test_human_annotation_and_adjudication_required(workspace):
    with pytest.raises(ValueError, match="two human annotations"):
        build(workspace, pairs=[pair(annotator_2_label=None)])
    with pytest.raises(ValueError, match="adjudication"):
        build(workspace, pairs=[pair(annotator_2_label="uncertain_label")])
    with pytest.raises(ValueError, match="final label"):
        build(workspace, pairs=[pair(reference_label="uncertain_label")])


def test_test_split_isolated_from_calibration(workspace):
    photos = [photo("front"), photo("back"), photo("other", "product-b", split="test"),
              photo("fourth", "product-b", split="test")]
    drafts = [pair(), pair("other", "fourth", pair_id="pair2")]
    manifest = build(workspace, photos=photos, pairs=drafts)
    assert {row.split for row in manifest.pairs} == {"calibration", "test"}


def test_cli_output_is_bo1_scoped_and_never_overwritten(workspace):
    inventory = workspace / "bo1_aya_inventory.json"
    annotations = workspace / "bo1_aya_annotations.json"
    output = workspace / "bo1_aya_manifest.json"
    inventory.write_text(PhotoInventory(photos=[photo("front"), photo("back")]).model_dump_json())
    annotations.write_text(PairDrafts(pairs=[pair()]).model_dump_json())
    args = ["--inventory", str(inventory), "--annotations", str(annotations),
            "--image-root", str(workspace), "--output", str(output)]
    assert main(args) == 0
    with pytest.raises(FileExistsError):
        main(args)
    with pytest.raises(ValueError, match="inside ai/bo1_aya"):
        _bo1_path(str(BO1_ROOT.parent / "outside.json"), output=True)
