"""Synthetic tests for BO1 dataset sampling and metric calculation.

These tests do not measure CLIP accuracy.
"""

from __future__ import annotations

from math import isclose
from pathlib import Path
from urllib.parse import parse_qs, urlparse

import pytest

from ai.bo1_aya.bo1_aya_clip_evaluation import (
    EvaluationOutcome,
    PredictionRecord,
    calculate_metrics,
    load_cached_smoke,
    run_evaluation,
    save_outcome,
)
from ai.bo1_aya.bo1_aya_dataset_loader import (
    DATASET_REVISION,
    DatasetRecord,
    DatasetSample,
    _parse_record,
    load_sample,
    load_stratified_sample,
)
from ai.bo1_aya.bo1_aya_dataset_mapping import (
    ARTICLE_TYPE_MAPPING,
    DatasetCategoryError,
    map_article_type,
    mapping_coverage,
    save_mapping_coverage,
)
from ai.bo1_aya.bo1_aya_fashion_taxonomy import FASHION_CATEGORIES
from ai.bo1_aya.bo1_aya_visual_analyzer import BO1VisualAnalysis


def _row(index: int, article_type: str, master: str = "Apparel") -> dict[str, object]:
    return {
        "row_idx": index,
        "row": {
            "id": 10_000 + index,
            "articleType": article_type,
            "masterCategory": master,
            "image": {
                "src": f"https://datasets-server.huggingface.co/assets/example/{index}/image.jpg",
                "width": 60,
                "height": 80,
            },
        },
    }


def _fake_fetcher(url: str) -> dict[str, object]:
    parsed = urlparse(url)
    if parsed.path.startswith("/api/datasets/"):
        return {"sha": DATASET_REVISION}
    if parsed.path == "/size":
        return {"size": {"dataset": {"num_rows": 6}}}
    if parsed.path == "/rows":
        assert int(parse_qs(parsed.query)["offset"][0]) == 0
        return {"rows": [
            _row(0, "Shirts"), _row(1, "Tshirts"), _row(2, "Watches", "Accessories"),
            _row(3, "Jeans"), _row(4, "Unknown"), _row(5, "Sweaters"),
        ]}
    raise AssertionError(f"Unexpected URL {url}")


def test_explicit_mapping_only_uses_bo1_taxonomy() -> None:
    keys = {category.key for category in FASHION_CATEGORIES}
    assert {target for target, _ in ARTICLE_TYPE_MAPPING.values()} <= keys
    assert map_article_type("Tshirts", "Apparel").bo1_category == "t_shirt"
    assert map_article_type("Tshirts", "Apparel").original_article_type == "Tshirts"
    with pytest.raises(DatasetCategoryError, match="Unmapped"):
        map_article_type("Unknown", "Apparel")
    with pytest.raises(DatasetCategoryError, match="Unexpected masterCategory"):
        map_article_type("Tshirts", "Accessories")


def test_mapping_coverage_retains_excluded_original_labels(tmp_path: Path) -> None:
    coverage = mapping_coverage({"Tshirts": 8, "Watches": 3, "Unknown": 2})
    assert coverage == {"kept": {"Tshirts": 8}, "excluded": {"Unknown": 2, "Watches": 3}}
    path = save_mapping_coverage({"Tshirts": 8, "Watches": 3}, DATASET_REVISION, tmp_path)
    assert path.name == "bo1_aya_mapping_coverage.json"
    assert '"Watches": 3' in path.read_text(encoding="utf-8")


def test_sampling_is_seeded_bounded_and_separates_labels() -> None:
    first = load_sample(3, seed=42, fetcher=_fake_fetcher)
    second = load_sample(3, seed=42, fetcher=_fake_fetcher)
    assert first == second
    assert len(first.records) == 3
    assert all(record.original_article_type in ARTICLE_TYPE_MAPPING for record in first.records)
    assert first.excluded_reasons
    with pytest.raises(ValueError, match="between 1 and 1000"):
        load_sample(1001, fetcher=_fake_fetcher)


def test_page_stratification_is_seeded_and_balances_observed_classes() -> None:
    first = load_stratified_sample(3, seed=42, fetcher=_fake_fetcher)
    second = load_stratified_sample(3, seed=42, fetcher=_fake_fetcher)
    assert first == second
    assert first.strategy == "balanced_from_1_shuffled_pages"
    assert len(first.class_quotas or {}) == 3
    assert all(count == 1 for count in (first.class_quotas or {}).values())


def test_missing_metadata_and_untrusted_image_url_are_rejected() -> None:
    bad = _row(0, "Shirts")
    del bad["row"]["image"]  # type: ignore[index]
    with pytest.raises(ValueError, match="missing image URL"):
        _parse_record(bad)
    bad = _row(1, "Shirts")
    bad["row"]["image"]["src"] = "https://example.com/image.jpg"  # type: ignore[index]
    with pytest.raises(ValueError, match="not a Hugging Face"):
        _parse_record(bad)


