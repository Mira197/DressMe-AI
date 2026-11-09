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
    FashionCategory("earrings", ("a product photo of a pair of earrings", "a close-up catalog photo of earrings worn on the ears")),
    FashionCategory("necklace", ("a product photo of a necklace", "a catalog photo of a pendant necklace worn around the neck")),
    FashionCategory("bracelet", ("a product photo of a bracelet", "a close-up catalog photo of jewelry worn around the wrist")),
    FashionCategory("ring", ("a product photo of a finger ring", "a close-up catalog photo of a jewelry ring")),
    FashionCategory("perfume", ("a product photo of a perfume bottle", "a catalog photo of a fragrance spray bottle")),
    FashionCategory("lipstick", ("a product photo of a lipstick tube", "a catalog photo of a lipstick cosmetic")),
    FashionCategory("lip_gloss", ("a product photo of lip gloss", "a catalog photo of a lip gloss tube with an applicator")),
    FashionCategory("makeup_palette", ("a product photo of an eyeshadow makeup palette", "a catalog photo of a palette of makeup colors")),
    FashionCategory("mascara", ("a product photo of mascara", "a catalog photo of a mascara tube and brush")),
    FashionCategory("face_cream", ("a product photo of face cream", "a catalog photo of a facial moisturizer jar")),
    FashionCategory("serum", ("a product photo of facial skincare serum", "a catalog photo of a skincare serum dropper bottle")),
    FashionCategory("nail_polish", ("a product photo of nail polish", "a catalog photo of a nail lacquer bottle")),
    FashionCategory("watch", ("a product photo of a wristwatch", "a catalog photo of a watch with a dial and wrist strap")),
    FashionCategory("sunglasses", ("a product photo of sunglasses", "a catalog photo of a pair of tinted sunglasses")),
    FashionCategory("hair_clip", ("a product photo of a hair clip", "a catalog photo of a hair barrette or claw clip")),
    FashionCategory("headband", ("a product photo of a hair headband", "a catalog photo of a band worn over the hair")),
    FashionCategory("scrunchie", ("a product photo of a hair scrunchie", "a catalog photo of a fabric elastic hair tie")),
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
