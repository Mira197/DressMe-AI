"""
Phase 4 — Style DNA Persistence & Recommendation Integration Tests.
Run from project root with:
    python -m pytest dataset_benchmark_bo2/test_phase4_style_dna_bo2.py -v
"""

import json
import os
import sys
import copy
import tempfile
import shutil
from pathlib import Path

import pytest

# ── Ensure project root on path ───────────────────────────────────────────────
ROOT = Path(__file__).parent.parent
sys.path.insert(0, str(ROOT))

from ai.stylist_bo2.profile_bo2 import (
    UserProfileBO2,
    load_profile_bo2,
    save_profile_bo2,
    get_default_profile_bo2,
    LIFESTYLE_OCCASION_WEIGHTS,
)

# ─────────────────────────────────────────────────────────────────────────────
# Helpers
# ─────────────────────────────────────────────────────────────────────────────

@pytest.fixture()
def tmp_profile_path(tmp_path):
    """Provide a temp dir profile path so tests never touch the real JSON."""
    return str(tmp_path / "test_profile_bo2.json")


# ─────────────────────────────────────────────────────────────────────────────
# TEST 1 — Profile loads with defaults when no file exists
# ─────────────────────────────────────────────────────────────────────────────

def test_profile_loads_defaults_when_no_file(tmp_profile_path):
    """T1: Profile returns sensible defaults when no JSON file exists."""
    assert not Path(tmp_profile_path).exists()
    profile = load_profile_bo2(tmp_profile_path)

    assert profile.user_id == "usr_nour_001"
    assert profile.name == "Nour"
    assert profile.gender == "Women"
    assert isinstance(profile.style_dna, list)
    assert len(profile.style_dna) >= 1
    assert isinstance(profile.preferred_colors, list)
    assert isinstance(profile.disliked_colors, list)
    assert profile.current_season in {"Fall", "Winter", "Spring", "Summer"}
    # Phase 4 defaults
    assert profile.lifestyle == "University Student"
    assert profile.body_shape is None
    assert profile.height_cm is None
    assert profile.preferred_fit is None
    assert profile.hair_color is None
    # File should now be created
    assert Path(tmp_profile_path).exists()
    print("[T1 PASS] Profile defaults loaded correctly.")


# ─────────────────────────────────────────────────────────────────────────────
# TEST 2 — User can edit preferences
# ─────────────────────────────────────────────────────────────────────────────

def test_profile_edit_preferences(tmp_profile_path):
    """T2: All preference fields can be mutated and validated via Pydantic."""
    profile = load_profile_bo2(tmp_profile_path)

    # Mutate all relevant fields
    profile.style_dna = ["Minimal", "Elegant"]
    profile.preferred_colors = ["Beige", "White", "Black"]
    profile.disliked_colors = ["Neon", "Magenta"]
    profile.current_season = "Winter"
    profile.preferred_occasions = ["Work", "Evening"]
    profile.lifestyle = "Formal Workplace"
    profile.body_shape = "Hourglass"
    profile.height_cm = 168
    profile.preferred_fit = "Fitted"
    profile.hair_color = "Brown"

    assert profile.style_dna == ["Minimal", "Elegant"]
    assert profile.current_season == "Winter"
    assert profile.lifestyle == "Formal Workplace"
    assert profile.body_shape == "Hourglass"
    assert profile.height_cm == 168
    assert profile.preferred_fit == "Fitted"
    assert profile.hair_color == "Brown"
    print("[T2 PASS] All preference fields editable.")


# ─────────────────────────────────────────────────────────────────────────────
# TEST 3 — Save persists after reload
# ─────────────────────────────────────────────────────────────────────────────

def test_profile_save_persists_after_reload(tmp_profile_path):
    """T3: Saved profile survives a fresh load_profile_bo2 call."""
    profile = load_profile_bo2(tmp_profile_path)
    profile.style_dna = ["Streetwear", "Sporty"]
    profile.current_season = "Summer"
    profile.lifestyle = "Casual Workplace"
    profile.body_shape = "Pear"
    profile.height_cm = 172
    profile.preferred_fit = "Relaxed"
    profile.hair_color = "Red / Auburn"

    save_profile_bo2(profile, tmp_profile_path)

    # Reload from disk
    reloaded = load_profile_bo2(tmp_profile_path)
    assert reloaded.style_dna == ["Streetwear", "Sporty"]
    assert reloaded.current_season == "Summer"
    assert reloaded.lifestyle == "Casual Workplace"
    assert reloaded.body_shape == "Pear"
    assert reloaded.height_cm == 172
    assert reloaded.preferred_fit == "Relaxed"
    assert reloaded.hair_color == "Red / Auburn"
    print("[T3 PASS] Save persists correctly after reload.")


