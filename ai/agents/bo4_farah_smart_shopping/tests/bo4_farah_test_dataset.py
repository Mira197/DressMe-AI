"""Synthetic, local pilot only; temporary files are scoped to BO4 and removed."""

from datetime import datetime, timezone
import os
from pathlib import Path
import subprocess
import sys
import shutil
from uuid import uuid4

from PIL import Image
import pytest
from pydantic import ValidationError

from ai.agents.bo4_farah_smart_shopping.data.bo4_farah_dataset_schemas import (
    AnnotationRecord, DatasetItem, DatasetManifest, ItemReference, OutfitRecord,
    Provenance, RedundancyPair, RightsVerification, SplitAssignment,
)
from ai.agents.bo4_farah_smart_shopping.data.bo4_farah_dataset_validator import (
    BO4_ROOT, ValidationPolicy, validate_dataset, validate_records,
)
from ai.agents.bo4_farah_smart_shopping.data.bo4_farah_manifest import build_manifest
from ai.agents.bo4_farah_smart_shopping.data.bo4_farah_splits import prepare_splits


SOURCE = "bo4_farah_synthetic_pilot"
PROVENANCE = Provenance(is_synthetic=True, notes="Synthetic fixture, not a real garment")
RATIOS = (0.6, 0.2, 0.2)  # Test allocation parameters, not measured proportions.


@pytest.fixture
def local_pilot():
    # Python 3.13's private mode 0700 can exclude a restricted Windows token.
    # Inherit workspace permissions; never use pytest's external tmp_path.
    root = BO4_ROOT / ("bo4_farah_test_" + uuid4().hex)
    root.mkdir()
    try:
        yield root
    finally:
        if root.parent.resolve() != BO4_ROOT or not root.name.startswith("bo4_farah_test_"):
            raise ValueError("Unsafe synthetic fixture cleanup target")
        shutil.rmtree(root)
    assert not root.exists()


def synthetic_item(identifier="synthetic-a", **overrides):
    return DatasetItem(**{
        "source_dataset": SOURCE, "source_item_id": identifier,
        "provenance": PROVENANCE, **overrides,
    })


def reference(identifier="synthetic-a", source=SOURCE):
    return ItemReference(source_dataset=source, source_item_id=identifier)


def write_synthetic_image(root, filename="bo4_farah_synthetic_a.png", color=(1, 2, 3)):
    path = root / filename
    Image.new("RGB", (3, 3), color).save(path)
    return filename


def synthetic_outfit(identifier="synthetic-outfit", identifiers=("synthetic-a", "synthetic-b"), **overrides):
    return OutfitRecord(**{
        "source_dataset": SOURCE, "outfit_id": identifier,
        "items": tuple(reference(value) for value in identifiers), "provenance": PROVENANCE,
        **overrides,
    })


def synthetic_pair(**overrides):
    return RedundancyPair(**{
        "source_dataset": SOURCE, "pair_id": "synthetic-pair", "left": reference(),
        "right": reference("synthetic-b"), "provenance": PROVENANCE, **overrides,
    })


def assignment(identifier, split, *, entity="item", group=None, origin="generated", source=SOURCE):
    return SplitAssignment(source_dataset=source, entity_type=entity, record_id=identifier,
                           split=split, origin=origin, group_id=group or "synthetic-group-" + identifier)


def issue_codes(report):
    return {issue.code for issue in report.issues}


def test_missing_information_and_json_roundtrip():
    item = synthetic_item()
    assert item.product_identity_id is None and item.image_path is None
    assert item.category == "unknown" and item.original_category is None
    assert item.provenance.is_synthetic is True
    assert DatasetItem.model_validate_json(item.model_dump_json()) == item


