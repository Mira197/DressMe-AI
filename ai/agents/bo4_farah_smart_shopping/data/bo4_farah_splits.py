"""Deterministic splits of connected observations; official splits remain untouched."""

from collections import defaultdict
from collections.abc import Sequence
from dataclasses import dataclass
import hashlib
import json
import math
from typing import Literal

from pydantic import JsonValue

from .bo4_farah_dataset_schemas import (
    DatasetContract, DatasetItem, OutfitRecord, RedundancyPair, ResearchRecord, SplitAssignment,
)


RecordKey = tuple[str, str, str]


def record_key(record: ResearchRecord) -> RecordKey:
    if isinstance(record, DatasetItem):
        return ("item", record.source_dataset, record.source_item_id)
    if isinstance(record, OutfitRecord):
        return ("outfit", record.source_dataset, record.outfit_id)
    if isinstance(record, RedundancyPair):
        return ("pair", record.source_dataset, record.pair_id)
    raise ValueError("Unsupported split record")


@dataclass(frozen=True)
class SplitPlan:
    assignments: tuple[SplitAssignment, ...]
    strategy: Literal["official_preserved", "generated_connected_groups"]
    seed: int
    ratios: tuple[float, float, float] | None
    diagnostics: dict[str, JsonValue]
    records_digest: str


def input_digest(records: Sequence[DatasetContract]) -> str:
    """Canonical content digest; also covers metadata, labels and provenance."""
    payload = sorted((record.model_dump(mode="json") for record in records),
                     key=lambda value: json.dumps(value, sort_keys=True, ensure_ascii=True))
    return hashlib.sha256(json.dumps(payload, sort_keys=True, ensure_ascii=True,
                                     separators=(",", ":")).encode()).hexdigest()


def prepare_splits(
    items: Sequence[DatasetItem], outfits: Sequence[OutfitRecord] = (),
    pairs: Sequence[RedundancyPair] = (), *, seed: int,
    ratios: tuple[float, float, float],
) -> SplitPlan:
    """Group before allocation; refuse partial official splits or silent repartition.

    Ratios are caller-provided targets by connected-group hash, not guaranteed
    item counts. Connected components are indivisible. No label-aware reshuffling.
    """
    if type(seed) is not int:
        raise ValueError("seed must be an explicit integer")
    if len(ratios) != 3 or any(
        type(value) not in (float, int) or not math.isfinite(value) or value <= 0
        for value in ratios
    ) or not math.isclose(math.fsum(ratios), 1.0, abs_tol=1e-12, rel_tol=0):
        raise ValueError("Three positive finite ratios must sum to one")
    records = tuple(items) + tuple(outfits) + tuple(pairs)
    keys = [record_key(record) for record in records]
    if len(set(keys)) != len(keys):
        raise ValueError("Duplicate source record IDs prevent split preparation")
    by_key = dict(zip(keys, records))
    parent = {key: key for key in keys}

    def find(key: RecordKey) -> RecordKey:
        while parent[key] != key:
            parent[key] = parent[parent[key]]
            key = parent[key]
        return key

    def link(first: RecordKey, second: RecordKey) -> None:
        left, right = find(first), find(second)
        if left != right:
            parent[max(left, right)] = min(left, right)

    links: dict[tuple, RecordKey] = {}
    for item in items:
        key = record_key(item)
        attributes = [
            ("identity", item.source_dataset, item.product_identity_id),
            ("family", item.source_dataset, item.product_group_id),
            ("cross_source", item.cross_source_group_id),
            ("image_path", item.image_path),
        ]
        for attribute in attributes:
            if attribute[-1] is not None:
                if attribute in links:
                    link(key, links[attribute])
                else:
                    links[attribute] = key
    for record in tuple(outfits) + tuple(pairs):
        references = record.items if isinstance(record, OutfitRecord) else (record.left, record.right)
        for reference in references:
            target = ("item", reference.source_dataset, reference.source_item_id)
            if target not in by_key:
                raise ValueError("Outfit/pair references an unknown source item")
            link(record_key(record), target)
    groups: dict[RecordKey, list[RecordKey]] = {}
    for key in sorted(keys):
        groups.setdefault(find(key), []).append(key)
    group_ids = {
        root: "bo4_farah_group_" + hashlib.sha256(
            json.dumps(members, separators=(",", ":")).encode()
        ).hexdigest() for root, members in groups.items()
    }
    if any(record.split is not None for record in records):
        if not all(record.split is not None and record.split_origin == "official" for record in records):
            raise ValueError("Preassigned splits must be complete and official; no automatic repartition")
        strategy = "official_preserved"
        group_splits = None
    else:
        strategy = "generated_connected_groups"
        group_splits = {}
        for root, group_id in group_ids.items():
            # Stable hash: independent of Python hash randomization and input order.
            digest = hashlib.sha256(f"{seed}:{group_id}".encode()).digest()
            position = int.from_bytes(digest[:8], "big") / (1 << 64)
            group_splits[root] = (
                "train" if position < ratios[0] else
                "validation" if position < ratios[0] + ratios[1] else "test"
            )
    assignments = tuple(
        SplitAssignment(
            source_dataset=key[1], entity_type=key[0], record_id=key[2],
            split=by_key[key].split if group_splits is None else group_splits[find(key)],
            origin="official" if group_splits is None else "generated", group_id=group_ids[find(key)],
        ) for key in sorted(keys)
    )
    distributions = {split: {"items": 0, "outfits": 0, "pairs": 0, "categories": {}}
                     for split in ("train", "validation", "test")}
    group_presence = defaultdict(set)
    for assignment in assignments:
        group_presence[assignment.group_id].add(assignment.split)
        distribution = distributions[assignment.split]
        distribution[{"item": "items", "outfit": "outfits", "pair": "pairs"}[assignment.entity_type]] += 1
        if assignment.entity_type == "item":
            category = by_key[("item", assignment.source_dataset, assignment.record_id)].category
            distribution["categories"][category] = distribution["categories"].get(category, 0) + 1
    diagnostics = {
        "distributions": distributions, "connected_group_count": len(groups),
        "largest_group_records": max((len(group) for group in groups.values()), default=0),
        "empty_item_splits": [split for split, value in distributions.items() if not value["items"]],
        "groups_crossing_splits": sum(len(splits) > 1 for splits in group_presence.values()),
    }
    return SplitPlan(assignments, strategy, seed,
                     None if group_splits is None else tuple(float(value) for value in ratios),
                     diagnostics, input_digest(records))