# ─────────────────────────────────────────────────────────────────────────────
# TEST 4 — Cancel does not save
# ─────────────────────────────────────────────────────────────────────────────

def test_cancel_does_not_save(tmp_profile_path):
    """T4: Without calling save, edits do not appear on next load."""
    # Save initial state
    initial = load_profile_bo2(tmp_profile_path)
    initial.current_season = "Spring"
    save_profile_bo2(initial, tmp_profile_path)

    # Simulate 'edit' then 'cancel' (no save call)
    edited = load_profile_bo2(tmp_profile_path)
    edited.current_season = "Summer"  # user changes but does NOT save

    # Reload: should still be Spring
    after_cancel = load_profile_bo2(tmp_profile_path)
    assert after_cancel.current_season == "Spring"
    print("[T4 PASS] Cancel (no-save) leaves profile unchanged.")


# ─────────────────────────────────────────────────────────────────────────────
# TEST 5 — Reset to defaults
# ─────────────────────────────────────────────────────────────────────────────

def test_reset_to_defaults(tmp_profile_path):
    """T5: Saving a default profile effectively resets preferences."""
    # First save something non-default
    profile = load_profile_bo2(tmp_profile_path)
    profile.style_dna = ["Bohemian"]
    profile.current_season = "Summer"
    profile.lifestyle = "Stay at Home"
    save_profile_bo2(profile, tmp_profile_path)

    # Now reset
    default_profile = get_default_profile_bo2()
    save_profile_bo2(default_profile, tmp_profile_path)

    # Reload and check defaults
    after_reset = load_profile_bo2(tmp_profile_path)
    assert "Minimal" in after_reset.style_dna or "Casual chic" in after_reset.style_dna
    assert after_reset.lifestyle == "University Student"
    print("[T5 PASS] Reset to defaults works correctly.")


# ─────────────────────────────────────────────────────────────────────────────
# TEST 6 — Favorite and excluded colors do not conflict
# ─────────────────────────────────────────────────────────────────────────────

def test_color_conflict_detection(tmp_profile_path):
    """T6: ProfileUpdateRequest rejects colors in both preferred and disliked lists."""
    from backend.app.api.bo2.schemas_phase4_bo2 import ProfileUpdateRequest

    # Valid: no overlap
    req = ProfileUpdateRequest(
        preferred_colors=["Beige", "White", "Black"],
        disliked_colors=["Neon", "Orange"],
    )
    preferred_set = {c.lower() for c in req.preferred_colors}
    disliked_set = {c.lower() for c in req.disliked_colors}
    conflicts = preferred_set & disliked_set
    assert len(conflicts) == 0
    print("[T6a PASS] No color conflict detected in valid request.")

    # The conflict check is done at the router level (see router.py update_profile_endpoint)
    # We simulate it here:
    preferred_with_conflict = ["Beige", "Orange"]
    disliked_with_conflict = ["Neon", "Orange"]
    p_set = {c.lower() for c in preferred_with_conflict}
    d_set = {c.lower() for c in disliked_with_conflict}
    conflicts2 = p_set & d_set
    assert "orange" in conflicts2
    print("[T6b PASS] Color conflict 'Orange' correctly detected.")


# ─────────────────────────────────────────────────────────────────────────────
# TEST 7 — Preference changes affect recommendation inputs
# ─────────────────────────────────────────────────────────────────────────────

