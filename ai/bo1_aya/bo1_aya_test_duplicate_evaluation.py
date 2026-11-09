"""Small synthetic, offline tests for the BO1 pair evaluation infrastructure."""

from __future__ import annotations

import json
from pathlib import Path
from tempfile import TemporaryDirectory

import pytest
from PIL import Image
from pydantic import ValidationError

from ai.bo1_aya.bo1_aya_database import BO1_ROOT
from ai.bo1_aya.bo1_aya_contracts import AttributeProvenance, GarmentMetadata, SimilaritySearchResult
from ai.bo1_aya.bo1_aya_duplicate_radar import BO1DuplicateRadar
from ai.bo1_aya.bo1_aya_duplicate_eval import (
    RADAR_MAPPING, EVAL_USER, EvalAttributes, PairAnnotation, PairManifest, PairScore, ScoreManifest,
    _export, evaluate, main, validate_manifest, validate_scores,
)
from ai.bo1_aya.bo1_aya_duplicate_eval_strategies import separate_signals


@pytest.fixture
def image_root():
    with TemporaryDirectory(prefix="bo1_aya_duplicate_eval_", dir=BO1_ROOT) as temporary:
        root = Path(temporary)
        for name in ("a", "b", "c", "d", "e", "f", "g", "h"):
            Image.new("RGB", (8, 8), "white").save(root / f"bo1_aya_{name}.png")
        yield root


def annotation(**overrides) -> PairAnnotation:
    values = {
        "pair_id": "pair1", "image_a": "bo1_aya_a.png", "image_b": "bo1_aya_b.png",
        "source_a": "test-generated", "source_b": "test-generated",
        "rights_a": "synthetic_test", "rights_b": "synthetic_test",
        "rights_evidence_a": "generated in this test", "rights_evidence_b": "generated in this test",
        "identity_group_a": "item1", "identity_group_b": "item1",
        "category_a": "jacket", "category_b": "jacket", "reference_label": "same_item",
        "split": "calibration", "annotation_note": "Synthetic contract check only", "synthetic": True,
    }
    values.update(overrides)
    return PairAnnotation.model_validate(values)


def score(pair_id="pair1", value=0.98, *, source=None, candidate=None) -> PairScore:
    attributes = EvalAttributes(category="jacket", color="black", confirmed_fields={"category", "color"})
    return PairScore(pair_id=pair_id, cosine_similarity=value,
                     source=source or attributes, candidate=candidate or attributes)


def test_labels_and_identity_groups_are_validated():
    assert annotation().reference_label == "same_item"
    assert annotation(reference_label="uncertain_label").reference_label == "uncertain_label"
    with pytest.raises(ValidationError):
        annotation(reference_label="probable_duplicate")
    with pytest.raises(ValidationError, match="identity_group"):
        annotation(identity_group_a="")
    with pytest.raises(ValidationError, match="same_item requires one identity group"):
        annotation(identity_group_b="different")
    with pytest.raises(ValidationError, match="different products"):
        annotation(reference_label="different_item")


def test_duplicate_pair_ids_and_reversed_image_pairs_are_rejected(image_root):
    first = annotation()
    duplicate_id = annotation(image_a="bo1_aya_c.png", image_b="bo1_aya_d.png")
    with pytest.raises(ValueError, match="duplicate pair_id"):
        validate_manifest(PairManifest(pairs=[first, duplicate_id]), image_root)
    reverse = annotation(pair_id="pair2", image_a="bo1_aya_b.png", image_b="bo1_aya_a.png")
    with pytest.raises(ValueError, match="reversed A/B"):
        validate_manifest(PairManifest(pairs=[first, reverse]), image_root)


def test_missing_invalid_and_escaped_images_are_rejected(image_root):
    with pytest.raises(ValueError, match="unavailable"):
        validate_manifest(PairManifest(pairs=[annotation(image_b="bo1_aya_missing.png")]), image_root)
    (image_root / "bo1_aya_invalid.png").write_bytes(b"not an image")
    with pytest.raises(ValueError, match="invalid image"):
        validate_manifest(PairManifest(pairs=[annotation(image_b="bo1_aya_invalid.png")]), image_root)
    with pytest.raises(ValueError, match="relative"):
        validate_manifest(PairManifest(pairs=[annotation(image_b="../bo1_aya_other.png")]), image_root)


