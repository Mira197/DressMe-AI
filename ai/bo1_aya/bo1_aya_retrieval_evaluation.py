"""Bounded, held-out BO1 multimodal retrieval evaluation on cached real images."""

from __future__ import annotations

import argparse
from dataclasses import asdict, dataclass
import json
from pathlib import Path
from statistics import mean
from time import perf_counter
from typing import Sequence
from uuid import UUID

from ai.bo1_aya.bo1_aya_dataset_loader import DATASET_REVISION, DatasetRecord, DatasetSample, PRIVATE_CACHE, cached_image_for_record
from ai.bo1_aya.bo1_aya_dataset_mapping import ARTICLE_TYPE_MAPPING, map_article_type
from ai.bo1_aya.bo1_aya_multimodal_indexer import IndexingOutcome, index_sample, open_experimental_catalog
from ai.bo1_aya.bo1_aya_multimodal_search import ExperimentalHit, search_experimental_image, search_experimental_text
from ai.bo1_aya.bo1_aya_visual_analyzer import BO1VisualAnalyzer


@dataclass(frozen=True)
class RetrievalMetrics:
    queries: int
    precision_at_k: float | None
    recall_at_k: float | None
    mrr_at_k: float | None
    mean_latency_seconds: float | None


@dataclass(frozen=True)
class RetrievalOutcome:
    dataset_revision: str
    indexed: int
    rejected: int
    catalogue_size: int
    query_candidates: int
    indexing_seconds: float
    image: RetrievalMetrics
    text: RetrievalMetrics
    failed_queries: tuple[str, ...]


def calculate_retrieval_metrics(
    rankings: Sequence[tuple[Sequence[UUID], set[UUID], float]], *, top_k: int
) -> RetrievalMetrics:
    """Macro-average per query; relevance is exact source articleType match."""
    if type(top_k) is not int or top_k < 1:
        raise ValueError("top_k must be positive")
    if not rankings:
        return RetrievalMetrics(0, None, None, None, None)
    precisions: list[float] = []
    recalls: list[float] = []
    reciprocals: list[float] = []
    latencies: list[float] = []
    for ids, relevant, latency in rankings:
        if not relevant or latency < 0 or len(ids) > top_k or len(set(ids)) != len(ids):
            raise ValueError("invalid retrieval ranking or empty relevance set")
        positions = [index + 1 for index, identifier in enumerate(ids) if identifier in relevant]
        precisions.append(len(positions) / top_k)
        recalls.append(len(positions) / len(relevant))
        reciprocals.append(1 / positions[0] if positions else 0.0)
        latencies.append(latency)
    return RetrievalMetrics(len(rankings), mean(precisions), mean(recalls), mean(reciprocals), mean(latencies))


def load_cached_100(cache_dir: Path = PRIVATE_CACHE) -> DatasetSample:
    """Reconstruct pinned labels from the previous 100-image evaluation, offline."""
    summary = json.loads((cache_dir / "bo1_aya_eval_100_metrics.json").read_text(encoding="utf-8"))
    if summary.get("dataset_revision") != DATASET_REVISION:
        raise ValueError("cached dataset revision differs from pinned revision")
    records: list[DatasetRecord] = []
    with (cache_dir / "bo1_aya_eval_100_predictions.jsonl").open(encoding="utf-8") as handle:
        for line in handle:
            item = json.loads(line)
            label = item["original_article_type"]
            category, master = ARTICLE_TYPE_MAPPING[label]
            mapped = map_article_type(label, master)
            if item["ground_truth"] != category or mapped.bo1_category != category or item.get("error") is not None:
                raise ValueError("cached source label or prior image validation is inconsistent")
            record = DatasetRecord(int(item["row_idx"]), int(item["product_id"]), label, category, master, None)
            cached_image_for_record(record, cache_dir)
            records.append(record)
    if len(records) != 100 or len({record.row_idx for record in records}) != 100:
        raise ValueError("cached 100-image evaluation is incomplete")
    return DatasetSample(tuple(records), int(summary["scanned_rows"]), summary["excluded_reasons"], int(summary["seed"]), DATASET_REVISION)