@pytest.mark.parametrize("overrides", [
    {"source_item_id": 1}, {"source_dataset": " "}, {"category": "shirt"},
    {"category": None}, {"split": "valid"}, {"split": "train"},
    {"split_origin": "official"}, {"provenance": {"is_synthetic": "yes"}},
    {"metadata": {1: "bad-key"}}, {"metadata": {"x": float("nan")}},
    {"metadata": {"x": [float("inf")]}}, {"metadata": {"x": (1, 2)}},
    {"metadata": []}, {"similarity_score": 0.9},
])
def test_invalid_item_contracts(overrides):
    with pytest.raises(ValidationError):
        synthetic_item(**overrides)


@pytest.mark.parametrize("category", ["tops", "bottoms", "dresses", "outerwear", "footwear", "bags", "accessories", "unknown"])
def test_allowed_taxonomy(category):
    assert synthetic_item(category=category).category == category


@pytest.mark.parametrize("label", ["identical_item", "near_duplicate", "visual_resemblance", "distinct", "uncertain", None])
def test_redundancy_labels(label):
    assert synthetic_pair(annotation_label=label).annotation_label == label


@pytest.mark.parametrize("label", ["compatible", "incompatible", "context_dependent", "unjudgeable", None])
def test_compatibility_labels(label):
    assert synthetic_outfit(annotation_label=label).annotation_label == label


@pytest.mark.parametrize("task,label", [("redundancy", "compatible"), ("compatibility", "identical_item"),
                                       ("compatibility", 0.9), ("redundancy", "0.9")])
def test_annotations_never_accept_similarity_as_compatibility(task, label):
    with pytest.raises(ValidationError):
        AnnotationRecord(source_dataset=SOURCE, annotation_id="synthetic-annotation",
                         task=task, target_id="synthetic-target", annotation_label=label,
                         provenance=PROVENANCE)


def test_valid_annotation_and_outfit_constraints():
    annotation = AnnotationRecord(source_dataset=SOURCE, annotation_id="synthetic-annotation",
                                  task="compatibility", target_id="synthetic-outfit",
                                  annotation_label="compatible", provenance=PROVENANCE)
    assert annotation.annotator_id is None
    with pytest.raises(ValidationError):
        synthetic_outfit(identifiers=())
    with pytest.raises(ValidationError):
        synthetic_outfit(identifiers=("synthetic-a", "synthetic-a"))
    with pytest.raises(ValidationError):
        synthetic_pair(right=reference())


def test_raw_rows_error_report():
    accepted, errors = validate_records([
        {"source_dataset": SOURCE, "source_item_id": "synthetic-a", "provenance": PROVENANCE},
        {"source_dataset": SOURCE, "source_item_id": "synthetic-b", "category": "invalid", "provenance": PROVENANCE},
    ], record_type=DatasetItem)
    assert len(accepted) == len(errors) == 1
    assert errors[0].code == "schema_validation" and errors[0].record_reference == "row:1"


def test_unknown_category_and_identity_are_visible(local_pilot):
    report = validate_dataset([synthetic_item()], dataset_root=local_pilot,
                              assignments=[assignment("synthetic-a", "train")],
                              policy=ValidationPolicy(require_images=False))
    assert report.is_valid
    assert {"unknown_category", "identity_unavailable", "image_path_missing"} <= issue_codes(report)


def test_missing_images_and_corrupt_image(local_pilot):
    missing = synthetic_item(image_path="bo4_farah_missing.png")
    report = validate_dataset([missing], dataset_root=local_pilot,
                              assignments=[assignment("synthetic-a", "train")])
    assert "image_file_missing" in issue_codes(report)
    corrupt = local_pilot / "bo4_farah_corrupt.png"
    corrupt.write_bytes(b"Synthetic invalid image, not real data")
    report = validate_dataset([synthetic_item(image_path=corrupt.name)], dataset_root=local_pilot,
                              assignments=[assignment("synthetic-a", "train")])
    assert "invalid_image_file" in issue_codes(report) and corrupt.is_file()
    report = validate_dataset([synthetic_item()], dataset_root=local_pilot,
                              assignments=[assignment("synthetic-a", "train")])
    assert "image_path_missing" in issue_codes(report) and not report.is_valid


