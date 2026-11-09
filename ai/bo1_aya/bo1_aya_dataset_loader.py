"""Bounded, deterministic sampling from the Hugging Face dataset viewer API."""

from __future__ import annotations

from collections import Counter
from dataclasses import dataclass
import json
import os
from pathlib import Path
from random import Random
from time import sleep
from typing import Any, Callable, Mapping
from urllib.error import HTTPError, URLError
from urllib.parse import urlencode, urlparse
from urllib.request import urlopen

from ai.bo1_aya.bo1_aya_dataset_mapping import DatasetCategoryError, map_article_type


DATASET_ID = "ashraq/fashion-product-images-small"
DATASET_REVISION = "3859c76db2f6f3d3b9a3863345e3ccdbff75879d"
DATASET_SPLIT = "train"
SAMPLE_SEED = 20261013
MAX_SAMPLE_SIZE = 1_000
PAGE_SIZE = 100
MAX_IMAGE_BYTES = 25 * 1024 * 1024
PRIVATE_CACHE = Path(__file__).resolve().parent / ".cache" / "bo1_aya_dataset_cache"


@dataclass(frozen=True)
class DatasetRecord:
    row_idx: int
    product_id: int
    original_article_type: str
    bo1_category: str
    master_category: str
    image_url: str | None


@dataclass(frozen=True)
class DatasetSample:
    records: tuple[DatasetRecord, ...]
    scanned_rows: int
    excluded_reasons: Mapping[str, int]
    seed: int
    revision: str
    strategy: str = "shuffled_pages"
    class_quotas: Mapping[str, int] | None = None


JsonFetcher = Callable[[str], dict[str, Any]]


def fetch_json(url: str) -> dict[str, Any]:
    """Perform a bounded HTTP read only when explicitly called."""
    for attempt in range(3):
        try:
            with urlopen(url, timeout=30) as response:
                data = response.read(10_000_001)
            break
        except HTTPError as error:
            if error.code not in {429, 502, 503, 504} or attempt == 2:
                raise
            sleep(0.5 * (attempt + 1))
    if len(data) > 10_000_000:
        raise ValueError("Dataset API response exceeds 10 MB")
    result = json.loads(data)
    if not isinstance(result, dict):
        raise ValueError("Dataset API returned a non-object response")
    return result


def _api_url(endpoint: str, **params: object) -> str:
    return f"https://datasets-server.huggingface.co/{endpoint}?{urlencode(params)}"


def verify_dataset_revision(fetcher: JsonFetcher = fetch_json) -> str:
    info = fetcher("https://huggingface.co/api/datasets/" + DATASET_ID)
    revision = info.get("sha")
    if revision != DATASET_REVISION:
        raise ValueError(
            f"Dataset revision changed: expected {DATASET_REVISION}, got {revision!r}"
        )
    return DATASET_REVISION


def fetch_dataset_statistics(fetcher: JsonFetcher = fetch_json) -> dict[str, Any]:
    verify_dataset_revision(fetcher)
    return fetcher(_api_url("statistics", dataset=DATASET_ID, config="default", split=DATASET_SPLIT))


def _parse_record(item: object) -> DatasetRecord:
    if not isinstance(item, dict) or not isinstance(item.get("row"), dict):
        raise ValueError("missing row data")
    row = item["row"]
    row_idx = item.get("row_idx")
    product_id = row.get("id")
    article_type = row.get("articleType")
    master = row.get("masterCategory")
    image = row.get("image")
    if type(row_idx) is not int or row_idx < 0 or type(product_id) is not int:
        raise ValueError("missing or invalid row_idx/id")
    if not isinstance(article_type, str) or not isinstance(master, str):
        raise ValueError("missing articleType/masterCategory")
    mapped = map_article_type(article_type, master)
    if not isinstance(image, dict) or not isinstance(image.get("src"), str):
        raise ValueError("missing image URL")
    url = image["src"]
    parsed = urlparse(url)
    if parsed.scheme != "https" or parsed.hostname != "datasets-server.huggingface.co":
        raise ValueError("image URL is not a Hugging Face dataset asset")
    if not isinstance(image.get("width"), int) or not isinstance(image.get("height"), int):
        raise ValueError("missing image dimensions")
    if image["width"] < 1 or image["height"] < 1:
        raise ValueError("invalid image dimensions")
    return DatasetRecord(row_idx, product_id, mapped.original_article_type, mapped.bo1_category, master, url)