def test_unverified_rights_and_mixed_synthetic_status_are_rejected(image_root):
    with pytest.raises(ValueError, match="usage rights"):
        validate_manifest(PairManifest(pairs=[annotation(rights_b="unverified")]), image_root)
    real = annotation(pair_id="real", image_a="bo1_aya_c.png", image_b="bo1_aya_d.png",
                      rights_a="authorized_for_evaluation", rights_b="authorized_for_evaluation", synthetic=False)
    with pytest.raises(ValueError, match="evaluated separately"):
        validate_manifest(PairManifest(pairs=[annotation(), real]), image_root)


def test_identity_and_image_leakage_across_partitions_are_rejected(image_root):
    reused_group = annotation(pair_id="pair2", image_a="bo1_aya_c.png", image_b="bo1_aya_d.png", split="test")
    with pytest.raises(ValueError, match="identity group leaks"):
        validate_manifest(PairManifest(pairs=[annotation(), reused_group]), image_root)
    reused_image = annotation(pair_id="pair2", image_a="bo1_aya_a.png", image_b="bo1_aya_d.png",
                              identity_group_a="item2", identity_group_b="item2", split="test")
    with pytest.raises(ValueError, match="image leaks"):
        validate_manifest(PairManifest(pairs=[annotation(), reused_image]), image_root)
    reused_product = annotation(pair_id="pair2", image_a="bo1_aya_c.png", image_b="bo1_aya_d.png",
                                identity_group_a="item2", identity_group_b="item2", product_id_a="sku-1")
    first = annotation(product_id_a="sku-1")
    with pytest.raises(ValueError, match="multiple identity groups"):
        validate_manifest(PairManifest(pairs=[first, reused_product]), image_root)


def test_score_validation_rejects_out_of_range_missing_and_duplicate_scores():
    with pytest.raises(ValidationError):
        score(value=1.1)
    with pytest.raises(ValidationError):
        EvalAttributes(category="jacket", confirmed_fields={"color"})
    manifest = PairManifest(pairs=[annotation()])
    with pytest.raises(ValueError, match="missing precomputed"):
        validate_scores(manifest, ScoreManifest(scores=[score(value=None)]))
    with pytest.raises(ValueError, match="duplicate score"):
        validate_scores(manifest, ScoreManifest(scores=[score(), score()]))


def test_abstention_mapping_and_binary_false_negative_are_explicit():
    assert RADAR_MAPPING == {
        "probable_duplicate": "same_item", "very_similar": "similar_but_different",
        "distinct": "different_item", "uncertain": "abstain",
    }
    manifest = PairManifest(pairs=[annotation()])
    category_only = EvalAttributes(category="jacket", confirmed_fields={"category"})
    result = evaluate(manifest, ScoreManifest(scores=[score(source=category_only, candidate=category_only)]))
    assert result.rows[0]["radar_relation"] == "uncertain"
    assert result.rows[0]["predicted_label"] == "abstain"
    assert result.summary["confusion"]["same_item"]["abstain"] == 1
    assert result.summary["coverage_known_pairs"] == 0
    assert result.summary["binary_same_item"]["fn"] == 1


def test_confusion_precision_recall_f1_and_reproducibility(image_root):
    cases = [
        annotation(),
        annotation(pair_id="pair2", image_a="bo1_aya_c.png", image_b="bo1_aya_d.png",
                   identity_group_a="item2", identity_group_b="item3", reference_label="similar_but_different"),
        annotation(pair_id="pair3", image_a="bo1_aya_e.png", image_b="bo1_aya_f.png",
                   identity_group_a="item4", identity_group_b="item5", reference_label="different_item"),
        annotation(pair_id="pair4", image_a="bo1_aya_g.png", image_b="bo1_aya_h.png",
                   identity_group_a="item6", identity_group_b="item7", reference_label="similar_but_different"),
    ]
    manifest = PairManifest(pairs=cases)
    validate_manifest(manifest, image_root)
    unconfirmed = EvalAttributes(category="jacket", color="black")
    scores = ScoreManifest(scores=[score(), score("pair2", 0.85, source=unconfirmed, candidate=unconfirmed),
                                   score("pair3", 0.40, source=unconfirmed, candidate=unconfirmed),
                                   score("pair4", 0.98)])
    result = evaluate(manifest, scores)
    assert result == evaluate(manifest, scores)
    assert result.summary["confusion"]["same_item"]["same_item"] == 1
    assert result.summary["confusion"]["similar_but_different"]["same_item"] == 1
    assert result.summary["confusion"]["similar_but_different"]["similar_but_different"] == 1
    assert result.summary["confusion"]["different_item"]["different_item"] == 1
    assert result.summary["binary_same_item"]["fp"] == 1
    assert result.summary["binary_same_item"]["precision"] == 0.5
    assert result.summary["binary_same_item"]["recall"] == 1.0
    assert result.summary["binary_same_item"]["f1"] == pytest.approx(2 / 3)
    assert result.summary["per_class"]["similar_but_different"]["recall"] == 0.5
    assert result.summary["macro_f1"] == pytest.approx((2 / 3 + 2 / 3 + 1) / 3)
    assert result.summary["cosine_by_reference"]["similar_but_different"]["n"] == 2