@pytest.mark.parametrize("image_path", ["../bo4_farah_escape.png", "sub/../../bo4_farah_escape.png",
                                        "https://example.invalid/bo4_farah_image.png", "/bo4_farah_image.png",
                                        "C:\\bo4_farah_image.png", "\\\\server\\bo4_farah_image.png"])
def test_unsafe_paths(local_pilot, image_path):
    report = validate_dataset([synthetic_item(image_path=image_path)], dataset_root=local_pilot,
                              assignments=[assignment("synthetic-a", "train")])
    assert "unsafe_image_path" in issue_codes(report)


def test_outside_root_refused_without_creating_files():
    with pytest.raises(ValueError):
        validate_dataset([], dataset_root=BO4_ROOT.parent, assignments=[])
    with pytest.raises(ValueError):
        validate_dataset([], dataset_root=Path("//server/bo4_farah"), assignments=[])


def test_valid_local_image_and_metadata(local_pilot):
    filename = write_synthetic_image(local_pilot)
    item = synthetic_item(image_path=filename, category="tops", product_identity_id="synthetic-identity",
                          metadata={"fixture": True, "observations": [None, "synthetic", 1.0]})
    report = validate_dataset([item], dataset_root=local_pilot,
                              assignments=[assignment("synthetic-a", "train")])
    assert report.is_valid and len(report.image_hashes) == 1
    assert (local_pilot / filename).is_file()


def test_duplicate_ids_and_assignments(local_pilot):
    item = synthetic_item()
    split = assignment("synthetic-a", "train")
    report = validate_dataset([item, item], dataset_root=local_pilot, assignments=[split, split],
                              policy=ValidationPolicy(require_images=False))
    assert {"duplicate_identifier", "duplicate_assignment"} <= issue_codes(report)
    with pytest.raises(ValueError):
        prepare_splits([item, item], seed=12, ratios=RATIOS)


def test_same_id_in_different_sources_is_not_a_duplicate(local_pilot):
    items = [synthetic_item(), synthetic_item(source_dataset="bo4_farah_other_synthetic")]
    splits = [assignment("synthetic-a", "train"),
              assignment("synthetic-a", "test", source="bo4_farah_other_synthetic")]
    report = validate_dataset(items, dataset_root=local_pilot, assignments=splits,
                              policy=ValidationPolicy(require_images=False))
    assert "duplicate_identifier" not in issue_codes(report)


@pytest.mark.parametrize("identity_field,code", [("product_identity_id", "identity_leakage"),
                                               ("product_group_id", "product_group_leakage"),
                                               ("cross_source_group_id", "cross_source_group_leakage")])
def test_identity_and_family_leakage(local_pilot, identity_field, code):
    items = [synthetic_item("synthetic-a", **{identity_field: "synthetic-shared"}),
             synthetic_item("synthetic-b", **{identity_field: "synthetic-shared"})]
    splits = [assignment("synthetic-a", "train"), assignment("synthetic-b", "test")]
    report = validate_dataset(items, dataset_root=local_pilot, assignments=splits,
                              policy=ValidationPolicy(require_images=False))
    assert code in issue_codes(report) and not report.is_valid
    relaxed = validate_dataset(items, dataset_root=local_pilot, assignments=splits,
                               policy=ValidationPolicy(require_images=False, require_product_disjoint=False))
    assert relaxed.is_valid and code in issue_codes(relaxed)


def test_exact_image_duplicates_cross_splits(local_pilot):
    filename = write_synthetic_image(local_pilot)
    other = "bo4_farah_synthetic_copy.png"
    (local_pilot / other).write_bytes((local_pilot / filename).read_bytes())
    items = [synthetic_item("synthetic-a", image_path=filename), synthetic_item("synthetic-b", image_path=other)]
    report = validate_dataset(items, dataset_root=local_pilot,
                              assignments=[assignment("synthetic-a", "train"), assignment("synthetic-b", "test")])
    assert "image_content_leakage" in issue_codes(report)


