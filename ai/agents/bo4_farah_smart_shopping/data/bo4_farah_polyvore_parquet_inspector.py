"""Local aggregate Parquet inspection and optional bounded image extraction.

Only embedded image bytes are used. Paths stored in the dataset are never opened.
No network, model imports, pickle, dataset mutation or automatic downloads.
"""

import hashlib
import io
import json
from pathlib import Path
import shutil

from .bo4_farah_dataset_validator import BO4_ROOT


def _local(path: Path) -> Path:
    if str(path).startswith(("\\\\", "//")):
        raise ValueError("Network paths are forbidden")
    resolved = Path(path).resolve()
    if not resolved.is_relative_to(BO4_ROOT):
        raise ValueError("Path must remain inside BO4")
    return resolved


def _hash(path: Path) -> str:
    with path.open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()


def _decode(value):
    """Return validated embedded bytes and format, or a bounded diagnostic code."""
    from PIL import Image

    blob = value.get("bytes") if isinstance(value, dict) else value
    if not isinstance(blob, bytes) or not blob:
        return None, None, "missing_embedded_bytes"
    if len(blob) > 32 * 1024 * 1024:
        return None, None, "image_resource_limit"
    try:
        with Image.open(io.BytesIO(blob)) as image:
            image.verify()
        with Image.open(io.BytesIO(blob)) as image:
            image.load()
            image_format = image.format
        if image_format not in ("JPEG", "PNG", "WEBP", "BMP", "GIF", "TIFF"):
            return None, None, "unsupported_image_format"
        return blob, image_format, None
    except (OSError, ValueError, Image.DecompressionBombError):
        return None, None, "invalid_image_bytes"


def inspect_parquet(path: Path) -> dict:
    """Inspect actual columns and image payloads; output contains no record IDs."""
    path = _local(path)
    if not path.is_file():
        return {"present": False, "status": "parquet_absent"}
    try:
        import pyarrow.parquet as pq

        parquet = pq.ParquetFile(path)
    except (ImportError, OSError, ValueError) as error:
        return {"present": True, "status": "parquet_unreadable", "error_type": type(error).__name__}
    before = _hash(path)
    names = parquet.schema_arrow.names
    report = {
        "present": True, "status": "inspected", "source_bytes": path.stat().st_size,
        "source_sha256": before, "rows": parquet.metadata.num_rows,
        "row_groups": parquet.metadata.num_row_groups,
        "columns": [{"name": field.name, "type": str(field.type)} for field in parquet.schema_arrow],
        "has_item_id": "item_id" in names, "has_set_id": "set_id" in names,
        "readable_images": 0, "image_errors": {}, "image_formats": {},
    }
    identifiers = set()
    missing_ids = duplicate_ids = 0
    columns = [name for name in ("item_id", "image") if name in names]
    if columns:
        for batch in parquet.iter_batches(batch_size=64, columns=columns):
            for row in batch.to_pylist():
                identifier = row.get("item_id")
                if not isinstance(identifier, str) or not identifier:
                    missing_ids += 1
                else:
                    duplicate_ids += identifier in identifiers
                    identifiers.add(identifier)
                if "image" in row:
                    blob, image_format, error = _decode(row["image"])
                    if error:
                        report["image_errors"][error] = report["image_errors"].get(error, 0) + 1
                    else:
                        report["readable_images"] += 1
                        report["image_formats"][image_format] = report["image_formats"].get(image_format, 0) + 1
    report.update(unique_item_ids=len(identifiers), duplicate_item_id_occurrences=duplicate_ids,
                  missing_item_id_rows=missing_ids if "item_id" in names else report["rows"])
    parent = path.parent
    report["historical_links"] = {}
    validation = parent / "bo4_farah_valid.json"
    if validation.is_file():
        with _local(validation).open(encoding="utf-8-sig") as stream:
            outfits = json.load(stream)
        historical = {m["item_id"] for outfit in outfits for m in outfit["items"]}
        lookup = {outfit["set_id"] + "_" + str(m["index"]): m["item_id"] for outfit in outfits for m in outfit["items"]}
        report["historical_links"]["validation"] = {
            "outfits": len(outfits), "unique_items": len(historical),
            "matched_items": len(historical & identifiers),
            "historical_items_without_parquet": len(historical - identifiers),
            "parquet_items_outside_validation": len(identifiers - historical),
        }
        fitb_path = parent / "bo4_farah_fill_in_blank_valid.json"
        if fitb_path.is_file():
            with _local(fitb_path).open(encoding="utf-8-sig") as stream:
                questions = json.load(stream)
            tokens = [t for q in questions for key in ("question", "answers") for t in q[key]]
            report["historical_links"]["fitb"] = {
                "questions": len(questions), "reference_occurrences": len(tokens),
                "references_linked_to_parquet": sum(lookup.get(t) in identifiers for t in tokens),
                "unresolved_references": sum(lookup.get(t) not in identifiers for t in tokens),
            }
    metadata_path = parent / "bo4_farah_polyvore_item_metadata.json"
    if metadata_path.is_file():
        with _local(metadata_path).open(encoding="utf-8-sig") as stream:
            metadata = json.load(stream)
        report["historical_links"]["metadata"] = {
            "matched_item_ids": len(identifiers & metadata.keys()),
            "missing_metadata": len(identifiers - metadata.keys()),
        }
    report["source_unchanged"] = _hash(path) == before
    if not report["source_unchanged"]:
        raise ValueError("Source changed during inspection")
    return report


