"""Offline pair-level evaluation of the unchanged BO1 Duplicate Radar.

No database, Qdrant client, or CLIP model is opened by the default path.
The optional CLIP path requires explicit acknowledgement and an offline cache.
"""

from __future__ import annotations

import argparse
import csv
import json
import os
from collections import defaultdict
from dataclasses import dataclass
from math import isfinite
from pathlib import Path
from statistics import mean, median
from typing import Literal
from uuid import NAMESPACE_URL, UUID, uuid5

from pydantic import BaseModel, ConfigDict, Field, model_validator

from ai.bo1_aya.bo1_aya_contracts import AttributeProvenance, GarmentMetadata, SimilaritySearchResult
from ai.bo1_aya.bo1_aya_config import BO1_CLIP_MODEL
from ai.bo1_aya.bo1_aya_database import BO1_ROOT
from ai.bo1_aya.bo1_aya_duplicate_radar import BO1DuplicateRadar
from ai.bo1_aya.bo1_aya_duplicate_eval_strategies import STRATEGIES, apply_strategy


ReferenceLabel = Literal["same_item", "similar_but_different", "different_item", "uncertain_label"]
Split = Literal["calibration", "test"]
Rights = Literal["authorized_for_evaluation", "synthetic_test", "unverified"]
AttributeName = Literal["category", "color", "style", "pattern", "sleeve_length", "closure"]
CLASSES = ("same_item", "similar_but_different", "different_item")
PREDICTIONS = (*CLASSES, "abstain")
RADAR_MAPPING = {
    "probable_duplicate": "same_item",
    "very_similar": "similar_but_different",
    "distinct": "different_item",
    "uncertain": "abstain",
}
EVAL_USER = UUID("a41b4eb3-f26d-4aba-a93e-367920238e8c")


class EvalModel(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)


class PairAnnotation(EvalModel):
    """Human reference, recorded without seeing CLIP predictions."""

    pair_id: str = Field(min_length=1, pattern=r"^[A-Za-z0-9_-]+$")
    image_a: str = Field(min_length=1)
    image_b: str = Field(min_length=1)
    source_a: str = Field(min_length=1)
    source_b: str = Field(min_length=1)
    rights_a: Rights
    rights_b: Rights
    rights_evidence_a: str = Field(min_length=1)
    rights_evidence_b: str = Field(min_length=1)
    identity_group_a: str = Field(min_length=1)
    identity_group_b: str = Field(min_length=1)
    product_id_a: str | None = None
    product_id_b: str | None = None
    category_a: str = Field(min_length=1)
    category_b: str = Field(min_length=1)
    reference_label: ReferenceLabel
    split: Split
    annotation_note: str = Field(min_length=1)
    annotator_1_label: ReferenceLabel | None = None
    annotator_2_label: ReferenceLabel | None = None
    adjudication_note: str | None = None
    synthetic: bool = False

    @model_validator(mode="after")
    def coherent_annotation(self) -> PairAnnotation:
        same_group = self.identity_group_a == self.identity_group_b
        if self.reference_label == "same_item" and not same_group:
            raise ValueError("same_item requires one identity group")
        if self.reference_label in {"similar_but_different", "different_item"} and same_group:
            raise ValueError("different products require different identity groups")
        if self.product_id_a and self.product_id_b:
            same_product = self.product_id_a == self.product_id_b
            if same_product != same_group:
                raise ValueError("product IDs contradict identity groups")
        if self.annotator_1_label and self.annotator_2_label:
            if self.annotator_1_label != self.annotator_2_label and not self.adjudication_note:
                raise ValueError("disagreeing annotations require adjudication")
        return self


class PairManifest(EvalModel):
    schema_version: Literal[1] = 1
    pairs: list[PairAnnotation] = Field(min_length=1)


class EvalAttributes(EvalModel):
    category: str = Field(min_length=1)
    color: str | None = None
    style: str | None = None
    pattern: str | None = None
    sleeve_length: str | None = None
    closure: str | None = None
    confirmed_fields: set[AttributeName] = Field(default_factory=set)

    @model_validator(mode="after")
    def confirmed_values_exist(self) -> EvalAttributes:
        if any(not getattr(self, field) for field in self.confirmed_fields):
            raise ValueError("confirmed fields must have a value")
        return self


class PairScore(EvalModel):
    pair_id: str = Field(min_length=1)
    cosine_similarity: float | None = Field(default=None, ge=-1, le=1)
    source: EvalAttributes
    candidate: EvalAttributes

    @model_validator(mode="after")
    def finite_score(self) -> PairScore:
        if self.cosine_similarity is not None and not isfinite(self.cosine_similarity):
            raise ValueError("cosine score must be finite")
        return self


class ScoreManifest(EvalModel):
    schema_version: Literal[1] = 1
    scores: list[PairScore] = Field(min_length=1)