def test_reference_and_assignment_errors(local_pilot):
    items = [synthetic_item()]
    outfit = synthetic_outfit()
    pair = synthetic_pair()
    report = validate_dataset(items, [outfit], [pair], dataset_root=local_pilot,
                              assignments=[assignment("synthetic-a", "train"),
                                           assignment("synthetic-outfit", "test", entity="outfit"),
                                           assignment("synthetic-ghost", "test")],
                              policy=ValidationPolicy(require_images=False))
    assert {"missing_item_reference", "linked_record_leakage", "unknown_assignment", "missing_assignment"} <= issue_codes(report)
    with pytest.raises(ValueError):
        prepare_splits(items, [outfit], seed=1, ratios=RATIOS)


def test_official_splits_preserved_even_if_leaking(local_pilot):
    items = [synthetic_item("synthetic-a", product_identity_id="synthetic-shared", split="train", split_origin="official"),
             synthetic_item("synthetic-b", product_identity_id="synthetic-shared", split="test", split_origin="official")]
    plan = prepare_splits(items, seed=10, ratios=RATIOS)
    assert plan.strategy == "official_preserved" and plan.ratios is None
    assert [entry.split for entry in plan.assignments] == ["train", "test"]
    assert plan.diagnostics["groups_crossing_splits"] == 1
    report = validate_dataset(items, dataset_root=local_pilot, assignments=plan.assignments,
                              policy=ValidationPolicy(require_images=False))
    assert {"group_leakage", "identity_leakage"} <= issue_codes(report)
    changed = [assignment("synthetic-a", "test", origin="official"), assignment("synthetic-b", "test", origin="official")]
    assert "split_changed" in issue_codes(validate_dataset(
        items, dataset_root=local_pilot, assignments=changed, policy=ValidationPolicy(require_images=False)))


def test_partial_official_and_preassigned_generated_not_redistributed():
    with pytest.raises(ValueError):
        prepare_splits([synthetic_item(split="train", split_origin="official"), synthetic_item("synthetic-b")], seed=2, ratios=RATIOS)
    with pytest.raises(ValueError):
        prepare_splits([synthetic_item(split="train", split_origin="generated")], seed=2, ratios=RATIOS)


def test_grouped_splits_stable_under_input_permutation():
    items = [synthetic_item(f"synthetic-{index}", product_identity_id=f"synthetic-identity-{index // 2}", category="tops")
             for index in range(18)]
    outfit = synthetic_outfit(identifiers=("synthetic-0", "synthetic-4"))
    pair = synthetic_pair(left=reference("synthetic-4"), right=reference("synthetic-6"))
    first = prepare_splits(items, [outfit], [pair], seed=42, ratios=RATIOS)
    second = prepare_splits(list(reversed(items)), [outfit], [pair], seed=42, ratios=RATIOS)
    assert first == second
    related = {entry.split for entry in first.assignments if entry.record_id in {
        "synthetic-0", "synthetic-1", "synthetic-4", "synthetic-5", "synthetic-6", "synthetic-7",
        "synthetic-outfit", "synthetic-pair"}}
    assert len(related) == 1
    assert sum(value["items"] for value in first.diagnostics["distributions"].values()) == len(items)
    assert first.diagnostics["groups_crossing_splits"] == 0
    assert any(a.split != b.split for a, b in zip(first.assignments, prepare_splits(items, [outfit], [pair], seed=43, ratios=RATIOS).assignments))


@pytest.mark.parametrize("seed,ratios", [(True, RATIOS), (1, (0.6, 0.2, 0.1)),
                                       (1, (1, 0, 0)), (1, (float("nan"), 0.2, 0.2)),
                                       (1, (True, 0.2, 0.2))])
def test_invalid_split_parameters(seed, ratios):
    with pytest.raises(ValueError):
        prepare_splits([], seed=seed, ratios=ratios)


