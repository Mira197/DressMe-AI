"""BO2 — Phase 6.2 Test Suite: Style DNA Patterns & Color Palette Expansion.

Validates:
  T1  — Pattern preference modes & atomic persistence (No preference, I like patterns, I prefer no patterns)
  T2  — Backward compatibility: legacy profiles load with default pattern settings
  T3  — Canonical pattern taxonomy normalization
  T4  — 'I like patterns' preference boost and multi-print clash guard
  T5  — 'I prefer no patterns' strictly prioritizes solids and preserves textured pieces
  T6  — Color palette expansion alias verification (Taupe, Pink, Rust, Mauve, Coral)
  T7  — Hard exclusion of newly added colors when disliked (primary & secondary)
  T8  — Soft preference bonus for newly added colors when preferred
  T9  — API ProfileUpdateRequest schema validation for pattern preferences
  T10 — Live Pilot V3 end-to-end: 'I prefer no patterns' yields zero printed garments
  T11 — Live Pilot V3 end-to-end: 'I like patterns' successfully promotes patterned garments
  T12 — Live Pilot V3 end-to-end: Hard exclusion of newly added colors in real recommendations
"""

import sys
import tempfile
import json
from pathlib import Path
import pytest

ROOT = Path(__file__).parent.parent
sys.path.insert(0, str(ROOT))

from ai.stylist_bo2.profile_bo2 import UserProfileBO2, load_profile_bo2, save_profile_bo2
from ai.stylist_bo2.recommender_bo2 import (
    GarmentItemBO2,
    OutfitRequestBO2,
    OutfitScoresBO2,
    calculate_profile_alignment_bo2,
    calculate_color_harmony_bo2,
    score_outfit_combination_bo2,
    recommend_outfits_bo2,
    _expand_color_aliases,
    _has_disliked_color,
    normalize_pattern_bo2,
    CANONICAL_PATTERNS,
)
from backend.app.api.bo2.schemas_phase4_bo2 import ProfileUpdateRequest


def _make_item(
    gid: int,
    name: str,
    category: str,
    color: str,
    article_type: str,
    pattern: str = "Solid",
    secondary_colors=None,
    usage: str = "Casual",
    season: str = "All season",
    gender: str = "Women",
) -> GarmentItemBO2:
    return GarmentItemBO2(
        garment_id=gid,
        name=name,
        category=category,
        color=color,
        article_type=article_type,
        pattern=pattern,
        secondary_colors=secondary_colors or [],
        usage=usage,
        season=season,
        gender=gender,
    )


# ---------------------------------------------------------------------------
# T1: Pattern preference modes and atomic JSON persistence
# ---------------------------------------------------------------------------

def test_pattern_preference_modes_persistence():
    """T1: Verify all 3 pattern modes persist atomically and reload correctly."""
    with tempfile.TemporaryDirectory() as tmpdir:
        profile_path = Path(tmpdir) / "profile_test.json"

        # Mode 1: No preference
        p1 = UserProfileBO2(pattern_preference="No preference", preferred_patterns=[])
        p1.save_to_json(str(profile_path))
        loaded1 = load_profile_bo2(str(profile_path))
        assert loaded1.pattern_preference == "No preference"
        assert loaded1.preferred_patterns == []

        # Mode 2: I like patterns
        p2 = UserProfileBO2(
            pattern_preference="I like patterns",
            preferred_patterns=["Floral", "Striped", "Textured"]
        )
        p2.save_to_json(str(profile_path))
        loaded2 = load_profile_bo2(str(profile_path))
        assert loaded2.pattern_preference == "I like patterns"
        assert loaded2.preferred_patterns == ["Floral", "Striped", "Textured"]

        # Mode 3: I prefer no patterns
        p3 = UserProfileBO2(pattern_preference="I prefer no patterns", preferred_patterns=[])
        p3.save_to_json(str(profile_path))
        loaded3 = load_profile_bo2(str(profile_path))
        assert loaded3.pattern_preference == "I prefer no patterns"

    print("[T1 PASS] Pattern preference modes persist and reload correctly.")


# ---------------------------------------------------------------------------
# T2: Backward compatibility with legacy profiles
# ---------------------------------------------------------------------------