def extract_micro_sample(path: Path, output: Path, *, limit: int = 10) -> dict:
    """Write up to ten decodable images and an index into a new BO4 directory.

    Preserve source item_id only in the local index, never in returned diagnostics.
    A stored image path is not trusted or used as an identity or local filename.
    """
    path, output = _local(path), _local(output)
    if type(limit) is not int or not 1 <= limit <= 10:
        raise ValueError("Micro-sample limit must be between one and ten")
    if not output.name.startswith("bo4_farah_") or output.exists():
        raise ValueError("Output must be a new bo4_farah_ directory; no overwrite")
    import pyarrow.parquet as pq

    parquet = pq.ParquetFile(path)
    if not {"item_id", "image"} <= set(parquet.schema_arrow.names):
        return {"extracted": 0, "reason": "required_image_or_item_id_column_absent"}
    before = _hash(path)
    selected, seen = [], set()
    row_number = 0
    for batch in parquet.iter_batches(batch_size=16, columns=["item_id", "image"]):
        for row in batch.to_pylist():
            identifier = row["item_id"]
            blob, image_format, error = _decode(row["image"])
            if not error and isinstance(identifier, str) and identifier and identifier not in seen:
                selected.append((row_number, identifier, blob, image_format))
                seen.add(identifier)
            row_number += 1
            if len(selected) == limit:
                break
        if len(selected) == limit:
            break
    if not selected:
        return {"extracted": 0, "reason": "no_readable_embedded_images_with_item_id"}
    if not output.parent.is_dir():
        raise ValueError("Output parent must already exist inside BO4")
    output.mkdir()
    try:
        index = {"source_parquet": path.relative_to(BO4_ROOT).as_posix(), "source_sha256": before,
                 "row_numbering": "zero_based", "selection": "first_decodable_unique_item_ids",
                 "purpose": "image_IO_demonstration_only_not_training_or_benchmark", "examples": []}
        for number, (source_row, identifier, blob, image_format) in enumerate(selected):
            extension = {"JPEG": "jpg", "TIFF": "tiff"}.get(image_format, image_format.lower())
            name = f"bo4_farah_image_{number:02d}.{extension}"
            with (output / name).open("xb") as stream:
                stream.write(blob)
            index["examples"].append({"item_id": identifier, "parquet_row": source_row,
                                      "local_filename": name, "image_sha256": hashlib.sha256(blob).hexdigest(),
                                      "image_format": image_format})
        if _hash(path) != before:
            raise ValueError("Source changed during extraction")
        with (output / "bo4_farah_sample_index.json").open("x", encoding="utf-8") as stream:
            json.dump(index, stream, ensure_ascii=False, indent=2)
    except Exception:
        # Only the freshly created, verified BO4 target is removed on failure.
        shutil.rmtree(output)
        raise
    return {"extracted": len(selected), "output_directory": output.relative_to(BO4_ROOT).as_posix(),
            "source_unchanged": True}
