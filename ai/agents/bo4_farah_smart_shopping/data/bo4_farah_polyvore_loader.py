"""Read-only loader for the locally observed JSON/TXT/CSV Polyvore delivery.

Source records stay in memory; audit() returns aggregates only. No image guessing,
network, downloads, pickle, relabeling, deduplication or partition reshuffling.
"""

from collections import Counter
from dataclasses import dataclass, field
import csv
import json
from pathlib import Path
from typing import Literal, Mapping

from pydantic import JsonValue, ValidationError, model_validator

from .bo4_farah_dataset_schemas import (
    DatasetContract, DatasetItem, ItemReference, OutfitRecord, Provenance, Category,
)
from .bo4_farah_dataset_validator import BO4_ROOT, resolve_local_image


PARTITIONS = ("train", "valid", "test")


class PolyvoreMember(DatasetContract):
    item_id: str
    index: int


class PolyvoreOutfit(DatasetContract):
    set_id: str
    items: list[PolyvoreMember]

    @model_validator(mode="after")
    def valid_references(self):
        if not self.set_id or not self.items or any(not m.item_id or m.index < 1 for m in self.items):
            raise ValueError("Invalid source outfit references")
        if len({m.index for m in self.items}) != len(self.items):
            raise ValueError("Source outfit has duplicate member indices")
        return self


class PolyvoreMetadata(DatasetContract):
    category_id: str
    semantic_category: str
    title: str
    description: str
    url_name: str
    catgeories: str | list[JsonValue]
    related: str | list[JsonValue]


class PolyvoreFITB(DatasetContract):
    question: list[str]
    answers: list[str]
    blank_position: int

    @model_validator(mode="after")
    def nonempty(self):
        if not self.question or len(self.answers) != 4 or self.blank_position < 1:
            raise ValueError("Unexpected FITB structure")
        return self


class PolyvoreCompatibility(DatasetContract):
    source_label: Literal[0, 1]
    tokens: tuple[str, ...]
    source_line: int


def _read_json(path: Path):
    try:
        with path.open(encoding="utf-8-sig") as stream:
            return json.load(stream)
    except (ValueError, OSError, UnicodeError) as error:
        raise ValueError(f"Cannot parse {path.name}: {type(error).__name__}") from None


