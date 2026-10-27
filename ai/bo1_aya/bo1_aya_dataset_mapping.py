"""Explicit Fashion Product Images articleType to BO1 category mapping."""

from __future__ import annotations

from collections import Counter
from dataclasses import dataclass
import json
from pathlib import Path
from typing import Mapping

from ai.bo1_aya.bo1_aya_fashion_taxonomy import FASHION_CATEGORIES


class DatasetCategoryError(ValueError):
    """The dataset label cannot safely become a BO1 ground-truth category."""


# Keys are exact articleType values observed in the dataset's 141-value frequency table.
# Each value also pins the expected masterCategory to prevent accidental label reuse.
ARTICLE_TYPE_MAPPING: Mapping[str, tuple[str, str]] = {
    "Tshirts": ("t_shirt", "Apparel"),
    "Shirts": ("shirt", "Apparel"),
    "Sweaters": ("sweater", "Apparel"),
    "Sweatshirts": ("sweatshirt", "Apparel"),
    "Jackets": ("jacket", "Apparel"),
    "Blazers": ("blazer", "Apparel"),
    "Trousers": ("trousers", "Apparel"),
    "Jeans": ("jeans", "Apparel"),
    "Skirts": ("skirt", "Apparel"),
    "Dresses": ("dress", "Apparel"),
    "Shorts": ("shorts", "Apparel"),
    "Casual Shoes": ("shoes", "Footwear"),
    "Formal Shoes": ("shoes", "Footwear"),
    "Sports Shoes": ("shoes", "Footwear"),
    "Flats": ("shoes", "Footwear"),
    "Heels": ("shoes", "Footwear"),
    "Handbags": ("bag", "Accessories"),
    "Belts": ("accessory", "Accessories"),
    "Scarves": ("accessory", "Accessories"),
    "Caps": ("accessory", "Accessories"),
    "Hat": ("accessory", "Accessories"),
}

# Examples with a documented, deliberate exclusion. All other unmapped values
# are also excluded, and the coverage report retains their original labels.
EXCLUSION_EXAMPLES: Mapping[str, str] = {
    "Tops": "broad topwear label: could be a t-shirt, shirt, or other garment",
    "Kurtas": "garment is absent from the current BO1 taxonomy",
    "Tunics": "garment is absent from the current BO1 taxonomy",
    "Nehru Jackets": "distinct garment; not assumed to be a blazer or jacket",
    "Rain Jacket": "specialized category without enough taxonomy specificity",
    "Sandals": "open footwear; current shoes prompts do not describe sandals",
    "Flip Flops": "open footwear; current shoes prompts do not describe flip-flops",
    "Backpacks": "current bag prompts describe handbags, not backpacks",
    "Clutches": "current bag prompts describe handbags, not clutches",
    "Watches": "current accessory prompts describe belts, scarves, and hats",
    "Lipstick": "personal care product outside Smart Wardrobe garment classes",
    "Sarees": "garment is absent from the current BO1 taxonomy",
}


@dataclass(frozen=True)
class MappedCategory:
    original_article_type: str
    bo1_category: str


def map_article_type(article_type: str, master_category: str) -> MappedCategory:
    """Accept only an exact observed label with its matching parent category."""
    if not article_type or article_type not in ARTICLE_TYPE_MAPPING:
        raise DatasetCategoryError(f"Unmapped articleType: {article_type!r}")
    bo1_category, expected_master = ARTICLE_TYPE_MAPPING[article_type]
    if master_category != expected_master:
        raise DatasetCategoryError(
            f"Unexpected masterCategory for {article_type!r}: {master_category!r}"
        )
    if bo1_category not in {category.key for category in FASHION_CATEGORIES}:
        raise DatasetCategoryError(f"BO1 taxonomy is missing {bo1_category!r}")
    return MappedCategory(article_type, bo1_category)


def mapping_coverage(article_type_counts: Mapping[str, int]) -> dict[str, dict[str, int]]:
    """Retain all original labels and counts in included/excluded partitions."""
    kept: Counter[str] = Counter()
    excluded: Counter[str] = Counter()
    for article_type, count in article_type_counts.items():
        if count < 0:
            raise ValueError("Category counts cannot be negative")
        (kept if article_type in ARTICLE_TYPE_MAPPING else excluded)[article_type] = count
    return {"kept": dict(sorted(kept.items())), "excluded": dict(sorted(excluded.items()))}


def save_mapping_coverage(
    article_type_counts: Mapping[str, int], revision: str, output_dir: Path
) -> Path:
    """Persist exact source labels and counts without images or inferred labels."""
    coverage = mapping_coverage(article_type_counts)
    output_dir.mkdir(parents=True, exist_ok=True)
    path = output_dir / "bo1_aya_mapping_coverage.json"
    path.write_text(json.dumps({
        "dataset_revision": revision,
        "kept_labels": coverage["kept"],
        "excluded_labels": coverage["excluded"],
        "kept_rows_before_image_validation": sum(coverage["kept"].values()),
        "excluded_rows_by_mapping": sum(coverage["excluded"].values()),
        "exclusion_examples": dict(EXCLUSION_EXAMPLES),
    }, ensure_ascii=False, indent=2), encoding="utf-8")
    return path