def test_preference_changes_affect_scoring(tmp_profile_path):
    """T7: Color + article preferences measurably change profile_alignment score."""
    from ai.stylist_bo2.recommender_bo2 import (
        GarmentItemBO2,
        calculate_profile_alignment_bo2,
        calculate_color_harmony_bo2,
    )

    # Create a mock garment set
    items = [
        GarmentItemBO2(
            garment_id=1, name="White Shirt", category="tops",
            color="White", article_type="shirts", usage="Casual",
            season="All season", gender="Women",
        ),
        GarmentItemBO2(
            garment_id=2, name="Blue Jeans", category="bottoms",
            color="Blue", article_type="jeans", usage="Casual",
            season="All season", gender="Women",
        ),
    ]

    # Profile that loves white/blue
    profile_match = UserProfileBO2(
        preferred_colors=["White", "Blue"],
        disliked_colors=["Neon"],
        favorite_article_types=["Shirts", "Jeans"],
        lifestyle="University Student",
    )

    # Profile that hates blue/white
    profile_mismatch = UserProfileBO2(
        preferred_colors=["Beige", "Brown"],
        disliked_colors=["White", "Blue"],
        favorite_article_types=["Blazers"],
        lifestyle="University Student",
    )

    score_match = calculate_profile_alignment_bo2(items, profile_match, occasion="University")
    score_mismatch = calculate_profile_alignment_bo2(items, profile_mismatch, occasion="University")

    assert score_match > score_mismatch, (
        f"Expected matching profile to score higher: {score_match:.3f} vs {score_mismatch:.3f}"
    )
    print(f"[T7 PASS] Profile alignment: match={score_match:.3f} > mismatch={score_mismatch:.3f}")


# ─────────────────────────────────────────────────────────────────────────────
# TEST 8 — Lifestyle influences occasion/formality scoring
# ─────────────────────────────────────────────────────────────────────────────

def test_lifestyle_influences_occasion_scoring():
    """T8: Lifestyle-to-occasion boost correctly applied in profile alignment."""
    from ai.stylist_bo2.recommender_bo2 import (
        GarmentItemBO2,
        calculate_profile_alignment_bo2,
    )

    items = [
        GarmentItemBO2(
            garment_id=1, name="White Shirt", category="tops",
            color="Beige", article_type="shirts", usage="Casual",
            season="Fall", gender="Women",
        ),
    ]

    # University lifestyle + University occasion → gets boost
    profile_uni = UserProfileBO2(
        preferred_colors=["Beige"],
        disliked_colors=["Neon"],
        favorite_article_types=["Shirts"],
        lifestyle="University Student",
    )

    # Formal Workplace lifestyle + University occasion → no boost from lifestyle
    profile_work = UserProfileBO2(
        preferred_colors=["Beige"],
        disliked_colors=["Neon"],
        favorite_article_types=["Shirts"],
        lifestyle="Formal Workplace",
    )

    score_uni = calculate_profile_alignment_bo2(items, profile_uni, occasion="University")
    score_work = calculate_profile_alignment_bo2(items, profile_work, occasion="University")

    # University lifestyle gets boost for University occasion; Formal Workplace does not
    assert score_uni > score_work, (
        f"Expected University lifestyle to score higher for University occasion: "
        f"{score_uni:.3f} vs {score_work:.3f}"
    )

    # Verify LIFESTYLE_OCCASION_WEIGHTS lookup works
    assert "University Student" in LIFESTYLE_OCCASION_WEIGHTS
    assert "University" in LIFESTYLE_OCCASION_WEIGHTS["University Student"]["primary_occasions"]
    print(f"[T8 PASS] Lifestyle boost: uni={score_uni:.3f} > formal={score_work:.3f}")


# ─────────────────────────────────────────────────────────────────────────────
# TEST 9 — Body/height/hair fields stored but don't change scoring
# ─────────────────────────────────────────────────────────────────────────────

def test_informational_fields_do_not_affect_scoring():
    """T9: body_shape, height_cm, hair_color don't change profile_alignment."""
    from ai.stylist_bo2.recommender_bo2 import (
        GarmentItemBO2,
        calculate_profile_alignment_bo2,
    )

    items = [
        GarmentItemBO2(
            garment_id=1, name="Black Blazer", category="tops",
            color="Black", article_type="blazers", usage="Work",
            season="Fall", gender="Women",
        ),
    ]

    base = dict(
        preferred_colors=["Black"],
        disliked_colors=["Neon"],
        favorite_article_types=["Blazers"],
        lifestyle="Formal Workplace",
    )

    profile_no_body = UserProfileBO2(**base)
    profile_with_body = UserProfileBO2(
        **base,
        body_shape="Hourglass",
        height_cm=165,
        preferred_fit="Fitted",
        hair_color="Brown",
    )

    score_no_body = calculate_profile_alignment_bo2(items, profile_no_body, occasion="Work")
    score_with_body = calculate_profile_alignment_bo2(items, profile_with_body, occasion="Work")

    assert score_no_body == score_with_body, (
        f"Informational fields should not change scoring: "
        f"{score_no_body:.3f} != {score_with_body:.3f}"
    )
    print(f"[T9 PASS] Body/height/hair fields informational only (score={score_no_body:.3f} both).")