def test_cross_source_links_and_unknown_identities_not_fabricated():
    items = [synthetic_item(cross_source_group_id="synthetic-global"),
             synthetic_item(source_dataset="bo4_farah_other_synthetic", cross_source_group_id="synthetic-global")]
    plan = prepare_splits(items, seed=3, ratios=RATIOS)
    assert len({entry.group_id for entry in plan.assignments}) == 1
    assert all(item.product_identity_id is None for item in items)


def test_annotation_references_and_split_mismatch(local_pilot):
    annotation = AnnotationRecord(source_dataset=SOURCE, annotation_id="synthetic-annotation", task="compatibility",
                                  target_id="synthetic-outfit", annotation_label="compatible", provenance=PROVENANCE,
                                  split="test", split_origin="official")
    items = [synthetic_item(), synthetic_item("synthetic-b")]
    outfit = synthetic_outfit()
    splits = [assignment("synthetic-a", "train"), assignment("synthetic-b", "train"),
              assignment("synthetic-outfit", "train", entity="outfit")]
    report = validate_dataset(items, [outfit], annotations=[annotation, annotation], dataset_root=local_pilot,
                              assignments=splits, policy=ValidationPolicy(require_images=False))
    assert {"annotation_split_mismatch", "duplicate_identifier"} <= issue_codes(report)
    orphan = annotation.model_copy(update={"target_id": "synthetic-ghost"})
    assert "missing_annotation_target" in issue_codes(validate_dataset(
        items, [outfit], annotations=[orphan], dataset_root=local_pilot, assignments=splits,
        policy=ValidationPolicy(require_images=False)))


def test_validator_rechecks_bypassed_model_validation(local_pilot):
    item = synthetic_item().model_copy(update={"category": "invalid"})
    report = validate_dataset([item], dataset_root=local_pilot, assignments=[])
    assert "schema_validation" in issue_codes(report) and report.input_digest is None


def test_manifest_observed_counts_unknown_rights_and_roundtrip(local_pilot):
    first_path = write_synthetic_image(local_pilot)
    second_path = write_synthetic_image(local_pilot, "bo4_farah_synthetic_b.png", (4, 5, 6))
    items = [synthetic_item(image_path=first_path, category="tops"),
             synthetic_item("synthetic-b", image_path=second_path, category="bottoms", product_identity_id="synthetic-identity")]
    outfits = [synthetic_outfit(annotation_label="compatible")]
    plan = prepare_splits(items, outfits, seed=42, ratios=RATIOS)
    report = validate_dataset(items, outfits, dataset_root=local_pilot, assignments=plan.assignments)
    manifest = build_manifest(items, outfits, source_dataset=SOURCE, source_version=None,
                              prepared_at=datetime(2026, 10, 13, tzinfo=timezone.utc),
                              split_plan=plan, validation=report)
    assert manifest.item_count == 2 and manifest.outfit_count == 1
    assert manifest.category_distribution == {"bottoms": 1, "tops": 1}
    assert manifest.missing_proportions["items.product_identity_id"] == 0.5
    assert manifest.missing_proportions["pairs.annotation_label"] is None
    assert manifest.rights.status == "unknown" and manifest.rights.license_name is None
    assert manifest.image_content_digest is not None and manifest.validation_passed
    assert all(provenance.is_synthetic for provenance in manifest.provenance)
    assert DatasetManifest.model_validate_json(manifest.model_dump_json()) == manifest
    assert build_manifest(list(reversed(items)), outfits, source_dataset=SOURCE, source_version=None,
                          prepared_at=manifest.prepared_at, split_plan=plan, validation=report) == manifest


def test_empty_manifest_and_failed_validation_are_honest(local_pilot):
    plan = prepare_splits([], seed=1, ratios=RATIOS)
    report = validate_dataset([], dataset_root=local_pilot, assignments=plan.assignments)
    manifest = build_manifest([], source_dataset=SOURCE, source_version=None,
                              prepared_at=datetime.now(timezone.utc), split_plan=plan, validation=report)
    assert manifest.item_count == 0 and all(value is None for value in manifest.missing_proportions.values())
    item = synthetic_item(image_path="bo4_farah_missing.png")
    plan = prepare_splits([item], seed=1, ratios=RATIOS)
    report = validate_dataset([item], dataset_root=local_pilot, assignments=plan.assignments)
    manifest = build_manifest([item], source_dataset=SOURCE, source_version=None,
                              prepared_at=datetime.now(timezone.utc), split_plan=plan, validation=report)
    assert not manifest.validation_passed and manifest.validation_error_count == 1