def test_independent_human_category_does_not_override_predicted_metadata():
    manifest = PairManifest(pairs=[annotation(category_a="shirt", category_b="shirt")])
    # The precomputed score file carries actual model/wardrobe metadata, not the human category.
    result = evaluate(manifest, ScoreManifest(scores=[score()]))
    assert result.rows[0]["category_a"] == "shirt"
    assert result.rows[0]["radar_relation"] == "probable_duplicate"


def test_experimental_strategies_are_separate_from_active_radar():
    result = evaluate(PairManifest(pairs=[annotation()]), ScoreManifest(scores=[score()]))
    assert result.rows[0]["radar_relation"] == "probable_duplicate"
    structured = evaluate(PairManifest(pairs=[annotation()]), ScoreManifest(scores=[score()]),
                          strategy="structured_evidence")
    assert structured.rows[0]["radar_relation"] == "uncertain"
    assert result.rows[0]["radar_relation"] == "probable_duplicate"


def test_baseline_matches_the_existing_bo1_radar_contract():
    reference = evaluate(PairManifest(pairs=[annotation()]), ScoreManifest(scores=[score()]))
    metadata = GarmentMetadata(user_id=EVAL_USER, category="jacket", color="black",
                               attribute_provenance={"category": AttributeProvenance.CONFIRMED,
                                                     "color": AttributeProvenance.CONFIRMED})
    hit = SimilaritySearchResult(garment_id=metadata.garment_id, user_id=EVAL_USER,
                                 score=0.98, metadata=metadata)
    active_relation = BO1DuplicateRadar().classify(
        {"category": "jacket", "color": "black"}, {"category", "color"}, hit,
    ).relation
    assert reference.rows[0]["radar_relation"] == active_relation


def test_signal_separation_and_uncertain_reference_are_counted():
    manifest = PairManifest(pairs=[annotation(reference_label="uncertain_label")])
    result = evaluate(manifest, ScoreManifest(scores=[score()]))
    assert result.summary["counts"]["uncertain_reference_pairs"] == 1
    assert result.summary["counts"]["known_label_pairs"] == 0
    assert result.summary["macro_f1"] is None
    assert result.summary["binary_same_item"]["n"] == 0
    assert separate_signals(type("Candidate", (), {"visual_similarity": 0.98,
                                                   "relation": "probable_duplicate"})()) == {
        "visual_neighbor": True, "plausible_duplicate": True,
    }


def test_exports_are_prefix_scoped_and_do_not_touch_store(image_root):
    marker = image_root / "bo1_aya_business.sqlite3"
    marker.write_bytes(b"untouched test marker")
    before = marker.read_bytes()
    result = evaluate(PairManifest(pairs=[annotation()]), ScoreManifest(scores=[score()]))
    metrics, rows = _export(result, image_root / "bo1_aya_reports")
    assert metrics.name.startswith("bo1_aya_") and rows.name.startswith("bo1_aya_")
    assert json.loads(metrics.read_text(encoding="utf-8"))["data_kind"] == "synthetic_test"
    assert marker.read_bytes() == before
    with pytest.raises(ValueError, match="inside ai/bo1_aya"):
        _export(result, image_root.parent.parent)


def test_cli_validation_does_not_load_clip_or_write_report(image_root, monkeypatch, capsys):
    manifest_path = image_root / "bo1_aya_manifest.json"
    manifest_path.write_text(PairManifest(pairs=[annotation()]).model_dump_json(), encoding="utf-8")
    monkeypatch.setattr("ai.bo1_aya.bo1_aya_duplicate_eval._infer_offline",
                        lambda *_args: pytest.fail("CLIP inference must remain opt-in"))
    assert main(["--manifest", str(manifest_path), "--image-root", str(image_root), "--validate-only"]) == 0
    assert "no inference" in capsys.readouterr().out
    assert not (image_root / "bo1_aya_duplicate_eval_metrics.json").exists()
    with pytest.raises(SystemExit, match="2"):
        main(["--manifest", str(manifest_path), "--image-root", str(image_root), "--infer-clip"])
