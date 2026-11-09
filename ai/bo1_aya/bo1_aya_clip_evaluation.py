"""Real BO1 CLIP evaluation runner; tests may inject synthetic analysis results."""

from __future__ import annotations

import argparse
from dataclasses import asdict, dataclass
import json
from pathlib import Path
from time import perf_counter
from typing import Callable, Sequence

from ai.bo1_aya.bo1_aya_dataset_loader import (
    PRIVATE_CACHE,
    DatasetRecord,
    DatasetSample,
    DATASET_REVISION,
    cached_image_for_record,
    download_image,
    load_sample,
    load_stratified_sample,
)
from ai.bo1_aya.bo1_aya_fashion_taxonomy import FASHION_CATEGORIES
from ai.bo1_aya.bo1_aya_dataset_mapping import ARTICLE_TYPE_MAPPING, map_article_type
from ai.bo1_aya.bo1_aya_visual_analyzer import BO1VisualAnalysis, BO1VisualAnalyzer


TAXONOMY_KEYS = tuple(category.key for category in FASHION_CATEGORIES)


@dataclass(frozen=True)
class PredictionRecord:
    row_idx: int
    product_id: int
    original_article_type: str
    ground_truth: str
    top_categories: tuple[str, ...]
    cosine_scores: tuple[float, ...]
    inference_seconds: float | None
    abstained: bool | None
    ambiguous: bool | None
    error: str | None


@dataclass(frozen=True)
class EvaluationMetrics:
    evaluated: int
    top1_accuracy: float | None
    top3_accuracy: float | None
    macro_f1: float | None
    per_class: dict[str, dict[str, float | int | None]]
    confusion_matrix: dict[str, dict[str, int]]
    abstained: int


@dataclass(frozen=True)
class EvaluationOutcome:
    sample: DatasetSample
    predictions: tuple[PredictionRecord, ...]
    metrics: EvaluationMetrics
    image_errors: int
    inference_errors: int


def calculate_metrics(predictions: Sequence[PredictionRecord]) -> EvaluationMetrics:
    """Compute unweighted metrics from successful, genuine prediction records."""
    completed = [item for item in predictions if item.error is None]
    labels = set(TAXONOMY_KEYS)
    for item in completed:
        if item.ground_truth not in labels or len(item.top_categories) != 3:
            raise ValueError("Prediction has an invalid ground truth or Top-3")
        if len(set(item.top_categories)) != 3 or any(category not in labels for category in item.top_categories):
            raise ValueError("Prediction has invalid or duplicate category labels")
        if len(item.cosine_scores) != 3:
            raise ValueError("Prediction requires three cosine scores")
    n = len(completed)
    matrix = {true: {predicted: 0 for predicted in TAXONOMY_KEYS} for true in TAXONOMY_KEYS}
    for item in completed:
        matrix[item.ground_truth][item.top_categories[0]] += 1
    per_class: dict[str, dict[str, float | int | None]] = {}
    macro_values: list[float] = []
    for category in TAXONOMY_KEYS:
        tp = matrix[category][category]
        support = sum(matrix[category].values())
        predicted_count = sum(matrix[true][category] for true in TAXONOMY_KEYS)
        fp = predicted_count - tp
        fn = support - tp
        precision = tp / (tp + fp) if tp + fp else None
        recall = tp / (tp + fn) if tp + fn else None
        f1 = 2 * tp / (2 * tp + fp + fn) if 2 * tp + fp + fn else None
        if f1 is not None:
            macro_values.append(f1)
        per_class[category] = {
            "support": support,
            "predicted_count": predicted_count,
            "precision": precision,
            "recall": recall,
            "f1": f1,
        }
    return EvaluationMetrics(
        evaluated=n,
        top1_accuracy=sum(item.top_categories[0] == item.ground_truth for item in completed) / n if n else None,
        top3_accuracy=sum(item.ground_truth in item.top_categories for item in completed) / n if n else None,
        macro_f1=sum(macro_values) / len(macro_values) if macro_values else None,
        per_class=per_class,
        confusion_matrix=matrix,
        abstained=sum(item.abstained is True for item in completed),
    )


def run_evaluation(
    limit: int = 15,
    *,
    sample_loader: Callable[[int], DatasetSample] = load_sample,
    image_downloader: Callable[[DatasetRecord], Path] = download_image,
    analyzer: BO1VisualAnalyzer | None = None,
) -> EvaluationOutcome:
    """Download and infer one image at a time; no Qdrant or training involved."""
    sample = sample_loader(limit)
    vision = analyzer if analyzer is not None else BO1VisualAnalyzer()
    predictions: list[PredictionRecord] = []
    image_errors = 0
    inference_errors = 0
    for record in sample.records:
        try:
            image_path = image_downloader(record)
        except Exception as error:
            image_errors += 1
            predictions.append(PredictionRecord(
                record.row_idx, record.product_id, record.original_article_type,
                record.bo1_category, (), (), None, None, None,
                f"download: {type(error).__name__}: {str(error)[:200]}",
            ))
            continue
        start = perf_counter()
        try:
            result: BO1VisualAnalysis = vision.analyze(image_path)
            elapsed = perf_counter() - start
            predictions.append(PredictionRecord(
                record.row_idx, record.product_id, record.original_article_type,
                record.bo1_category,
                tuple(match.category for match in result.category_matches),
                tuple(match.score for match in result.category_matches),
                elapsed, result.abstained, result.ambiguous, None,
            ))
        except Exception as error:
            inference_errors += 1
            predictions.append(PredictionRecord(
                record.row_idx, record.product_id, record.original_article_type,
                record.bo1_category, (), (), perf_counter() - start, None, None,
                f"inference: {type(error).__name__}: {str(error)[:200]}",
            ))
    return EvaluationOutcome(sample, tuple(predictions), calculate_metrics(predictions), image_errors, inference_errors)