@dataclass
class PolyvoreBundle:
    root: Path
    provenance: Provenance
    outfits: dict[str, tuple[PolyvoreOutfit, ...]] = field(repr=False)
    metadata: dict[str, PolyvoreMetadata] = field(repr=False)
    categories: tuple[tuple[str, str, str], ...] = field(repr=False)
    compatibility: dict[str, tuple[PolyvoreCompatibility, ...]] = field(repr=False)
    fitb: dict[str, tuple[PolyvoreFITB, ...]] = field(repr=False)

    def lookup(self, split: str) -> dict[str, str]:
        return {row.set_id + "_" + str(member.index): member.item_id
                for row in self.outfits[split] for member in row.items}

    def dataset_items(self, split: str, *, image_paths: Mapping[str, str],
                      category_mapping: Mapping[str, Category]) -> tuple[DatasetItem, ...]:
        """Require explicit image/mapping evidence; catalogue IDs are not invented SKUs."""
        ids = sorted(set(self.lookup(split).values()))
        result = []
        for identifier in ids:
            metadata = self.metadata.get(identifier)
            semantic = None if metadata is None else metadata.semantic_category
            result.append(DatasetItem(
                source_dataset="polyvore_local", source_item_id=identifier,
                product_group_id=identifier, product_identity_id=None,
                image_path=image_paths.get(identifier), original_category=semantic,
                category=category_mapping.get(semantic, "unknown"),
                metadata={} if metadata is None else metadata.model_dump(mode="json"),
                provenance=self.provenance,
                split="validation" if split == "valid" else split, split_origin="official",
            ))
        return tuple(result)

    def outfit_records(self, split: str) -> tuple[OutfitRecord, ...]:
        """Existing BO4 schema rejects repeated item IDs; never silently remove them."""
        return tuple(OutfitRecord(
            source_dataset="polyvore_local", outfit_id=row.set_id,
            items=tuple(ItemReference(source_dataset="polyvore_local", source_item_id=m.item_id) for m in row.items),
            provenance=self.provenance, annotation_label=None,
            split="validation" if split == "valid" else split, split_origin="official",
        ) for row in self.outfits[split])

    def audit(self) -> dict[str, JsonValue]:
        report = {"partitions": {}, "overlaps": {}, "image_files": 0,
                  "metadata_records": len(self.metadata), "category_rows": len(self.categories)}
        ids = {}
        category_ids = {row[0] for row in self.categories}
        report["metadata_category_ids_unresolved"] = sum(m.category_id not in category_ids for m in self.metadata.values())
        report["semantic_categories"] = dict(sorted(Counter(m.semantic_category for m in self.metadata.values()).items()))
        category_definitions = {}
        for identifier, column_two, column_three in self.categories:
            category_definitions.setdefault(identifier, set()).add((column_two, column_three))
        report["category_ids_with_multiple_rows"] = sum(sum(r[0] == identifier for r in self.categories) > 1 for identifier in category_definitions)
        report["category_ids_with_conflicting_definitions"] = sum(len(v) > 1 for v in category_definitions.values())
        for split in PARTITIONS:
            outfits = self.outfits[split]
            lookup = self.lookup(split)
            ids[split] = set(lookup.values())
            source_sequences = {tuple(row.set_id + "_" + str(m.index) for m in row.items) for row in outfits}
            labels = Counter(); contradictions = unresolved = 0
            for question in self.compatibility[split]:
                labels[str(question.source_label)] += 1
                unresolved += sum(token not in lookup for token in question.tokens)
                contradictions += question.source_label == 0 and question.tokens in source_sequences
            fitb = Counter(); positions = Counter()
            for question in self.fitb[split]:
                fitb["unresolved_tokens"] += sum(token not in lookup for token in question.question + question.answers)
                sources = {token.rsplit("_", 1)[0] for token in question.question}
                if len(sources) != 1:
                    fitb["source_ambiguous"] += 1; continue
                target_token = next(iter(sources)) + "_" + str(question.blank_position)
                target = lookup.get(target_token)
                if target is None or question.answers.count(target_token) != 1:
                    fitb["target_unresolved_or_ambiguous"] += 1; continue
                positions[str(question.answers.index(target_token))] += 1
                fitb["resolved_questions"] += 1
                fitb["item_ambiguous_questions"] += sum(lookup.get(token) == target for token in question.answers) > 1
            report["partitions"][split] = {
                "outfits": len(outfits), "unique_items": len(ids[split]),
                "duplicate_outfit_ids": len(outfits) - len({row.set_id for row in outfits}),
                "repeated_item_occurrences": sum(len(row.items)-len({m.item_id for m in row.items}) for row in outfits),
                "missing_metadata": len(ids[split] - self.metadata.keys()),
                "compatibility_rows": len(self.compatibility[split]), "source_labels": dict(labels),
                "compatibility_unresolved_tokens": unresolved, "label_zero_matches_source": contradictions,
                "fitb": dict(fitb), "source_answer_positions_zero_based": dict(positions),
            }
        for index, first in enumerate(PARTITIONS):
            for second in PARTITIONS[index+1:]:
                report["overlaps"][first + "-" + second] = len(ids[first] & ids[second])
        report["image_files"] = sum(path.suffix.lower() in (".jpg", ".jpeg", ".png", ".webp")
                                    for path in self.root.rglob("*") if path.is_file())
        report["training_ready"] = False  # Images and rights need an independent validation.
        return report


def load_polyvore(root: Path, *, provenance: Provenance) -> PolyvoreBundle:
    """Load all eleven observed files, retaining source splits and labels verbatim."""
    root = Path(root).resolve()
    if not root.is_relative_to(BO4_ROOT) or not root.is_dir():
        raise ValueError("Local Polyvore directory must exist inside BO4")
    def path(name):
        candidate = resolve_local_image("bo4_farah_" + name, root)
        if not candidate.is_file():
            raise ValueError("Missing required file: bo4_farah_" + name)
        return candidate
    outfits = {}; fitb = {}; compatibility = {}
    try:
        for split in PARTITIONS:
            outfits[split] = tuple(PolyvoreOutfit.model_validate(row) for row in _read_json(path(split + ".json")))
            fitb[split] = tuple(PolyvoreFITB.model_validate(row) for row in _read_json(path("fill_in_blank_" + split + ".json")))
            questions = []
            with path("compatibility_" + split + ".txt").open(encoding="utf-8-sig") as stream:
                for number, line in enumerate(stream, 1):
                    tokens = line.split()
                    if not tokens or tokens[0] not in ("0", "1") or len(tokens) < 3:
                        raise ValueError("Invalid compatibility row")
                    questions.append(PolyvoreCompatibility(source_label=int(tokens[0]), tokens=tuple(tokens[1:]), source_line=number))
            compatibility[split] = tuple(questions)
        raw = _read_json(path("polyvore_item_metadata.json"))
        if not isinstance(raw, dict):
            raise ValueError("Metadata must be an item-ID keyed JSON object")
        metadata = {key: PolyvoreMetadata.model_validate(value) for key, value in raw.items()}
        with path("categories.csv").open(encoding="utf-8-sig", newline="") as stream:
            rows = tuple(tuple(row) for row in csv.reader(stream))
        if any(len(row) != 3 or not row[0].isdigit() for row in rows):
            raise ValueError("Expected observed headerless three-column category table")
    except (ValidationError, TypeError, KeyError) as error:
        raise ValueError("Unexpected Polyvore schema: " + type(error).__name__) from None
    return PolyvoreBundle(root, provenance, outfits, metadata, rows, compatibility, fitb)