def test_old_profile_compatibility_defaults():
    """T2: Profile JSON without pattern fields defaults safely to 'No preference'."""
    legacy_data = {
        "user_id": "usr_legacy_001",
        "name": "Legacy Nour",
        "gender": "Women",
        "style_dna": ["Minimal"],
        "preferred_colors": ["White", "Black"],
        "disliked_colors": ["Neon"],
    }
    with tempfile.TemporaryDirectory() as tmpdir:
        profile_path = Path(tmpdir) / "legacy_profile.json"
        with open(profile_path, "w", encoding="utf-8") as f:
            json.dump(legacy_data, f)

        loaded = load_profile_bo2(str(profile_path))
        assert loaded.pattern_preference == "No preference"
        assert loaded.preferred_patterns == []

    print("[T2 PASS] Legacy profiles load transparently with sensible defaults.")


# ---------------------------------------------------------------------------
# T3: Canonical pattern taxonomy normalization
# ---------------------------------------------------------------------------

def test_pattern_normalization_taxonomy():
    """T3: Pattern normalization maps raw catalog tokens to canonical labels."""
    assert normalize_pattern_bo2(None) == "Solid"
    assert normalize_pattern_bo2("") == "Solid"
    assert normalize_pattern_bo2("solid") == "Solid"
    assert normalize_pattern_bo2("plain") == "Solid"
    assert normalize_pattern_bo2("stripe") == "Striped"
    assert normalize_pattern_bo2("stripes") == "Striped"
    assert normalize_pattern_bo2("Striped") == "Striped"
    assert normalize_pattern_bo2("floral lace") == "Floral"
    assert normalize_pattern_bo2("houndstooth") == "Plaid"
    assert normalize_pattern_bo2("check-print") == "Plaid"
    assert normalize_pattern_bo2("animal") == "Animal Print"
    assert normalize_pattern_bo2("leopard print") == "Animal Print"
    assert normalize_pattern_bo2("grained") == "Textured"
    assert normalize_pattern_bo2("shirred") == "Textured"
    assert normalize_pattern_bo2("graphic") == "Graphic"

    print("[T3 PASS] Pattern normalization maps raw catalog tokens to canonical labels.")


# ---------------------------------------------------------------------------
# T4: 'I like patterns' preference boost and styling balance
# ---------------------------------------------------------------------------

def test_like_patterns_scoring_boost():
    """T4: Preferred patterns receive moderate boost; multi-print clashing is guarded."""
    striped_top = _make_item(1, "Striped Cotton Shirt", "tops", "White", "shirts", pattern="Striped")
    solid_bottom = _make_item(2, "Tailored Trousers", "bottoms", "Black", "trousers", pattern="Solid")
    floral_bottom = _make_item(3, "Floral Print Skirt", "bottoms", "Black", "skirts", pattern="Floral")
    solid_top = _make_item(4, "White Linen Shirt", "tops", "White", "shirts", pattern="Solid")

    profile_neutral = UserProfileBO2(pattern_preference="No preference")
    profile_like_striped = UserProfileBO2(
        pattern_preference="I like patterns",
        preferred_patterns=["Striped"]
    )

    # 1. Striped outfit receives higher score when Striped is liked
    outfit_striped = [striped_top, solid_bottom]
    score_neutral = calculate_profile_alignment_bo2(outfit_striped, profile_neutral)
    score_like_striped = calculate_profile_alignment_bo2(outfit_striped, profile_like_striped)
    assert score_like_striped > score_neutral, (
        f"Expected boost for liked pattern: like={score_like_striped:.3f} > neutral={score_neutral:.3f}"
    )

    # 2. Fully solid outfit remains valid and top-scoring under 'I like patterns'
    outfit_solid = [solid_top, solid_bottom]
    score_solid = calculate_profile_alignment_bo2(outfit_solid, profile_like_striped)
    assert score_solid >= 0.50, f"Solid outfit remains valid: {score_solid:.3f}"

    # 3. Styling balance: 2 competing bold prints (Striped + Floral) gets clashing penalty
    outfit_clash = [striped_top, floral_bottom]
    score_clash = calculate_profile_alignment_bo2(outfit_clash, profile_like_striped)
    # Balanced outfit (1 pattern + 1 solid) must score higher than clashing prints
    assert score_like_striped > score_clash, (
        f"Balanced outfit should outscore clashing prints: {score_like_striped:.3f} > {score_clash:.3f}"
    )

    print("[T4 PASS] 'I like patterns' boosts matching patterns and guards styling balance.")