def save_outcome(outcome: EvaluationOutcome, output_dir: Path = PRIVATE_CACHE) -> tuple[Path, Path]:
    """Write compact BO1-only JSON artifacts into the ignored private cache."""
    output_dir.mkdir(parents=True, exist_ok=True)
    stem = "bo1_aya_smoke" if len(outcome.sample.records) <= 20 else f"bo1_aya_eval_{len(outcome.sample.records)}"
    predictions_path = output_dir / f"{stem}_predictions.jsonl"
    summary_path = output_dir / f"{stem}_metrics.json"
    with predictions_path.open("w", encoding="utf-8") as handle:
        for item in outcome.predictions:
            handle.write(json.dumps(asdict(item), ensure_ascii=False) + "\n")
    summary = {
        "dataset_revision": outcome.sample.revision,
        "seed": outcome.sample.seed,
        "sampling_strategy": outcome.sample.strategy,
        "class_quotas": dict(outcome.sample.class_quotas or {}),
        "sampled": len(outcome.sample.records),
        "scanned_rows": outcome.sample.scanned_rows,
        "excluded_reasons": dict(outcome.sample.excluded_reasons),
        "image_errors": outcome.image_errors,
        "inference_errors": outcome.inference_errors,
        "metrics": asdict(outcome.metrics),
    }
    summary_path.write_text(json.dumps(summary, indent=2, ensure_ascii=False), encoding="utf-8")
    return predictions_path, summary_path


def load_cached_smoke(cache_dir: Path = PRIVATE_CACHE) -> DatasetSample:
    """Resume the same previously fetched, revision-pinned real sample offline."""
    summary = json.loads((cache_dir / "bo1_aya_smoke_metrics.json").read_text(encoding="utf-8"))
    if summary.get("dataset_revision") != DATASET_REVISION:
        raise ValueError("Cached sample dataset revision does not match the pinned revision")
    records: list[DatasetRecord] = []
    with (cache_dir / "bo1_aya_smoke_predictions.jsonl").open(encoding="utf-8") as handle:
        for line in handle:
            item = json.loads(line)
            article_type = item["original_article_type"]
            expected_category, master = ARTICLE_TYPE_MAPPING[article_type]
            mapped = map_article_type(article_type, master)
            if mapped.bo1_category != item["ground_truth"] or expected_category != item["ground_truth"]:
                raise ValueError("Cached sample ground truth conflicts with explicit mapping")
            record = DatasetRecord(
                int(item["row_idx"]), int(item["product_id"]), article_type,
                mapped.bo1_category, master, None,
            )
            cached_image_for_record(record, cache_dir)
            records.append(record)
    if len(records) != summary.get("sampled") or len({record.row_idx for record in records}) != len(records):
        raise ValueError("Cached sample is incomplete or contains duplicate rows")
    return DatasetSample(
        tuple(records), int(summary["scanned_rows"]),
        summary["excluded_reasons"], int(summary["seed"]), DATASET_REVISION,
    )


def main() -> None:
    parser = argparse.ArgumentParser(description="Evaluate BO1 CLIP on real Hugging Face images")
    parser.add_argument("--limit", type=int, default=15, help="15-image smoke test by default; maximum 1000")
    parser.add_argument("--reuse-cached-smoke", action="store_true", help="Re-evaluate a verified previous smoke sample offline")
    parser.add_argument("--stratified", action="store_true", help="Balance the sample across mapped BO1 classes using the dataset filter API")
    args = parser.parse_args()
    if args.reuse_cached_smoke:
        sample = load_cached_smoke()
        if args.limit != len(sample.records):
            parser.error("--limit must equal the number of cached smoke records")
        outcome = run_evaluation(
            args.limit,
            sample_loader=lambda limit: sample,
            image_downloader=cached_image_for_record,
        )
    else:
        outcome = run_evaluation(
            args.limit,
            sample_loader=load_stratified_sample if args.stratified else load_sample,
        )
    predictions_path, summary_path = save_outcome(outcome)
    print(json.dumps({
        "sampled": len(outcome.sample.records),
        "evaluated": outcome.metrics.evaluated,
        "top1_accuracy": outcome.metrics.top1_accuracy,
        "top3_accuracy": outcome.metrics.top3_accuracy,
        "macro_f1": outcome.metrics.macro_f1,
        "image_errors": outcome.image_errors,
        "inference_errors": outcome.inference_errors,
        "predictions_path": str(predictions_path),
        "summary_path": str(summary_path),
    }, indent=2))
    if outcome.metrics.evaluated != len(outcome.sample.records):
        raise SystemExit(2)


if __name__ == "__main__":
    main()