def _ids(hits: Sequence[ExperimentalHit]) -> list[UUID]:
    return [hit.result.garment_id for hit in hits]


def run_retrieval_evaluation(
    sample: DatasetSample, *, catalogue_size: int = 50, query_count: int = 10, top_k: int = 5
) -> RetrievalOutcome:
    """Index only catalogue images; all image queries come from disjoint rows."""
    if not 1 <= catalogue_size < len(sample.records) or not 1 <= query_count <= len(sample.records) - catalogue_size:
        raise ValueError("invalid catalogue/query split")
    if not 1 <= top_k <= min(99, catalogue_size):
        raise ValueError("invalid top_k")
    catalogue = sample.records[:catalogue_size]
    remaining = sample.records[catalogue_size:]
    if len({record.row_idx for record in sample.records}) != len(sample.records):
        raise ValueError("sample contains duplicate source rows")
    catalogue_products = {record.product_id for record in catalogue}
    candidate_labels = {record.original_article_type for record in catalogue}
    queries = [
        record for record in remaining
        if record.original_article_type in candidate_labels and record.product_id not in catalogue_products
    ][:query_count]
    if len(queries) != query_count:
        raise ValueError("not enough held-out queries with a catalogue relevance match")
    image_rankings: list[tuple[Sequence[UUID], set[UUID], float]] = []
    text_rankings: list[tuple[Sequence[UUID], set[UUID], float]] = []
    failures: list[str] = []
    vision = BO1VisualAnalyzer()
    with open_experimental_catalog() as experiment:
        indexed: IndexingOutcome = index_sample(
            DatasetSample(tuple(catalogue), sample.scanned_rows, sample.excluded_reasons, sample.seed, sample.revision),
            experiment, analyzer=vision,
        )
        for record in queries:
            relevant = {item.garment_id for item in indexed.items if item.original_article_type == record.original_article_type}
            if not relevant:
                failures.append(f"row {record.row_idx}: no successfully indexed relevant document")
                continue
            try:
                path = cached_image_for_record(record)
                start = perf_counter()
                image_hits = search_experimental_image(experiment, path, top_k=top_k, analyzer=vision)
                image_rankings.append((_ids(image_hits), relevant, perf_counter() - start))
            except Exception as error:
                failures.append(f"row {record.row_idx} image: {type(error).__name__}: {str(error)[:150]}")
            try:
                start = perf_counter()
                text_hits = search_experimental_text(experiment, f"a photo of {record.original_article_type.lower()}", top_k=top_k)
                text_rankings.append((_ids(text_hits), relevant, perf_counter() - start))
            except Exception as error:
                failures.append(f"row {record.row_idx} text: {type(error).__name__}: {str(error)[:150]}")
    return RetrievalOutcome(
        sample.revision, indexed.indexed_count, len(indexed.rejected), catalogue_size, len(queries),
        indexed.elapsed_seconds, calculate_retrieval_metrics(image_rankings, top_k=top_k),
        calculate_retrieval_metrics(text_rankings, top_k=top_k), tuple(failures),
    )


def main() -> None:
    parser = argparse.ArgumentParser(description="Bounded BO1 Local multimodal retrieval evaluation")
    parser.add_argument("--catalogue-size", type=int, default=50)
    parser.add_argument("--queries", type=int, default=10)
    parser.add_argument("--top-k", type=int, default=5)
    args = parser.parse_args()
    outcome = run_retrieval_evaluation(load_cached_100(), catalogue_size=args.catalogue_size, query_count=args.queries, top_k=args.top_k)
    print(json.dumps(asdict(outcome), indent=2, ensure_ascii=False))


if __name__ == "__main__":
    main()