def load_sample(
    limit: int = 20, *, seed: int = SAMPLE_SEED, fetcher: JsonFetcher = fetch_json
) -> DatasetSample:
    """Shuffle 100-row pages and rows reproducibly, retaining at most 1,000 labels."""
    if not 1 <= limit <= MAX_SAMPLE_SIZE:
        raise ValueError(f"limit must be between 1 and {MAX_SAMPLE_SIZE}")
    verify_dataset_revision(fetcher)
    size = fetcher(_api_url("size", dataset=DATASET_ID))
    try:
        total_rows = int(size["size"]["dataset"]["num_rows"])
    except (KeyError, TypeError, ValueError) as error:
        raise ValueError("Dataset size response is incomplete") from error
    if total_rows < 1:
        raise ValueError("Dataset has no rows")
    rng = Random(seed)
    page_offsets = list(range(0, total_rows, PAGE_SIZE))
    rng.shuffle(page_offsets)
    records: list[DatasetRecord] = []
    excluded: Counter[str] = Counter()
    scanned = 0
    failed_pages = 0
    for offset in page_offsets:
        try:
            data = fetcher(_api_url("rows", dataset=DATASET_ID, config="default", split=DATASET_SPLIT, offset=offset, length=min(PAGE_SIZE, total_rows - offset)))
        except (HTTPError, URLError) as error:
            failed_pages += 1
            excluded[f"dataset_page_error_{getattr(error, 'code', type(error).__name__)}"] += 1
            if failed_pages >= 5:
                raise RuntimeError("Five dataset pages failed; dataset service is unavailable") from error
            continue
        page_rows = data.get("rows")
        if not isinstance(page_rows, list):
            raise ValueError(f"Dataset page at offset {offset} has no rows list")
        rows = list(page_rows)
        rng.shuffle(rows)
        for item in rows:
            scanned += 1
            try:
                record = _parse_record(item)
            except DatasetCategoryError:
                excluded["unmapped_or_incompatible_article_type"] += 1
                continue
            except ValueError as error:
                excluded[str(error)] += 1
                continue
            records.append(record)
            if len(records) == limit:
                return DatasetSample(tuple(records), scanned, dict(sorted(excluded.items())), seed, DATASET_REVISION)
    return DatasetSample(tuple(records), scanned, dict(sorted(excluded.items())), seed, DATASET_REVISION)


