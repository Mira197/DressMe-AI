"""Build a real BO1 pair manifest from explicitly verified human intake only.

This module never opens CLIP, Qdrant or SQLite. It does not infer identities or rights.
"""

from __future__ import annotations

import argparse
import json
from pathlib import Path
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, model_validator

from ai.bo1_aya.bo1_aya_database import BO1_ROOT
from ai.bo1_aya.bo1_aya_duplicate_eval import (
    PairAnnotation, PairManifest, ReferenceLabel, Split, validate_manifest,
)


class IntakeModel(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)


class Photo(IntakeModel):
    """One authorized photograph; product_id is a human-assigned pseudonym."""

    product_id: str = Field(min_length=1)
    photo_id: str = Field(min_length=1)
    image: str = Field(min_length=1)
    category: str = Field(min_length=1)
    view_angle: str = Field(min_length=1)
    provenance: str = Field(min_length=1)
    rights: Literal["unverified", "authorized_for_evaluation"] = "unverified"
    rights_evidence: str | None = None
    identity_evidence: str | None = None
    identity_verified: bool = False
    rights_verified: bool = False
    human_validation_status: Literal["pending", "validated"] = "pending"
    split: Split | None = None


class PhotoInventory(IntakeModel):
    schema_version: Literal[1] = 1
    photos: list[Photo] = Field(default_factory=list)


class PairDraft(IntakeModel):
    """Human pair label; pending drafts are never exported."""

    pair_id: str = Field(min_length=1, pattern=r"^[A-Za-z0-9_-]+$")
    photo_id_a: str = Field(min_length=1)
    photo_id_b: str = Field(min_length=1)
    reference_label: ReferenceLabel | None = None
    annotation_status: Literal["pending", "validated"] = "pending"
    annotation_note: str | None = None
    annotator_1_label: ReferenceLabel | None = None
    annotator_2_label: ReferenceLabel | None = None
    adjudication_note: str | None = None


class PairDrafts(IntakeModel):
    schema_version: Literal[1] = 1
    pairs: list[PairDraft] = Field(default_factory=list)


def build_manifest(inventory: PhotoInventory, drafts: PairDrafts, image_root: Path) -> PairManifest:
    """Fail closed on contradictions; exclude only explicitly pending pair drafts."""
    by_photo: dict[str, Photo] = {}
    by_image: set[str] = set()
    product_splits: dict[str, Split] = {}
    product_categories: dict[str, str] = {}
    for photo in inventory.photos:
        if photo.photo_id in by_photo or photo.image in by_image:
            raise ValueError("duplicate photo ID or image path")
        by_photo[photo.photo_id] = photo
        by_image.add(photo.image)
        if photo.split is not None:
            if photo.product_id in product_splits and product_splits[photo.product_id] != photo.split:
                raise ValueError("product identity leaks across partitions")
            product_splits[photo.product_id] = photo.split
        if photo.product_id in product_categories and product_categories[photo.product_id] != photo.category:
            raise ValueError("one product identity has contradictory categories")
        product_categories[photo.product_id] = photo.category

    seen_ids: set[str] = set()
    seen_pairs: set[frozenset[str]] = set()
    completed: list[PairAnnotation] = []
    for draft in drafts.pairs:
        if draft.pair_id in seen_ids:
            raise ValueError("duplicate pair ID")
        seen_ids.add(draft.pair_id)
        photo_pair = frozenset((draft.photo_id_a, draft.photo_id_b))
        if len(photo_pair) != 2 or photo_pair in seen_pairs:
            raise ValueError("duplicate or identical image pair")
        seen_pairs.add(photo_pair)
        if draft.annotation_status == "pending":
            continue
        if draft.photo_id_a not in by_photo or draft.photo_id_b not in by_photo:
            raise ValueError("validated pair references a missing photo")
        a, b = by_photo[draft.photo_id_a], by_photo[draft.photo_id_b]
        for photo in (a, b):
            if (photo.human_validation_status != "validated" or not photo.identity_verified
                    or not photo.rights_verified or photo.rights != "authorized_for_evaluation"
                    or not photo.rights_evidence or not photo.identity_evidence):
                raise ValueError("photo identity, rights and human validation are required")
            if photo.split is None:
                raise ValueError("validated photo needs a calibration/test split")
        if a.split != b.split:
            raise ValueError("both photos in a pair must share one split")
        if draft.reference_label is None or not draft.annotation_note:
            raise ValueError("validated pair needs a reference label and annotation note")
        if draft.annotator_1_label is None or draft.annotator_2_label is None:
            raise ValueError("validated pair needs two human annotations")
        if (draft.annotator_1_label != draft.annotator_2_label and not draft.adjudication_note):
            raise ValueError("disagreeing annotations require adjudication")
        if (draft.reference_label not in (draft.annotator_1_label, draft.annotator_2_label)
                and not draft.adjudication_note):
            raise ValueError("final label needs annotation or adjudication evidence")
        completed.append(PairAnnotation(
            pair_id=draft.pair_id, image_a=a.image, image_b=b.image,
            source_a=a.provenance, source_b=b.provenance,
            rights_a=a.rights, rights_b=b.rights,
            rights_evidence_a=a.rights_evidence, rights_evidence_b=b.rights_evidence,
            identity_group_a=a.product_id, identity_group_b=b.product_id,
            product_id_a=a.product_id, product_id_b=b.product_id,
            category_a=a.category, category_b=b.category,
            reference_label=draft.reference_label, split=a.split,
            annotation_note=draft.annotation_note,
            annotator_1_label=draft.annotator_1_label,
            annotator_2_label=draft.annotator_2_label,
            adjudication_note=draft.adjudication_note, synthetic=False,
        ))
    manifest = PairManifest(pairs=completed)  # Refuses an empty real benchmark.
    validate_manifest(manifest, image_root)
    return manifest


def _bo1_path(value: str, *, output: bool = False) -> Path:
    path = Path(value).resolve()
    if not path.is_relative_to(BO1_ROOT.resolve()):
        raise ValueError("workflow paths must remain inside ai/bo1_aya")
    if output and (not path.name.startswith("bo1_aya_") or path.suffix != ".json"):
        raise ValueError("output must be a bo1_aya_*.json file")
    return path


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--inventory", required=True)
    parser.add_argument("--annotations", required=True)
    parser.add_argument("--image-root", required=True)
    parser.add_argument("--output", required=True)
    args = parser.parse_args(argv)
    inventory_path = _bo1_path(args.inventory)
    annotations_path = _bo1_path(args.annotations)
    image_root = _bo1_path(args.image_root)
    output = _bo1_path(args.output, output=True)
    inventory = PhotoInventory.model_validate_json(inventory_path.read_text(encoding="utf-8"))
    drafts = PairDrafts.model_validate_json(annotations_path.read_text(encoding="utf-8"))
    manifest = build_manifest(inventory, drafts, image_root)
    with output.open("x", encoding="utf-8") as stream:
        json.dump(manifest.model_dump(mode="json"), stream, indent=2, ensure_ascii=False)
        stream.write("\n")
    print(f"Validated real pairs: {len(manifest.pairs)}; output: {output.name}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