def _relative_image(root: Path, supplied: str) -> Path:
    if "\\" in supplied or ":" in supplied or Path(supplied).is_absolute() or ".." in Path(supplied).parts:
        raise ValueError("image paths must be relative to image_root")
    path = (root / supplied).resolve()
    if not path.is_relative_to(root.resolve()):
        raise ValueError("image path escapes image_root")
    if not path.is_file():
        raise ValueError(f"image is unavailable: {supplied}")
    from PIL import Image, UnidentifiedImageError

    try:
        with Image.open(path) as image:
            if image.format not in {"JPEG", "PNG", "WEBP"}:
                raise ValueError(f"unsupported image format: {supplied}")
            image.verify()
    except (UnidentifiedImageError, OSError) as error:
        raise ValueError(f"invalid image: {supplied}") from error
    return path


def validate_manifest(manifest: PairManifest, image_root: Path) -> dict[str, Path]:
    """Validate rights, images, duplicate pairs, and product/image split leakage."""
    image_root = image_root.resolve()
    if not image_root.is_dir():
        raise ValueError("image_root must be an existing directory")
    pair_ids: set[str] = set()
    unordered_pairs: set[tuple[Path, Path]] = set()
    group_splits: dict[str, Split] = {}
    image_splits: dict[Path, Split] = {}
    product_groups: dict[str, str] = {}
    resolved: dict[str, Path] = {}
    kinds: set[bool] = set()
    for pair in manifest.pairs:
        if pair.pair_id in pair_ids:
            raise ValueError(f"duplicate pair_id: {pair.pair_id}")
        pair_ids.add(pair.pair_id)
        kinds.add(pair.synthetic)
        expected_rights = "synthetic_test" if pair.synthetic else "authorized_for_evaluation"
        for side in ("a", "b"):
            if getattr(pair, f"rights_{side}") != expected_rights:
                raise ValueError(f"pair {pair.pair_id} has unverified or inconsistent usage rights")
            image = _relative_image(image_root, getattr(pair, f"image_{side}"))
            resolved[f"{pair.pair_id}:{side}"] = image
            group = getattr(pair, f"identity_group_{side}")
            if group in group_splits and group_splits[group] != pair.split:
                raise ValueError(f"identity group leaks across partitions: {group}")
            group_splits[group] = pair.split
            if image in image_splits and image_splits[image] != pair.split:
                raise ValueError("image leaks across partitions")
            image_splits[image] = pair.split
            product_id = getattr(pair, f"product_id_{side}")
            if product_id:
                if product_id in product_groups and product_groups[product_id] != group:
                    raise ValueError("one product ID appears in multiple identity groups")
                product_groups[product_id] = group
        image_a = resolved[f"{pair.pair_id}:a"]
        image_b = resolved[f"{pair.pair_id}:b"]
        if image_a == image_b:
            raise ValueError("a pair must contain two different images")
        unordered = tuple(sorted((image_a, image_b)))
        if unordered in unordered_pairs:
            raise ValueError("duplicate image pair, including reversed A/B order")
        unordered_pairs.add(unordered)
    if len(kinds) != 1:
        raise ValueError("synthetic and real pairs must be evaluated separately")
    return resolved


def validate_scores(manifest: PairManifest, scores: ScoreManifest, *, require_scores: bool = True) -> dict[str, PairScore]:
    by_id: dict[str, PairScore] = {}
    for row in scores.scores:
        if row.pair_id in by_id:
            raise ValueError(f"duplicate score for pair_id: {row.pair_id}")
        by_id[row.pair_id] = row
    if set(by_id) != {pair.pair_id for pair in manifest.pairs}:
        raise ValueError("scores and annotations must have exactly the same pair IDs")
    for pair in manifest.pairs:
        row = by_id[pair.pair_id]
        if require_scores and row.cosine_similarity is None:
            raise ValueError(f"missing precomputed score: {pair.pair_id}")
    return by_id


def _metrics(tp: int, fp: int, fn: int) -> dict[str, float]:
    precision = tp / (tp + fp) if tp + fp else 0.0
    recall = tp / (tp + fn) if tp + fn else 0.0
    return {"precision": precision, "recall": recall,
            "f1": 2 * precision * recall / (precision + recall) if precision + recall else 0.0}


@dataclass(frozen=True)
class Evaluation:
    summary: dict
    rows: list[dict]


