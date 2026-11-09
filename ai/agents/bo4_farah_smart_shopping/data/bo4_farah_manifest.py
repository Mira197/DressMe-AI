"""Observed dataset inventory and explicit rights status; no implicit authorization."""

from collections import Counter
from collections.abc import Sequence
from dataclasses import asdict
from datetime import datetime
import hashlib
import json

from .bo4_farah_dataset_schemas import (
    AnnotationRecord, DatasetItem, DatasetManifest, OutfitRecord, RedundancyPair, RightsVerification,
)
from .bo4_farah_dataset_validator import ValidationReport
from .bo4_farah_splits import SplitPlan, input_digest


def build_manifest(
    items: Sequence[DatasetItem], outfits: Sequence[OutfitRecord] = (),
    pairs: Sequence[RedundancyPair] = (), annotations: Sequence[AnnotationRecord] = (),
    *, source_dataset: str, source_version: str | None, prepared_at: datetime,
    split_plan: SplitPlan, validation: ValidationReport,
    rights: RightsVerification | None = None,
) -> DatasetManifest:
    """Return a manifest in memory; include failures rather than deleting records.

    Explicit preparation timestamp keeps the function reproducible. An empty
    denominator yields None, not a fictional zero missing-data proportion.
    Rights are unknown unless a caller supplies a documented verification.
    """
    records = tuple(items) + tuple(outfits) + tuple(pairs) + tuple(annotations)
    if any(record.source_dataset != source_dataset for record in records):
        raise ValueError("One manifest covers one source; prepare cross-source inventories separately")
    if split_plan.records_digest != input_digest(tuple(items) + tuple(outfits) + tuple(pairs)):
        raise ValueError("Split plan was prepared from different records")
    digest = input_digest(records + split_plan.assignments)
    if validation.input_digest != digest:
        raise ValueError("Validation report does not cover these exact records and assignments")
    missing = {
        "items.image_path": sum(item.image_path is None for item in items) / len(items) if items else None,
        "items.product_identity_id": sum(item.product_identity_id is None for item in items) / len(items) if items else None,
        "items.original_category": sum(item.original_category is None for item in items) / len(items) if items else None,
        "items.category_unknown": sum(item.category == "unknown" for item in items) / len(items) if items else None,
        "items.metadata_empty": sum(not item.metadata for item in items) / len(items) if items else None,
        "outfits.annotation_label": sum(record.annotation_label is None for record in outfits) / len(outfits) if outfits else None,
        "pairs.annotation_label": sum(record.annotation_label is None for record in pairs) / len(pairs) if pairs else None,
        "annotations.annotation_label": sum(record.annotation_label is None for record in annotations) / len(annotations) if annotations else None,
    }
    image_digest = None
    if validation.image_hashes:
        payload = sorted((source, identifier, value) for (source, identifier), value in validation.image_hashes.items())
        image_digest = hashlib.sha256(json.dumps(payload, separators=(",", ":")).encode()).hexdigest()
    return DatasetManifest(
        source_dataset=source_dataset, source_version=source_version, prepared_at=prepared_at,
        item_count=len(items), outfit_count=len(outfits), pair_count=len(pairs), annotation_count=len(annotations),
        category_distribution=dict(sorted(Counter(item.category for item in items).items())),
        missing_proportions=missing, split_strategy=split_plan.strategy,
        split_seed=split_plan.seed, split_ratios=split_plan.ratios,
        split_diagnostics=split_plan.diagnostics,
        provenance=tuple(sorted(set(record.provenance for record in records), key=lambda value: value.model_dump_json())),
        rights=RightsVerification() if rights is None else rights,
        validation_error_count=validation.error_count, validation_warning_count=validation.warning_count,
        validation_policy=asdict(validation.policy), validation_passed=validation.is_valid,
        input_digest=digest, image_content_digest=image_digest,
    )