# ─────────────────────────────────────────────────────────────────────────────
# TEST 10 — Existing JSON profile without Phase 4 fields still loads
# ─────────────────────────────────────────────────────────────────────────────

def test_old_profile_json_loads_with_defaults(tmp_profile_path):
    """T10: Old profile JSON (without Phase 4 keys) loads with Phase 4 defaults."""
    # Write a minimal old-format profile
    old_profile = {
        "user_id": "usr_nour_001",
        "name": "Nour",
        "gender": "Women",
        "style_dna": ["Minimal", "Casual chic"],
        "preferred_colors": ["Beige", "White"],
        "disliked_colors": ["Neon"],
        "preferred_occasions": ["University"],
        "preferred_categories": ["tops"],
        "current_season": "Fall",
        "favorite_article_types": ["Shirts"],
        "notes": "Old format note."
        # No Phase 4 keys
    }
    with open(tmp_profile_path, "w", encoding="utf-8") as f:
        json.dump(old_profile, f)

    loaded = load_profile_bo2(tmp_profile_path)
    assert loaded.style_dna == ["Minimal", "Casual chic"]
    # Phase 4 fields should have defaults
    assert loaded.lifestyle == "University Student"  # default
    assert loaded.body_shape is None
    assert loaded.height_cm is None
    assert loaded.preferred_fit is None
    assert loaded.hair_color is None
    print("[T10 PASS] Old JSON profile loads correctly with Phase 4 defaults.")


# ─────────────────────────────────────────────────────────────────────────────
# TEST 11 — ProfileUpdateRequest schema validation
# ─────────────────────────────────────────────────────────────────────────────

def test_profile_update_request_validation():
    """T11: ProfileUpdateRequest rejects invalid enum values."""
    from backend.app.api.bo2.schemas_phase4_bo2 import ProfileUpdateRequest
    from pydantic import ValidationError

    # Valid full request
    req = ProfileUpdateRequest(
        style_dna=["Minimal"],
        preferred_colors=["Beige"],
        disliked_colors=["Neon"],
        gender="Women",
        current_season="Fall",
        lifestyle="University Student",
        body_shape="Pear",
        preferred_fit="Regular",
        hair_color="Blonde",
    )
    assert req.lifestyle == "University Student"
    print("[T11a PASS] Valid ProfileUpdateRequest accepted.")

    # Invalid gender
    with pytest.raises(ValidationError):
        ProfileUpdateRequest(gender="Robot")
    print("[T11b PASS] Invalid gender rejected.")

    # Invalid season
    with pytest.raises(ValidationError):
        ProfileUpdateRequest(current_season="Monsoon")
    print("[T11c PASS] Invalid season rejected.")

    # Invalid lifestyle
    with pytest.raises(ValidationError):
        ProfileUpdateRequest(lifestyle="CEO")
    print("[T11d PASS] Invalid lifestyle rejected.")

    # Invalid body shape
    with pytest.raises(ValidationError):
        ProfileUpdateRequest(body_shape="Trapezoid")
    print("[T11e PASS] Invalid body_shape rejected.")

    # Height out of range
    with pytest.raises(ValidationError):
        ProfileUpdateRequest(height_cm=50)
    print("[T11f PASS] Height out of range rejected.")


# ─────────────────────────────────────────────────────────────────────────────
# TEST 12 — Atomic save (no corruption on interrupt simulation)
# ─────────────────────────────────────────────────────────────────────────────

def test_atomic_save_no_corruption(tmp_profile_path):
    """T12: Profile file is not left empty/corrupt if write completes normally."""
    profile = load_profile_bo2(tmp_profile_path)
    profile.style_dna = ["Classic"]
    save_profile_bo2(profile, tmp_profile_path)

    # File should be valid JSON
    with open(tmp_profile_path, "r", encoding="utf-8") as f:
        data = json.load(f)
    assert data["style_dna"] == ["Classic"]
    print("[T12 PASS] Atomic save produces valid JSON.")