def _prediction(truth: str, top: tuple[str, str, str], index: int) -> PredictionRecord:
    return PredictionRecord(index, 10_000 + index, truth, truth, top, (0.9, 0.6, 0.2), 0.1, False, False, None)


def test_metrics_calculate_top_k_macro_f1_and_confusion() -> None:
    predictions = [
        _prediction("shirt", ("shirt", "t_shirt", "bag"), 1),
        _prediction("t_shirt", ("shirt", "t_shirt", "bag"), 2),
        _prediction("bag", ("bag", "shirt", "t_shirt"), 3),
    ]
    metrics = calculate_metrics(predictions)
    assert metrics.evaluated == 3
    assert isclose(metrics.top1_accuracy or 0, 2 / 3)
    assert metrics.top3_accuracy == 1.0
    assert isclose(metrics.macro_f1 or 0, (2 / 3 + 0 + 1) / 3)
    assert metrics.confusion_matrix["t_shirt"]["shirt"] == 1
    assert metrics.per_class["shirt"]["precision"] == 0.5
    assert metrics.per_class["t_shirt"]["recall"] == 0.0


def test_no_successful_prediction_has_no_fabricated_metrics() -> None:
    metrics = calculate_metrics([])
    assert metrics.evaluated == 0
    assert metrics.top1_accuracy is None
    assert metrics.macro_f1 is None


def test_download_and_inference_failures_are_counted_separately(tmp_path: Path) -> None:
    records = (
        DatasetRecord(1, 10001, "Shirts", "shirt", "Apparel", "https://datasets-server.huggingface.co/a.jpg"),
        DatasetRecord(2, 10002, "Tshirts", "t_shirt", "Apparel", "https://datasets-server.huggingface.co/b.jpg"),
        DatasetRecord(3, 10003, "Jeans", "jeans", "Apparel", "https://datasets-server.huggingface.co/c.jpg"),
    )
    sample = DatasetSample(records, 4, {"unmapped_or_incompatible_article_type": 1}, 42, DATASET_REVISION)

    def downloader(record: DatasetRecord) -> Path:
        if record.row_idx == 2:
            raise ValueError("bad image")
        return tmp_path / f"bo1_aya_{record.row_idx}.jpg"

    class FakeAnalyzer:
        def analyze(self, path: Path) -> BO1VisualAnalysis:
            if "3.jpg" in path.name:
                raise RuntimeError("inference failed")
            embedding = [1.0] + [0.0] * 511
            return BO1VisualAnalysis(
                image_path=str(path), embedding=embedding,
                category_matches=[
                    {"category": "shirt", "score": 0.9},
                    {"category": "t_shirt", "score": 0.6},
                    {"category": "bag", "score": 0.2},
                ],
                predicted_category="shirt", category_provenance="predicted",
                ambiguous=True, abstained=False, score_margin=0.3,
            )

    outcome = run_evaluation(
        3, sample_loader=lambda limit: sample, image_downloader=downloader,
        analyzer=FakeAnalyzer(),  # type: ignore[arg-type]
    )
    assert outcome.metrics.evaluated == 1
    assert outcome.metrics.top1_accuracy == 1.0
    assert outcome.image_errors == 1
    assert outcome.inference_errors == 1
    assert outcome.predictions[0].ground_truth == "shirt"
    assert outcome.predictions[0].top_categories[0] == "shirt"
    paths = save_outcome(outcome, tmp_path)
    assert all(path.name.startswith("bo1_aya_") for path in paths)
    assert '"evaluated": 1' in paths[1].read_text(encoding="utf-8")


def test_cached_real_sample_can_be_resumed_without_network(tmp_path: Path) -> None:
    record = DatasetRecord(7, 10007, "Shirts", "shirt", "Apparel", None)
    sample = DatasetSample((record,), 2, {"unmapped_or_incompatible_article_type": 1}, 42, DATASET_REVISION)
    prediction = PredictionRecord(7, 10007, "Shirts", "shirt", ("shirt", "t_shirt", "bag"), (0.9, 0.6, 0.2), 0.1, False, False, None)
    outcome = EvaluationOutcome(sample, (prediction,), calculate_metrics([prediction]), 0, 0)
    save_outcome(outcome, tmp_path)
    (tmp_path / "bo1_aya_image_7.jpg").write_bytes(b"cached sample image")
    restored = load_cached_smoke(tmp_path)
    assert restored.records == sample.records
    assert restored.seed == 42
    assert restored.excluded_reasons == sample.excluded_reasons
