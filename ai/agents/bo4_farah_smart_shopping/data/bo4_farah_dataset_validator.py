"""Read-only dataset validation: report defects and leakage, never delete data."""

from collections import defaultdict
from collections.abc import Mapping, Sequence
from dataclasses import dataclass
import hashlib
from pathlib import Path, PureWindowsPath
from typing import Literal

from pydantic import ValidationError

from .bo4_farah_dataset_schemas import (
    AnnotationRecord, DatasetItem, ItemReference, OutfitRecord, RedundancyPair, ResearchRecord, SplitAssignment,
)
from .bo4_farah_splits import input_digest, record_key


BO4_ROOT = Path(__file__).resolve().parents[1]


@dataclass(frozen=True)
class ValidationPolicy:
    require_images: bool = True
    require_product_disjoint: bool = True
    require_linked_records_same_split: bool = True


@dataclass(frozen=True)
class ValidationIssue:
    code: str
    severity: Literal["error", "warning"]
    record_reference: str
    message: str


@dataclass(frozen=True)
class ValidationReport:
    issues: tuple[ValidationIssue, ...]
    image_hashes: dict[tuple[str, str], str]
    input_digest: str | None
    dataset_root: str
    policy: ValidationPolicy

    @property
    def error_count(self) -> int:
        return sum(issue.severity == "error" for issue in self.issues)

    @property
    def warning_count(self) -> int:
        return sum(issue.severity == "warning" for issue in self.issues)

    @property
    def is_valid(self) -> bool:
        return self.error_count == 0


def validate_records(
    rows: Sequence[Mapping[str, object]], *, record_type: type[ResearchRecord]
) -> tuple[tuple[ResearchRecord, ...], tuple[ValidationIssue, ...]]:
    """Parse explicitly supplied generic records and retain every row error."""
    accepted: list[ResearchRecord] = []
    issues: list[ValidationIssue] = []
    for index, row in enumerate(rows):
        try:
            accepted.append(record_type.model_validate(dict(row)))
        except (ValidationError, ValueError, TypeError) as error:
            issues.append(ValidationIssue("schema_validation", "error", f"row:{index}", str(error)))
    return tuple(accepted), tuple(issues)


def resolve_local_image(image_path: str, dataset_root: Path) -> Path:
    """Require a relative local path without traversal, resolving symlinks safely."""
    windows = PureWindowsPath(image_path)
    parts = image_path.replace("\\", "/").split("/")
    if windows.drive or windows.root or Path(image_path).is_absolute() or ":" in image_path or ".." in parts:
        raise ValueError("Image path must be relative, local and without parent traversal")
    path = dataset_root.joinpath(*parts).resolve()
    if not path.is_relative_to(dataset_root):
        raise ValueError("Resolved image path escapes the dataset root")
    return path