def load_stratified_sample(
    limit: int = 100, *, seed: int = SAMPLE_SEED, fetcher: JsonFetcher = fetch_json
) -> DatasetSample:
    """Balance selected classes from seeded, shuffled dataset pages.

    This avoids the slow filter endpoint and is stratified only among classes
    actually observed in the sampled pages, not all classes in the dataset.
    """
    if not 1 <= limit <= MAX_SAMPLE_SIZE:
        raise ValueError(f"limit must be between 1 and {MAX_SAMPLE_SIZE}")
    verify_dataset_revision(fetcher)
    size = fetcher(_api_url("size", dataset=DATASET_ID))
    try:
        total_rows = int(size["size"]["dataset"]["num_rows"])
    except (KeyError, TypeError, ValueError) as error:
        raise ValueError("Dataset size response is incomplete") from error
    rng = Random(seed)
    page_offsets = list(range(0, total_rows, PAGE_SIZE))
    rng.shuffle(page_offsets)
    buckets: dict[str, list[DatasetRecord]] = {}
    excluded: Counter[str] = Counter()
    scanned = 0
    successful_pages = 0
    failed_pages = 0
    for offset in page_offsets:
        candidate_count = sum(map(len, buckets.values()))
        if successful_pages >= 12 and candidate_count >= max(limit + 200, int(limit * 1.5)):
            break
        if successful_pages >= 50:
            break
        try:
            data = fetcher(_api_url(
                "rows", dataset=DATASET_ID, config="default", split=DATASET_SPLIT,
                offset=offset, length=min(PAGE_SIZE, total_rows - offset),
            ))
        except (HTTPError, URLError, TimeoutError) as error:
            failed_pages += 1
            excluded[f"dataset_page_error_{getattr(error, 'code', type(error).__name__)}"] += 1
            if failed_pages >= 5:
                raise RuntimeError("Five dataset pages failed; dataset service is unavailable") from error
            continue
        rows = data.get("rows")
        if not isinstance(rows, list):
            raise ValueError(f"Dataset page at offset {offset} has no rows list")
        successful_pages += 1
        for item in rows:
            scanned += 1
            try:
                record = _parse_record(item)
            except DatasetCategoryError:
                excluded["unmapped_or_incompatible_article_type"] += 1
                continue
            except ValueError as error:
                excluded[str(error)] += 1
                continue
            buckets.setdefault(record.bo1_category, []).append(record)
    if sum(map(len, buckets.values())) < limit:
        raise ValueError("Insufficient mapped rows in the sampled pages")
    categories = sorted(buckets)
    quotas: Counter[str] = Counter()
    for _ in range(limit):
        category = min(
            (name for name in categories if quotas[name] < len(buckets[name])),
            key=lambda name: (quotas[name], name),
        )
        quotas[category] += 1
    records: list[DatasetRecord] = []
    for category in categories:
        rng.shuffle(buckets[category])
        records.extend(buckets[category][:quotas[category]])
    rng.shuffle(records)
    return DatasetSample(
        tuple(records), scanned, dict(sorted(excluded.items())), seed,
        DATASET_REVISION, f"balanced_from_{successful_pages}_shuffled_pages", dict(sorted(quotas.items())),
    )


def download_image(record: DatasetRecord, cache_dir: Path = PRIVATE_CACHE) -> Path:
    """Download one bounded image into BO1's ignored private cache."""
    if record.image_url is None:
        raise ValueError("record has no download URL; use its verified cached image")
    parsed = urlparse(record.image_url)
    if parsed.scheme != "https" or parsed.hostname != "datasets-server.huggingface.co":
        raise ValueError("image URL is not a Hugging Face dataset asset")
    suffix = Path(parsed.path).suffix.lower()
    if suffix not in {".jpg", ".jpeg", ".png", ".webp"}:
        raise ValueError(f"unsupported image asset extension: {suffix}")
    cache_dir.mkdir(parents=True, exist_ok=True)
    target = cache_dir / f"bo1_aya_image_{record.row_idx}{suffix}"
    if target.is_file() and 0 < target.stat().st_size <= MAX_IMAGE_BYTES:
        return target
    temporary = cache_dir / f"bo1_aya_image_{record.row_idx}.tmp"
    try:
        for attempt in range(3):
            try:
                with urlopen(record.image_url, timeout=30) as source, temporary.open("wb") as destination:
                    copied = 0
                    while chunk := source.read(64 * 1024):
                        copied += len(chunk)
                        if copied > MAX_IMAGE_BYTES:
                            raise ValueError("image download exceeds BO1 size limit")
                        destination.write(chunk)
                break
            except HTTPError as error:
                if error.code not in {429, 502, 503, 504} or attempt == 2:
                    raise
                sleep(0.5 * (attempt + 1))
        if copied == 0:
            raise ValueError("image download is empty")
        os.replace(temporary, target)
    finally:
        temporary.unlink(missing_ok=True)
    return target


def cached_image_for_record(record: DatasetRecord, cache_dir: Path = PRIVATE_CACHE) -> Path:
    """Resolve an already downloaded image without making a network request."""
    candidates = [
        path for suffix in (".jpg", ".jpeg", ".png", ".webp")
        if (path := cache_dir / f"bo1_aya_image_{record.row_idx}{suffix}").is_file()
    ]
    if len(candidates) != 1 or not 0 < candidates[0].stat().st_size <= MAX_IMAGE_BYTES:
        raise ValueError(f"Missing or invalid cached image for row {record.row_idx}")
    return candidates[0]
