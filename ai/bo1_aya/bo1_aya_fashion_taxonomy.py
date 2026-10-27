"""Declarative, English zero-shot category prompts for BO1."""

from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True)
class FashionCategory:
    key: str
    prompts: tuple[str, ...]


FASHION_CATEGORIES: tuple[FashionCategory, ...] = (
    FashionCategory("t_shirt", ("a photo of a t-shirt", "a catalog photo of a short-sleeved tee shirt")),
    FashionCategory("shirt", ("a photo of a button-up shirt", "a catalog photo of a collared dress shirt")),
    FashionCategory("sweater", ("a photo of a knitted sweater", "a catalog photo of a pullover knit sweater")),
    FashionCategory("sweatshirt", ("a photo of a sweatshirt", "a catalog photo of a fleece pullover sweatshirt")),
    FashionCategory("jacket", ("a photo of a jacket", "a catalog photo of a short outerwear jacket")),
    FashionCategory("blazer", ("a photo of a blazer", "a catalog photo of a tailored blazer jacket")),
    FashionCategory("coat", ("a photo of a coat", "a catalog photo of a long outerwear coat")),
    FashionCategory("trousers", ("a photo of trousers", "a catalog photo of tailored long pants")),
    FashionCategory("jeans", ("a photo of jeans", "a catalog photo of denim jeans")),
    FashionCategory("skirt", ("a photo of a skirt", "a catalog photo of a waist-length skirt garment")),
    FashionCategory("dress", ("a photo of a dress", "a catalog photo of a one-piece dress garment")),
    FashionCategory("shorts", ("a photo of shorts", "a catalog photo of short pants")),
    FashionCategory("shoes", ("a photo of a pair of shoes", "a catalog photo of footwear")),
    FashionCategory("bag", ("a photo of a bag", "a catalog photo of a handbag")),
    FashionCategory("accessory", ("a photo of a fashion accessory", "a catalog photo of a belt, scarf, or hat")),
)

# Adjacent classes can be visually indistinguishable from a single image.
AMBIGUOUS_CATEGORY_PAIRS: frozenset[frozenset[str]] = frozenset(
    frozenset(pair) for pair in (
        ("t_shirt", "shirt"),
        ("sweater", "sweatshirt"),
        ("jacket", "blazer"),
        ("jacket", "coat"),
        ("trousers", "jeans"),
        ("skirt", "dress"),
    )
)