def validate_dataset(
    items: Sequence[DatasetItem], outfits: Sequence[OutfitRecord] = (),
    pairs: Sequence[RedundancyPair] = (), annotations: Sequence[AnnotationRecord] = (),
    *, dataset_root: Path, assignments: Sequence[SplitAssignment],
    policy: ValidationPolicy = ValidationPolicy(),
) -> ValidationReport:
    """Check contracts, local images, references and cross-split overlap.

    IDs are source-scoped. Unknown identities prevent a proof of product
    disjunction and are reported as warnings, never replaced by invented IDs.
    SHA256 detects exact content duplicates, not visually similar variants.
    """
    if str(dataset_root).startswith(("\\\\", "//")):
        raise ValueError("Network dataset roots are forbidden")
    root = Path(dataset_root).resolve()
    if not root.is_relative_to(BO4_ROOT) or not root.is_dir():
        raise ValueError("Dataset root must be an existing local directory inside BO4")
    issues: list[ValidationIssue] = []

    def add(code: str, reference: object, message: str,
            severity: Literal["error", "warning"] = "error") -> None:
        issues.append(ValidationIssue(code, severity, str(reference), message))

    # Validate again even if model_construct/model_copy bypassed the schema.
    all_records = tuple(items) + tuple(outfits) + tuple(pairs) + tuple(annotations)
    for record in all_records + tuple(assignments):
        try:
            type(record).model_validate({field: getattr(record, field) for field in type(record).model_fields})
        except (ValidationError, ValueError, TypeError) as error:
            add("schema_validation", type(record).__name__, str(error))
    if issues:
        return ValidationReport(tuple(issues), {}, None, str(root), policy)
    records = tuple(items) + tuple(outfits) + tuple(pairs)
    by_key = {}
    for record in records:
        key = record_key(record)
        if key in by_key:
            add("duplicate_identifier", key, "Duplicate source-scoped record ID")
        by_key[key] = record
    seen_annotations = set()
    for annotation in annotations:
        key = (annotation.source_dataset, annotation.annotation_id)
        if key in seen_annotations:
            add("duplicate_identifier", key, "Duplicate annotation ID")
        seen_annotations.add(key)
    split_by_key = {}
    origin_by_key = {}
    assignment_groups = defaultdict(set)
    for assignment in assignments:
        key = (assignment.entity_type, assignment.source_dataset, assignment.record_id)
        if key in split_by_key:
            add("duplicate_assignment", key, "Multiple split assignments for one record")
        split_by_key[key] = assignment.split
        origin_by_key[key] = assignment.origin
        assignment_groups[assignment.group_id].add(assignment.split)
        record = by_key.get(key)
        if record is None:
            add("unknown_assignment", key, "Assignment references no supplied record")
        elif record.split is not None and (
            assignment.split != record.split or assignment.origin != record.split_origin
        ):
            add("split_changed", key, "Assignment must preserve the supplied split and origin")
    for key in by_key:
        if key not in split_by_key:
            add("missing_assignment", key, "Record has no split assignment")
    overlap_severity = "error" if policy.require_product_disjoint else "warning"
    for group, splits in assignment_groups.items():
        if len(splits) > 1:
            add("group_leakage", group, f"Connected group occurs in {sorted(splits)}", overlap_severity)

    def check_references(key: tuple[str, str, str], references: Sequence[ItemReference]) -> None:
        for reference in references:
            target = ("item", reference.source_dataset, reference.source_item_id)
            if target not in by_key:
                add("missing_item_reference", key, f"Unknown source item: {target}")
            elif (key in split_by_key and target in split_by_key
                  and split_by_key[key] != split_by_key[target]):
                add("linked_record_leakage", key, f"Linked item {target} belongs to another split",
                    "error" if policy.require_linked_records_same_split else "warning")
    for outfit in outfits:
        check_references(record_key(outfit), outfit.items)
    for pair in pairs:
        check_references(record_key(pair), (pair.left, pair.right))
    for annotation in annotations:
        target = ("pair" if annotation.task == "redundancy" else "outfit",
                  annotation.source_dataset, annotation.target_id)
        if target not in by_key:
            add("missing_annotation_target", annotation.annotation_id, f"Unknown target: {target}")
        elif annotation.split is not None and (
            annotation.split != split_by_key.get(target)
            or annotation.split_origin != origin_by_key.get(target)
        ):
            add("annotation_split_mismatch", annotation.annotation_id, "Annotation split/origin differs from its target")

    shared = defaultdict(set)
    image_hashes = {}
    for item in items:
        key = record_key(item)
        split = split_by_key.get(key)
        if item.category == "unknown":
            add("unknown_category", key, "No validated category mapping is available", "warning")
        if item.product_identity_id is None:
            add("identity_unavailable", key, "Product disjunction cannot be fully verified", "warning")
        for group in (
            ("identity", item.source_dataset, item.product_identity_id),
            ("product_group", item.source_dataset, item.product_group_id),
            ("cross_source_group", item.cross_source_group_id),
        ):
            if group[-1] is not None and split is not None:
                shared[group].add(split)
        if item.image_path is None:
            add("image_path_missing", key, "Image reference is unknown",
                "error" if policy.require_images else "warning")
            continue
        try:
            path = resolve_local_image(item.image_path, root)
        except (ValueError, OSError, RuntimeError) as error:
            add("unsafe_image_path", key, str(error))
            continue
        if not path.is_file():
            add("image_file_missing", key, "Referenced local image is not a file")
            continue
        try:
            from PIL import Image

            with Image.open(path) as image:
                image.verify()
            with Image.open(path) as image:
                image.load()
            with path.open("rb") as stream:
                digest = hashlib.file_digest(stream, "sha256").hexdigest()
            image_hashes[(item.source_dataset, item.source_item_id)] = digest
            if split is not None:
                shared[("image_content", digest)].add(split)
        except (OSError, ValueError, Image.DecompressionBombError) as error:
            add("invalid_image_file", key, str(error))
    for group, splits in shared.items():
        if len(splits) > 1:
            add(group[0] + "_leakage", group, f"Shared data occurs in {sorted(splits)}", overlap_severity)
    return ValidationReport(tuple(issues), image_hashes,
                            input_digest(all_records + tuple(assignments)), str(root), policy)