def test_manifest_rejects_stale_report_and_naive_timestamp(local_pilot):
    item = synthetic_item()
    plan = prepare_splits([item], seed=1, ratios=RATIOS)
    report = validate_dataset([item], dataset_root=local_pilot, assignments=plan.assignments,
                              policy=ValidationPolicy(require_images=False))
    common = dict(source_dataset=SOURCE, source_version=None, split_plan=plan, validation=report)
    with pytest.raises(ValueError):
        build_manifest([item.model_copy(update={"category": "tops"})], prepared_at=datetime.now(timezone.utc), **common)
    with pytest.raises(ValidationError):
        build_manifest([item], prepared_at=datetime(2026, 10, 13), **common)
    with pytest.raises(ValueError):
        build_manifest([item], source_dataset="bo4_farah_different", source_version=None,
                       split_plan=plan, validation=report, prepared_at=datetime.now(timezone.utc))


def test_rights_require_evidence_without_inventing_a_license():
    with pytest.raises(ValidationError):
        RightsVerification(status="verified_for_scope")
    rights = RightsVerification(status="verified_for_scope", evidence_reference="synthetic-fixture-evidence",
                                permitted_scope="synthetic test only", verified_by="synthetic-reviewer")
    assert rights.license_name is None


def test_fresh_pipeline_without_network_clip_or_qdrant(local_pilot):
    filename = write_synthetic_image(local_pilot)
    script = '''
import importlib.abc, socket, sys
from pathlib import Path
from datetime import datetime, timezone
class BlockInfrastructure(importlib.abc.MetaPathFinder):
    def find_spec(self, fullname, path=None, target=None):
        if fullname.startswith(("torch", "transformers", "qdrant_client", "ai.vision", "ai.rag", "backend", "langgraph")):
            raise AssertionError("Forbidden import: " + fullname)
sys.meta_path.insert(0, BlockInfrastructure())
def blocked(*args, **kwargs):
    raise AssertionError("Network access forbidden")
class BlockedSocket(socket.socket):
    def __init__(self, *args, **kwargs):
        blocked()
socket.socket = BlockedSocket
socket.create_connection = socket.getaddrinfo = blocked
from ai.agents.bo4_farah_smart_shopping.data.bo4_farah_dataset_schemas import DatasetItem, Provenance
from ai.agents.bo4_farah_smart_shopping.data.bo4_farah_splits import prepare_splits
from ai.agents.bo4_farah_smart_shopping.data.bo4_farah_dataset_validator import validate_dataset
from ai.agents.bo4_farah_smart_shopping.data.bo4_farah_manifest import build_manifest
item = DatasetItem(source_dataset="bo4_farah_synthetic_offline", source_item_id="synthetic-a", image_path=sys.argv[2], provenance=Provenance(is_synthetic=True))
plan = prepare_splits([item], seed=1, ratios=(0.6,0.2,0.2))
report = validate_dataset([item], dataset_root=Path(sys.argv[1]), assignments=plan.assignments)
manifest = build_manifest([item], source_dataset=item.source_dataset, source_version=None, prepared_at=datetime.now(timezone.utc), split_plan=plan, validation=report)
assert manifest.validation_passed and manifest.rights.status == "unknown"
'''
    environment = os.environ.copy()
    environment["PYTHONDONTWRITEBYTECODE"] = "1"
    result = subprocess.run([sys.executable, "-B", "-c", script, str(local_pilot), filename],
                            cwd=BO4_ROOT.parents[2], env=environment, capture_output=True, text=True, timeout=30)
    assert result.returncode == 0, result.stdout + result.stderr