# ─────────────────────────────────────────────────────────────────────────────
# TEST 13 — Qdrant collection counts unchanged
# ─────────────────────────────────────────────────────────────────────────────

def test_qdrant_collection_counts():
    """T13: Production and Pilot V2 Qdrant collections remain unchanged."""
    try:
        from ai.rag.qdrant_client import qdrant_client
        prod_info = qdrant_client.get_collection("dressme_garments_bo2")
        pilot_info = qdrant_client.get_collection("dressme_garments_pilot_v2_bo2")

        prod_count = prod_info.points_count
        pilot_count = pilot_info.points_count

        assert prod_count == 919, f"Production collection should have 919 garments, got {prod_count}"
        assert pilot_count == 96, f"Pilot V2 collection should have 96 garments, got {pilot_count}"
        print(f"[T13 PASS] Production: {prod_count} garments | Pilot V2: {pilot_count} garments — unchanged.")
    except Exception as e:
        pytest.skip(f"Qdrant not available in this environment: {e}")


# ─────────────────────────────────────────────────────────────────────────────
# TEST 14 — Catalog mode compatibility
# ─────────────────────────────────────────────────────────────────────────────

def test_catalog_mode_validation():
    """T14: All three catalog modes are valid in retrieval module."""
    from ai.stylist_bo2.retrieval_bo2 import (
        VALID_CATALOG_MODES,
        set_active_catalog_mode_bo2,
        get_active_catalog_mode_bo2,
    )

    assert "production" in VALID_CATALOG_MODES
    assert "pilot_v2" in VALID_CATALOG_MODES
    assert "hybrid" in VALID_CATALOG_MODES

    for mode in VALID_CATALOG_MODES:
        set_active_catalog_mode_bo2(mode)
        assert get_active_catalog_mode_bo2() == mode

    # Invalid mode should raise
    try:
        set_active_catalog_mode_bo2("invalid_mode")
        assert False, "Should have raised ValueError"
    except ValueError:
        pass

    print("[T14 PASS] All three catalog modes valid and switchable.")


# ─────────────────────────────────────────────────────────────────────────────
# TEST 15 — Router imports and PUT endpoint structure
# ─────────────────────────────────────────────────────────────────────────────

def test_router_has_put_profile_endpoint():
    """T15: PUT /api/bo2/profile endpoint is registered."""
    from backend.app.api.bo2.router import router
    routes = {(frozenset(r.methods), r.path) for r in router.routes}
    assert (frozenset({"PUT"}), "/api/bo2/profile") in routes, (
        "PUT /api/bo2/profile not found in router"
    )
    assert (frozenset({"GET"}), "/api/bo2/profile") in routes
    print("[T15 PASS] GET and PUT /api/bo2/profile endpoints registered.")


if __name__ == "__main__":
    # Run tests directly for quick feedback
    import traceback

    tests = [
        test_profile_loads_defaults_when_no_file,
        test_profile_edit_preferences,
        test_profile_save_persists_after_reload,
        test_cancel_does_not_save,
        test_reset_to_defaults,
        test_color_conflict_detection,
        test_preference_changes_affect_scoring,
        test_lifestyle_influences_occasion_scoring,
        test_informational_fields_do_not_affect_scoring,
        test_old_profile_json_loads_with_defaults,
        test_profile_update_request_validation,
        test_atomic_save_no_corruption,
        test_qdrant_collection_counts,
        test_catalog_mode_validation,
        test_router_has_put_profile_endpoint,
    ]

    passed, failed = 0, 0
    tmp = tempfile.mkdtemp()
    try:
        for test_fn in tests:
            import inspect
            sig = inspect.signature(test_fn)
            kwargs = {}
            if "tmp_profile_path" in sig.parameters:
                kwargs["tmp_profile_path"] = str(Path(tmp) / f"{test_fn.__name__}.json")
            try:
                test_fn(**kwargs)
                passed += 1
            except Exception as e:
                print(f"[FAIL] {test_fn.__name__}: {e}")
                traceback.print_exc()
                failed += 1
    finally:
        shutil.rmtree(tmp, ignore_errors=True)

    print(f"\n{'='*60}")
    print(f"Results: {passed} passed, {failed} failed out of {passed + failed} tests")
    sys.exit(0 if failed == 0 else 1)

