"""BO1 presentation-independent article families; never Fashion assignments."""

from __future__ import annotations


CLOTHING = frozenset({
    "t_shirt", "shirt", "sweater", "sweatshirt", "jacket", "blazer", "coat",
    "trousers", "jeans", "skirt", "dress", "shorts",
})
CATEGORY_FAMILIES = {
    **dict.fromkeys(CLOTHING, "clothing"),
    "shoes": "footwear", "bag": "bags",
    **dict.fromkeys(("earrings", "necklace", "bracelet", "ring"), "jewelry"),
    "perfume": "fragrance",
    **dict.fromkeys(("lipstick", "lip_gloss", "makeup_palette", "mascara"), "makeup"),
    **dict.fromkeys(("face_cream", "serum"), "skincare"),
    "nail_polish": "nails", "watch": "watches", "sunglasses": "eyewear",
    **dict.fromkeys(("hair_clip", "headband", "scrunchie"), "hair_accessories"),
}
CORNER_FAMILIES = {
    **dict.fromkeys(("Knit & Tops", "Denim & Bottoms", "Dress Avenue", "Outerwear Lab", "Sport Corner"), frozenset({"clothing"})),
    "Sneaker Station": frozenset({"footwear"}), "Shoe Gallery": frozenset({"footwear"}),
    "Bag Boutique": frozenset({"bags"}), "Jewelry Box": frozenset({"jewelry"}),
    "Perfume Bar": frozenset({"fragrance"}), "Makeup Artist Studio": frozenset({"makeup"}),
    "Skincare Spa": frozenset({"skincare"}), "Nail Bar": frozenset({"nails"}),
    "Watch & Shades": frozenset({"watches", "eyewear"}),
    "Hair Accessories": frozenset({"hair_accessories"}),
}


def article_family(category: str | None) -> str | None:
    """Unknown/custom/generic accessory categories are deliberately not guessed."""
    if not category:
        return None
    return CATEGORY_FAMILIES.get(category.strip().casefold().replace("-", "_").replace(" ", "_"))


def visual_attribute_applicable(attribute: str, category: str | None) -> bool:
    """Controls automatic suggestions only; does not prohibit human-entered values."""
    family = article_family(category)
    if attribute == "season":
        return family in {"clothing", "footwear", "bags", "jewelry", "watches", "hair_accessories", "eyewear"} or category == "accessory"
    if attribute in {"style", "pattern"}:
        return family in {"clothing", "footwear", "bags"}
    if attribute == "color":
        # Fragrance liquids and skincare creams in opaque bottles are not colored garments;
        # visible cosmetic shades (lipstick, lip_gloss, nail_polish) and accessories are applicable.
        return family not in {"fragrance", "skincare"} and category not in {"mascara", "face_cream", "serum"}
    return True
