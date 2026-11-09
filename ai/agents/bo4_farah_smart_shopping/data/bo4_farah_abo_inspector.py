"""Safe streaming inspection of the observed ABO listing TAR/JSONL.GZ format."""

from collections import Counter, defaultdict
import gzip
import json
from pathlib import Path, PurePosixPath, PureWindowsPath
import tarfile

from .bo4_farah_dataset_validator import BO4_ROOT


# Conservative candidate selection from observed product_type values. Not an
# empirical validation of coverage; generic ACCESSORY/BAG remain ambiguous.
APPAREL_TYPES = frozenset({"APPAREL", "SHIRT", "PANTS", "DRESS", "SWEATER", "OUTERWEAR",
                          "SALWAR_SUIT_SET", "LEHENGA_CHOLI_SET", "TRACK_SUIT", "OVERALLS",
                          "WAIST_CINCHER", "CHILDRENS_COSTUME"})
FOOTWEAR_TYPES = frozenset({"SHOES", "SANDAL", "BOOT"})
FASHION_ACCESSORY_TYPES = frozenset({"HANDBAG", "TOTE_BAG", "SUNGLASSES", "NECKTIE", "SUSPENDER",
                                    "RING", "FASHIONRING", "JEWELRY_SET", "JEWELRY", "CHARM",
                                    "NECKLACE", "BRACELET", "EARRING", "EARMUFF"})


def safe_member(member: tarfile.TarInfo) -> bool:
    name = member.name
    return not (PurePosixPath(name).is_absolute() or PureWindowsPath(name).drive
                or ".." in PurePosixPath(name).parts or "\\" in name or ":" in name
                or member.issym() or member.islnk() or member.isdev() or member.isfifo())


def iter_abo_listings(path: Path, *, max_line_bytes: int = 8 * 1024 * 1024):
    """No extraction: reject unsafe inventory before opening any member payload."""
    path = Path(path).resolve()
    if not path.is_relative_to(BO4_ROOT) or not path.is_file():
        raise ValueError("ABO archive must be a local file inside BO4")
    with tarfile.open(path, "r:*") as archive:
        members = archive.getmembers()
        if any(not safe_member(member) for member in members):
            raise ValueError("Unsafe archive inventory; no contents read")
        for member in members:
            if not member.isfile() or not member.name.endswith(".json.gz"):
                continue
            if member.size > 256 * 1024 * 1024:
                raise ValueError("Archive member exceeds inspection resource limit")
            with archive.extractfile(member) as raw, gzip.GzipFile(fileobj=raw) as stream:
                consumed = 0
                while True:
                    line = stream.readline(max_line_bytes + 1)
                    if not line:
                        break
                    consumed += len(line)
                    if len(line) > max_line_bytes or consumed > 1024 * 1024 * 1024:
                        raise ValueError("Decompressed inspection resource limit exceeded")
                    try:
                        row = json.loads(line)
                    except (ValueError, UnicodeError):
                        raise ValueError("Invalid ABO JSONL record") from None
                    if not isinstance(row, dict) or not isinstance(row.get("item_id"), str):
                        raise ValueError("Unexpected ABO product identity schema")
                    types = row.get("product_type")
                    others = row.get("other_image_id", [])
                    if not isinstance(types, list) or any(not isinstance(t, dict) or not isinstance(t.get("value"), str) for t in types):
                        raise ValueError("Unexpected ABO product_type structure")
                    if not isinstance(others, list) or any(not isinstance(value, str) for value in others):
                        raise ValueError("Unexpected ABO image-ID list")
                    if row.get("main_image_id") is not None and not isinstance(row["main_image_id"], str):
                        raise ValueError("Unexpected ABO main image ID")
                    yield row


def inspect_abo(path: Path) -> dict:
    """Return category/identity/multi-view reference counts, never raw products."""
    if not Path(path).is_file():
        return {"present": False, "training_ready": False}
    counts = Counter(); types = Counter(); selected = Counter(); identities = set()
    shared_images = defaultdict(set)
    candidate_multi = Counter()
    selected_ids = defaultdict(set)
    selected_multi_ids = defaultdict(set)
    for row in iter_abo_listings(path):
        counts["records"] += 1
        counts["duplicate_identity_records"] += row["item_id"] in identities
        identities.add(row["item_id"])
        values = {value["value"] for value in row["product_type"]}
        types.update(values)
        selection = ("apparel" if values & APPAREL_TYPES else
                     "footwear" if values & FOOTWEAR_TYPES else
                     "fashion_accessory" if values & FASHION_ACCESSORY_TYPES else None)
        images = set(row.get("other_image_id", []))
        if row.get("main_image_id"):
            images.add(row["main_image_id"])
        images.discard("")
        counts["records_multi_image_refs"] += len(images) >= 2
        counts["records_single_image_ref"] += len(images) == 1
        counts["records_without_image_ref"] += not images
        if selection:
            selected[selection] += 1
            candidate_multi[selection] += len(images) >= 2
            selected_ids[selection].add(row["item_id"])
            if len(images) >= 2:
                selected_multi_ids[selection].add(row["item_id"])
            for image in images:
                shared_images[image].add(row["item_id"])
    return {"present": True, "counts": dict(counts), "unique_product_ids": len(identities),
            "observed_candidate_product_types": {key: types[key] for key in sorted(APPAREL_TYPES | FOOTWEAR_TYPES | FASHION_ACCESSORY_TYPES) if types[key]},
            "candidate_records": dict(selected), "candidate_multi_image_records": dict(candidate_multi),
            "candidate_unique_product_ids": {key: len(value) for key, value in selected_ids.items()},
            "candidate_unique_ids_with_multi_image_record": {key: len(value) for key, value in selected_multi_ids.items()},
            "candidate_fraction": sum(selected.values()) / counts["records"] if counts["records"] else None,
            "candidate_image_ids_shared_by_products": sum(len(ids) > 1 for ids in shared_images.values()),
            "distinct_product_types": len(types), "image_bytes_validated": False,
            "training_ready": False, "notes": "Reference multiplicity is not proof of distinct decoded views or quasi-duplicates"}