# ---------------------------------------------------------------------------
# T5: 'I prefer no patterns' strictly prioritizes solids and allows textures
# ---------------------------------------------------------------------------

def test_prefer_no_patterns_prioritizes_solids():
    """T5: 'I prefer no patterns' strongly avoids prints while accepting solids and textures."""
    solid_top = _make_item(1, "White Oxford Shirt", "tops", "White", "shirts", pattern="Solid")
    solid_bottom = _make_item(2, "Black Wool Trousers", "bottoms", "Black", "trousers", pattern="Solid")
    textured_top = _make_item(3, "Grey Cable Cardigan", "tops", "Grey", "cardigan", pattern="Textured")
    graphic_top = _make_item(4, "Graphic Print Tee", "tops", "White", "t-shirt", pattern="Graphic")
    floral_bottom = _make_item(5, "Floral Midi Skirt", "bottoms", "Black", "skirts", pattern="Floral")

    profile_no_patterns = UserProfileBO2(pattern_preference="I prefer no patterns")

    outfit_solid = [solid_top, solid_bottom]
    outfit_textured = [textured_top, solid_bottom]
    outfit_graphic = [graphic_top, solid_bottom]
    outfit_floral = [solid_top, floral_bottom]

    score_solid = calculate_profile_alignment_bo2(outfit_solid, profile_no_patterns)
    score_textured = calculate_profile_alignment_bo2(outfit_textured, profile_no_patterns)
    score_graphic = calculate_profile_alignment_bo2(outfit_graphic, profile_no_patterns)
    score_floral = calculate_profile_alignment_bo2(outfit_floral, profile_no_patterns)

    # Clean solid must score highest
    assert score_solid > score_graphic, f"Solid ({score_solid:.3f}) must beat Graphic ({score_graphic:.3f})"
    assert score_solid > score_floral, f"Solid ({score_solid:.3f}) must beat Floral ({score_floral:.3f})"

    # Textured knits are monochromatic fabric textures, not bold prints, so they beat prints
    assert score_textured > score_graphic, f"Textured ({score_textured:.3f}) must beat Graphic ({score_graphic:.3f})"

    print(f"[T5 PASS] No patterns preference: Solid={score_solid:.3f}, Textured={score_textured:.3f}, Graphic={score_graphic:.3f}")


# ---------------------------------------------------------------------------
# T6: Color palette expansion alias verification
# ---------------------------------------------------------------------------

def test_expanded_color_palette_aliases():
    """T6: Newly added fashion shades expand correctly and maintain distinct identities."""
    taupe_aliases = _expand_color_aliases("Taupe")
    assert "taupe" in taupe_aliases
    assert "beige" not in taupe_aliases  # Taupe is distinct from Beige

    rust_aliases = _expand_color_aliases("Rust")
    assert "rust" in rust_aliases
    assert "terracotta" in rust_aliases  # Rust aliases with Terracotta
    assert "orange" not in rust_aliases  # Rust is distinct from Orange

    pink_aliases = _expand_color_aliases("Pink")
    assert "pink" in pink_aliases

    blush_aliases = _expand_color_aliases("Blush")
    assert "pink" in blush_aliases  # Blush aliases to Pink for catalog mapping

    mauve_aliases = _expand_color_aliases("Mauve")
    assert "mauve" in mauve_aliases
    assert "purple" not in mauve_aliases  # Mauve is distinct from generic Purple

    coral_aliases = _expand_color_aliases("Coral")
    assert "coral" in coral_aliases

    print("[T6 PASS] Color palette expansion aliases verified.")


# ---------------------------------------------------------------------------
# T7: Hard exclusion of newly added colors when disliked
# ---------------------------------------------------------------------------

