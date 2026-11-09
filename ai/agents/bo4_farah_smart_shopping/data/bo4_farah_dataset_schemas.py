"""Dataset contracts, distinct from inference contracts and model scores."""

import math
from datetime import datetime
from typing import Annotated, Literal

from pydantic import ConfigDict, Field, JsonValue, field_validator, model_validator

from ..bo4_farah_schemas import BO4Contract, NonEmptyText


Category = Literal["tops", "bottoms", "dresses", "outerwear", "footwear", "bags", "accessories", "unknown"]
Split = Literal["train", "validation", "test"]
EntityType = Literal["item", "outfit", "pair"]
RedundancyLabel = Literal["identical_item", "near_duplicate", "visual_resemblance", "distinct", "uncertain"]
CompatibilityLabel = Literal["compatible", "incompatible", "context_dependent", "unjudgeable"]


def validate_json_metadata(value: object) -> object:
    """Reject non-JSON values and nonfinite floats instead of silently coercing them."""
    if value is None or type(value) in (str, bool, int):
        return value
    if type(value) is float and math.isfinite(value):
        return value
    if type(value) is list:
        for entry in value:
            validate_json_metadata(entry)
        return value
    if type(value) is dict and all(type(key) is str for key in value):
        for entry in value.values():
            validate_json_metadata(entry)
        return value
    raise ValueError("Metadata must contain only finite JSON values with string keys")


class DatasetContract(BO4Contract):
    model_config = ConfigDict(
        strict=True, extra="forbid", frozen=True, validate_default=True, revalidate_instances="always"
    )


class Provenance(DatasetContract):
    is_synthetic: bool
    source_reference: NonEmptyText | None = None
    notes: NonEmptyText | None = None


class RightsVerification(DatasetContract):
    status: Literal["unknown", "pending", "verified_for_scope", "restricted"] = "unknown"
    license_name: NonEmptyText | None = None
    evidence_reference: NonEmptyText | None = None
    permitted_scope: NonEmptyText | None = None
    verified_by: NonEmptyText | None = None

    @model_validator(mode="after")
    def require_evidence(self) -> "RightsVerification":
        if self.status == "verified_for_scope" and not all((
            self.evidence_reference, self.permitted_scope, self.verified_by,
        )):
            raise ValueError("Verified rights require evidence, a scope and a verifier")
        return self


class ResearchRecord(DatasetContract):
    source_dataset: NonEmptyText
    provenance: Provenance
    metadata: dict[str, JsonValue] = Field(default_factory=dict)
    split: Split | None = None
    split_origin: Literal["official", "generated"] | None = None

    @field_validator("metadata", mode="before")
    @classmethod
    def check_metadata(cls, value: object) -> object:
        if type(value) is not dict:
            raise ValueError("metadata must be a JSON object")
        return validate_json_metadata(value)

    @model_validator(mode="after")
    def check_split_origin(self) -> "ResearchRecord":
        if (self.split is None) != (self.split_origin is None):
            raise ValueError("A supplied split requires an explicit origin and vice versa")
        return self


class ItemReference(DatasetContract):
    source_dataset: NonEmptyText
    source_item_id: NonEmptyText


class DatasetItem(ResearchRecord):
    # Identifies a source observation, not a fabricated canonical product identity.
    source_item_id: NonEmptyText
    product_identity_id: NonEmptyText | None = None
    product_group_id: NonEmptyText | None = None
    # Only set for an explicitly attested cross-source linkage.
    cross_source_group_id: NonEmptyText | None = None
    image_path: NonEmptyText | None = None
    category: Category = "unknown"
    original_category: NonEmptyText | None = None


class OutfitRecord(ResearchRecord):
    outfit_id: NonEmptyText
    items: Annotated[tuple[ItemReference, ...], Field(min_length=1)]
    annotation_label: CompatibilityLabel | None = None

    @field_validator("items")
    @classmethod
    def unique_items(cls, value: tuple[ItemReference, ...]) -> tuple[ItemReference, ...]:
        if len(set(value)) != len(value):
            raise ValueError("An outfit must not repeat a source item")
        return value


class RedundancyPair(ResearchRecord):
    pair_id: NonEmptyText
    left: ItemReference
    right: ItemReference
    annotation_label: RedundancyLabel | None = None

    @model_validator(mode="after")
    def different_observations(self) -> "RedundancyPair":
        if self.left == self.right:
            raise ValueError("A pair requires two distinct source observations")
        return self


class AnnotationRecord(ResearchRecord):
    annotation_id: NonEmptyText
    task: Literal["redundancy", "compatibility"]
    target_id: NonEmptyText
    annotation_label: RedundancyLabel | CompatibilityLabel | None = None
    annotator_id: NonEmptyText | None = None
    explanation: NonEmptyText | None = None

    @model_validator(mode="after")
    def task_specific_label(self) -> "AnnotationRecord":
        allowed = (
            {"identical_item", "near_duplicate", "visual_resemblance", "distinct", "uncertain"}
            if self.task == "redundancy" else
            {"compatible", "incompatible", "context_dependent", "unjudgeable"}
        )
        if self.annotation_label is not None and self.annotation_label not in allowed:
            raise ValueError("Annotation label does not belong to this task")
        return self


class SplitAssignment(DatasetContract):
    source_dataset: NonEmptyText
    entity_type: EntityType
    record_id: NonEmptyText
    split: Split
    origin: Literal["official", "generated"]
    # Technical connectivity key, never used as product_identity_id.
    group_id: NonEmptyText


class DatasetManifest(DatasetContract):
    schema_version: Literal["bo4_farah_dataset_v1"] = "bo4_farah_dataset_v1"
    source_dataset: NonEmptyText
    source_version: NonEmptyText | None = None
    prepared_at: datetime
    item_count: Annotated[int, Field(ge=0)]
    outfit_count: Annotated[int, Field(ge=0)]
    pair_count: Annotated[int, Field(ge=0)]
    annotation_count: Annotated[int, Field(ge=0)]
    category_distribution: dict[Category, Annotated[int, Field(ge=0)]]
    missing_proportions: dict[str, Annotated[float, Field(ge=0, le=1, allow_inf_nan=False)] | None]
    split_strategy: Literal["official_preserved", "generated_connected_groups"]
    split_seed: int
    split_ratios: tuple[float, float, float] | None
    split_diagnostics: dict[str, JsonValue]
    provenance: tuple[Provenance, ...]
    rights: RightsVerification
    validation_error_count: Annotated[int, Field(ge=0)]
    validation_warning_count: Annotated[int, Field(ge=0)]
    validation_policy: dict[str, JsonValue]
    validation_passed: bool
    input_digest: NonEmptyText
    image_content_digest: NonEmptyText | None = None

    @field_validator("prepared_at")
    @classmethod
    def require_timezone(cls, value: datetime) -> datetime:
        if value.tzinfo is None or value.utcoffset() is None:
            raise ValueError("prepared_at must include a timezone")
        return value
