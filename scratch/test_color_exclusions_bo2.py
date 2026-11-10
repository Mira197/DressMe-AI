"""Test color exclusions and preferences for the 7 focus colors in Pilot V3.
"""
from ai.stylist_bo2.recommender_bo2 import (
    _expand_color_aliases,
    _has_disliked_color,
    GarmentItemBO2,
    recommend_outfits_bo2,
    OutfitRequestBO2,
)
from ai.stylist_bo2.profile_bo2 import get_default_profile_bo2, UserProfileBO2

def test_colors():
    print("Testing color aliases...")
    for c in ["Taupe", "Pink", "Rust", "Mauve", "Coral", "Blush", "Magenta", "Beige", "Camel"]:
        expanded = _expand_color_aliases(c)
        print(f"  {c:<10} -> {expanded}")

    # Check hard exclusion on mock items
    item_taupe = GarmentItemBO2(garment_id=1, name="Taupe Sweater", category="tops", color="Taupe", article_type="sweater", usage="Casual", season="Fall", gender="Women")
    item_pink = GarmentItemBO2(garment_id=2, name="Pink Blouse", category="tops", color="Pink", article_type="blouse", usage="Casual", season="Fall", gender="Women")
    item_rust = GarmentItemBO2(garment_id=3, name="Rust Coat", category="outerwear", color="Rust", article_type="coat", usage="Casual", season="Fall", gender="Women")
    item_mauve = GarmentItemBO2(garment_id=4, name="Mauve Top", category="tops", color="Mauve", article_type="top", usage="Casual", season="Fall", gender="Women")
    item_coral = GarmentItemBO2(garment_id=5, name="Coral Flat", category="footwear", color="Coral", article_type="flats", usage="Casual", season="Fall", gender="Women")

    disliked_taupe = _expand_color_aliases("Taupe")
    assert _has_disliked_color(item_taupe, disliked_taupe) == True
    assert _has_disliked_color(item_pink, disliked_taupe) == False

    disliked_pink = _expand_color_aliases("Pink")
    assert _has_disliked_color(item_pink, disliked_pink) == True
    assert _has_disliked_color(item_taupe, disliked_pink) == False

    disliked_rust = _expand_color_aliases("Rust")
    assert _has_disliked_color(item_rust, disliked_rust) == True

    disliked_mauve = _expand_color_aliases("Mauve")
    assert _has_disliked_color(item_mauve, disliked_mauve) == True

    disliked_coral = _expand_color_aliases("Coral")
    assert _has_disliked_color(item_coral, disliked_coral) == True

    print("All mock hard-exclusion checks PASSED!")

if __name__ == "__main__":
    test_colors()