def evaluate(manifest: PairManifest, scores: ScoreManifest, *, strategy: str = "baseline",
             score_origin: Literal["precomputed", "clip_offline"] = "precomputed") -> Evaluation:
    """Evaluate supplied pairs only; retrieval recall requires a separate gallery protocol."""
    if strategy not in STRATEGIES:
        raise ValueError(f"unknown experimental strategy: {strategy}")
    kinds = {pair.synthetic for pair in manifest.pairs}
    if len(kinds) != 1:
        raise ValueError("synthetic and real pairs must be evaluated separately")
    for pair in manifest.pairs:
        expected = "synthetic_test" if pair.synthetic else "authorized_for_evaluation"
        if pair.rights_a != expected or pair.rights_b != expected:
            raise ValueError(f"pair {pair.pair_id} has unverified or inconsistent usage rights")
    by_id = validate_scores(manifest, scores)
    radar = BO1DuplicateRadar()
    rows: list[dict] = []
    for pair in sorted(manifest.pairs, key=lambda item: item.pair_id):
        scored = by_id[pair.pair_id]
        assert scored.cosine_similarity is not None
        candidate = GarmentMetadata(
            garment_id=uuid5(NAMESPACE_URL, f"bo1-aya-eval:{pair.pair_id}:b"), user_id=EVAL_USER,
            **scored.candidate.model_dump(exclude={"confirmed_fields"}),
            attribute_provenance={field: AttributeProvenance.CONFIRMED
                                  for field in scored.candidate.confirmed_fields},
        )
        hit = SimilaritySearchResult(garment_id=candidate.garment_id, user_id=EVAL_USER,
                                     score=scored.cosine_similarity, metadata=candidate)
        baseline = radar.classify(scored.source.model_dump(exclude={"confirmed_fields"}),
                                  set(scored.source.confirmed_fields), hit)
        relation = apply_strategy(strategy, baseline)
        prediction = RADAR_MAPPING[relation]
        rows.append({"pair_id": pair.pair_id, "split": pair.split,
                     "reference_label": pair.reference_label, "radar_relation": relation,
                     "predicted_label": prediction, "cosine_similarity": scored.cosine_similarity,
                     "category_a": pair.category_a, "category_b": pair.category_b,
                     "correct": prediction == pair.reference_label if pair.reference_label in CLASSES else None,
                     "reasons": baseline.reasons})

    known = [row for row in rows if row["reference_label"] in CLASSES]
    confusion = {reference: {prediction: 0 for prediction in PREDICTIONS} for reference in CLASSES}
    for row in known:
        confusion[row["reference_label"]][row["predicted_label"]] += 1
    per_class = {}
    for category in CLASSES:
        tp = confusion[category][category]
        fp = sum(confusion[other][category] for other in CLASSES if other != category)
        fn = sum(confusion[category][other] for other in PREDICTIONS if other != category)
        per_class[category] = {"support": sum(confusion[category].values()), **_metrics(tp, fp, fn)}
    same = "same_item"
    binary_tp = confusion[same][same]
    binary_fp = sum(confusion[other][same] for other in CLASSES if other != same)
    binary_fn = sum(confusion[same][other] for other in PREDICTIONS if other != same)
    binary_tn = len(known) - binary_tp - binary_fp - binary_fn
    distributions = {}
    for category in (*CLASSES, "uncertain_label"):
        values = [row["cosine_similarity"] for row in rows if row["reference_label"] == category]
        distributions[category] = {"n": len(values), "min": min(values) if values else None,
                                   "median": median(values) if values else None,
                                   "mean": mean(values) if values else None,
                                   "max": max(values) if values else None}
    category_groups: dict[str, list[dict]] = defaultdict(list)
    for row in known:
        key = " / ".join(sorted((row["category_a"], row["category_b"])))
        category_groups[key].append(row)
    per_category_pair = {key: {"n": len(group),
                               "accuracy_including_abstentions": sum(row["correct"] for row in group) / len(group)}
                         for key, group in sorted(category_groups.items())}
    abstentions = sum(row["predicted_label"] == "abstain" for row in rows)
    known_abstentions = sum(row["predicted_label"] == "abstain" for row in known)
    summary = {"evaluation_type": "supplied_pairs_only", "data_kind": "synthetic_test" if manifest.pairs[0].synthetic else "real_annotated",
               "score_origin": score_origin, "clip_model": BO1_CLIP_MODEL if score_origin == "clip_offline" else None,
               "strategy": strategy, "thresholds": {"probable_duplicate_at": radar.probable_duplicate_at,
                                                   "very_similar_at": radar.very_similar_at},
               "counts": {"total_pairs": len(rows), "known_label_pairs": len(known),
                          "uncertain_reference_pairs": len(rows) - len(known),
                          "abstentions_all_pairs": abstentions, "abstentions_known_pairs": known_abstentions},
               "coverage_all_pairs": (len(rows) - abstentions) / len(rows),
               "coverage_known_pairs": (len(known) - known_abstentions) / len(known) if known else None,
               "confusion": confusion, "per_class": per_class,
               "macro_f1": mean(per_class[category]["f1"] for category in CLASSES) if known else None,
               "binary_same_item": {"n": len(known), "tp": binary_tp, "fp": binary_fp,
                                    "fn": binary_fn, "tn": binary_tn,
                                    **_metrics(binary_tp, binary_fp, binary_fn)},
               "cosine_by_reference": distributions, "by_category_pair": per_category_pair,
               "note": "Offline pair classification only. CLIP cosine is not a probability; no Qdrant top-k recall measured."}
    return Evaluation(summary, rows)