def test_new_colors_disliked_hard_exclusion():
    """T7: Disliking Taupe, Pink, Rust, Mauve, or Coral strictly excludes them."""
    item_taupe = _make_item(1, "Taupe Knit", "tops", "Taupe", "sweater")
    item_pink = _make_item(2, "Pink Blouse", "tops", "Pink", "blouse")
    item_rust = _make_item(3, "Rust Coat", "outerwear", "Rust", "coat")
    item_mauve = _make_item(4, "Mauve Top", "tops", "Mauve", "top")
    item_coral = _make_item(5, "Coral Flat", "footwear", "Coral", "flats")
    item_sec_rust = _make_item(6, "Beige Trench", "outerwear", "Beige", "trench", secondary_colors=["Rust"])

    # Dislike Taupe
    dis_taupe = _expand_color_aliases("Taupe")
    assert _has_disliked_color(item_taupe, dis_taupe) is True
    assert _has_disliked_color(item_pink, dis_taupe) is False

    # Dislike Pink
    dis_pink = _expand_color_aliases("Pink")
    assert _has_disliked_color(item_pink, dis_pink) is True
    assert _has_disliked_color(item_taupe, dis_pink) is False

    # Dislike Rust (and secondary color check)
    dis_rust = _expand_color_aliases("Rust")
    assert _has_disliked_color(item_rust, dis_rust) is True
    assert _has_disliked_color(item_sec_rust, dis_rust) is True

    # Dislike Mauve
    dis_mauve = _expand_color_aliases("Mauve")
    assert _has_disliked_color(item_mauve, dis_mauve) is True

    # Dislike Coral
    dis_coral = _expand_color_aliases("Coral")
    assert _has_disliked_color(item_coral, dis_coral) is True

    print("[T7 PASS] Disliked hard exclusion strictly filters newly added colors.")


# ---------------------------------------------------------------------------
# T8: Soft preference bonus for newly added colors
# ---------------------------------------------------------------------------

def test_new_colors_preferred_scoring_bonus():
    """T8: Preferring Taupe, Pink, or Rust yields positive profile alignment bonus."""
    item_taupe = _make_item(1, "Taupe Knit", "tops", "Taupe", "sweater")
    item_black = _make_item(2, "Black Pants", "bottoms", "Black", "trousers")
    outfit = [item_taupe, item_black]

    prof_neutral = UserProfileBO2(preferred_colors=["Black", "White"])
    prof_pref_taupe = UserProfileBO2(preferred_colors=["Black", "Taupe"])

    score_neutral = calculate_profile_alignment_bo2(outfit, prof_neutral)
    score_pref_taupe = calculate_profile_alignment_bo2(outfit, prof_pref_taupe)

    assert score_pref_taupe > score_neutral, (
        f"Expected Taupe preference bonus: pref={score_pref_taupe:.3f} > neutral={score_neutral:.3f}"
    )
    print(f"[T8 PASS] Preferred color bonus works for Taupe ({score_neutral:.3f} -> {score_pref_taupe:.3f}).")


# ---------------------------------------------------------------------------
# T9: API ProfileUpdateRequest schema validation
# ---------------------------------------------------------------------------

def test_profile_update_validation_patterns():
    """T9: ProfileUpdateRequest accepts valid pattern preferences and rejects invalid."""
    # Valid
    req1 = ProfileUpdateRequest(pattern_preference="No preference")
    assert req1.pattern_preference == "No preference"

    req2 = ProfileUpdateRequest(
        pattern_preference="I like patterns",
        preferred_patterns=["Floral", "Striped"]
    )
    assert req2.pattern_preference == "I like patterns"
    assert req2.preferred_patterns == ["Floral", "Striped"]

    req3 = ProfileUpdateRequest(pattern_preference="I prefer no patterns")
    assert req3.pattern_preference == "I prefer no patterns"

    # Invalid mode
    with pytest.raises(Exception):
        ProfileUpdateRequest(pattern_preference="Invalid Mode")

    print("[T9 PASS] ProfileUpdateRequest validates pattern preferences correctly.")


# ---------------------------------------------------------------------------
# T10: Live Pilot V3 end-to-end: 'I prefer no patterns' yields clean solids
# ---------------------------------------------------------------------------

def test_end_to_end_pilot_v3_no_patterns():
    """T10: Recommend outfits in live Pilot V3 with 'I prefer no patterns'.
    All items in Top-3 outfits must be Solid or subtle Textured (zero prints).
    """
    profile = UserProfileBO2(
        pattern_preference="I prefer no patterns",
        preferred_colors=["Beige", "White", "Navy Blue", "Black", "Cream", "Grey", "Blue"],
        disliked_colors=["Neon", "Yellow", "Orange", "Magenta"],
        current_season="Fall",
        gender="Women",
    )
    req = OutfitRequestBO2(occasion="University", season="Fall", catalog_mode="pilot_v3", top_k=3)
    outfits = recommend_outfits_bo2(req, profile)

    assert len(outfits) >= 1, "Expected at least 1 outfit recommendation"
    print(f"\n[T10] 'I prefer no patterns' generated {len(outfits)} looks:")
    for idx, o in enumerate(outfits, 1):
        for it in o.items:
            canon = normalize_pattern_bo2(it.pattern)
            assert canon in ("Solid", "Textured"), (
                f"Look {idx} contains printed garment '{it.name}' with pattern '{it.pattern}'!"
            )
            print(f"  Look {idx} item: {it.name} — color={it.color}, pattern={canon}")

    print("[T10 PASS] Live Pilot V3 recommendations with 'I prefer no patterns' contain 0 prints.")


# ---------------------------------------------------------------------------
# T11: Live Pilot V3 end-to-end: 'I like patterns' successfully recommends patterns
# ---------------------------------------------------------------------------

def test_end_to_end_pilot_v3_like_patterns():
    """T11: Recommend outfits in live Pilot V3 with 'I like patterns' (Striped).
    At least one outfit contains a Striped accent.
    """
    profile = UserProfileBO2(
        pattern_preference="I like patterns",
        preferred_patterns=["Striped"],
        preferred_colors=["White", "Navy Blue", "Black", "Cream", "Grey", "Blue", "Beige"],
        disliked_colors=["Neon", "Yellow", "Orange", "Magenta"],
        current_season="Fall",
        gender="Women",
    )
    req = OutfitRequestBO2(occasion="University", season="Fall", catalog_mode="pilot_v3", top_k=3)
    outfits = recommend_outfits_bo2(req, profile)

    assert len(outfits) >= 1, "Expected at least 1 outfit recommendation"
    has_striped = False
    for idx, o in enumerate(outfits, 1):
        patterns = [normalize_pattern_bo2(it.pattern) for it in o.items]
        print(f"  Look {idx} patterns: {patterns} [{o.scores.match_percentage}%]")
        if "Striped" in patterns:
            has_striped = True

    assert has_striped, "Expected at least one outfit in Top-3 to feature a Striped piece"
    print("[T11 PASS] Live Pilot V3 recommendations with 'I like patterns' promoted Striped piece.")


# ---------------------------------------------------------------------------
# T12: Live Pilot V3 end-to-end: Hard exclusion of newly added colors
# ---------------------------------------------------------------------------

def test_end_to_end_pilot_v3_disliked_new_colors():
    """T12: Disliking newly supported colors (Taupe, Pink, Rust) hard-excludes them from recommendations."""
    profile = UserProfileBO2(
        preferred_colors=["White", "Navy Blue", "Black"],
        disliked_colors=["Taupe", "Pink", "Rust", "Neon", "Yellow", "Orange"],
        current_season="Fall",
        gender="Women",
    )
    req = OutfitRequestBO2(occasion="Casual", season="Fall", catalog_mode="pilot_v3", top_k=3)
    outfits = recommend_outfits_bo2(req, profile)

    assert len(outfits) >= 1, "Expected recommendations to succeed"
    disliked_set = _expand_color_aliases("Taupe") | _expand_color_aliases("Pink") | _expand_color_aliases("Rust")

    for idx, o in enumerate(outfits, 1):
        for it in o.items:
            assert not _has_disliked_color(it, disliked_set), (
                f"Disliked color leaked into outfit {idx}: {it.name} ({it.color}, secondary={it.secondary_colors})"
            )
            print(f"  Look {idx} item: {it.name} — color={it.color} (ALLOWED)")

    print("[T12 PASS] Live Pilot V3 recommendations strictly excluded disliked Taupe, Pink, and Rust.")


if __name__ == "__main__":
    pytest.main([__file__, "-v", "--tb=short"])