def _load(path: Path, model: type[EvalModel]):
    return model.model_validate(json.loads(path.read_text(encoding="utf-8")))


def _infer_offline(manifest: PairManifest, scores: ScoreManifest, images: dict[str, Path], max_pairs: int) -> ScoreManifest:
    if len(manifest.pairs) > max_pairs:
        raise ValueError("pair count exceeds explicit --max-pairs inference limit")
    os.environ["HF_HUB_OFFLINE"] = "1"
    os.environ["TRANSFORMERS_OFFLINE"] = "1"
    from huggingface_hub import snapshot_download

    try:
        snapshot_download(repo_id=BO1_CLIP_MODEL, local_files_only=True)
    except Exception as error:
        raise RuntimeError("CLIP weights are not available in the local offline cache") from error
    from ai.bo1_aya.bo1_aya_visual_analyzer import BO1VisualAnalyzer

    analyzer = BO1VisualAnalyzer()
    vectors: dict[Path, list[float]] = {}
    for path in sorted(set(images.values())):
        vectors[path] = analyzer.analyze(path).embedding
    recalculated = []
    for score in scores.scores:
        left = vectors[images[f"{score.pair_id}:a"]]
        right = vectors[images[f"{score.pair_id}:b"]]
        cosine = max(-1.0, min(1.0, sum(a * b for a, b in zip(left, right))))
        recalculated.append(score.model_copy(update={"cosine_similarity": cosine}))
    return ScoreManifest(scores=recalculated)


def _export(evaluation: Evaluation, output_dir: Path) -> tuple[Path, Path]:
    root = BO1_ROOT.resolve()
    output_dir = output_dir.resolve()
    if not output_dir.is_relative_to(root):
        raise ValueError("output directory must be inside ai/bo1_aya")
    output_dir.mkdir(parents=True, exist_ok=True)
    metrics_path = output_dir / "bo1_aya_duplicate_eval_metrics.json"
    rows_path = output_dir / "bo1_aya_duplicate_eval_pairs.csv"
    metrics_path.write_text(json.dumps(evaluation.summary, ensure_ascii=False, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    with rows_path.open("w", newline="", encoding="utf-8") as output:
        fields = ("pair_id", "split", "reference_label", "radar_relation", "predicted_label",
                  "cosine_similarity", "category_a", "category_b", "correct", "reasons")
        writer = csv.DictWriter(output, fieldnames=fields)
        writer.writeheader()
        for row in evaluation.rows:
            writer.writerow({**row, "reasons": " | ".join(row["reasons"])})
    return metrics_path, rows_path


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Evaluate BO1 Duplicate Radar offline on annotated pairs")
    parser.add_argument("--manifest", type=Path, required=True)
    parser.add_argument("--image-root", type=Path, required=True)
    parser.add_argument("--scores", type=Path)
    parser.add_argument("--output-dir", type=Path)
    parser.add_argument("--strategy", choices=sorted(STRATEGIES), default="baseline")
    parser.add_argument("--validate-only", action="store_true")
    parser.add_argument("--infer-clip", action="store_true")
    parser.add_argument("--accept-compute", action="store_true")
    parser.add_argument("--max-pairs", type=int)
    args = parser.parse_args(argv)
    if args.infer_clip and (not args.accept_compute or args.max_pairs is None or not 1 <= args.max_pairs <= 120):
        parser.error("--infer-clip requires --accept-compute and --max-pairs 1..120")
    manifest = _load(args.manifest, PairManifest)
    images = validate_manifest(manifest, args.image_root)
    if args.validate_only:
        print(f"Validated {len(manifest.pairs)} pair(s); no inference or export.")
        return 0
    if args.scores is None or args.output_dir is None:
        parser.error("evaluation requires --scores and --output-dir")
    scores = _load(args.scores, ScoreManifest)
    validate_scores(manifest, scores, require_scores=not args.infer_clip)
    if args.infer_clip:
        scores = _infer_offline(manifest, scores, images, args.max_pairs)
    evaluation = evaluate(manifest, scores, strategy=args.strategy,
                          score_origin="clip_offline" if args.infer_clip else "precomputed")
    metrics_path, rows_path = _export(evaluation, args.output_dir)
    print(f"Evaluated {len(evaluation.rows)} pair(s); wrote {metrics_path.name} and {rows_path.name}.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
