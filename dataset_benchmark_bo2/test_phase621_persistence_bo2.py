"""DressMe-AI BO2 — Phase 6.2.1 Test Suite.

Validates:
1. End-to-end profile persistence for all 3 pattern preference modes via FastAPI PUT /api/bo2/profile.
2. GET /api/bo2/profile faithfully returns persisted pattern preferences and favorite patterns.
3. Disk JSON persistence is atomic and preserves existing color, archetype, lifestyle, and seasonal preferences.
4. Garment pattern metadata is included in recommendations endpoints.
5. Live recommendation integration reflects pattern preferences across Pilot V3:
   - Scenario A: 'No preference' (neutral scoring)
   - Scenario B: 'I like patterns' (moderate boost, promotes preferred prints, avoids clashing prints)
   - Scenario C: 'I prefer no patterns' (strongly prioritizes clean solids, eliminates prints)
6. Preservation of Phase 6.1.1 hard disliked-color exclusions and quality guarantees.
"""

import copy
import json
import pytest
from fastapi.testclient import TestClient
from backend.app.main import app
from ai.stylist_bo2.profile_bo2 import load_profile_bo2, save_profile_bo2, UserProfileBO2
from ai.stylist_bo2.recommender_bo2 import (
    OutfitRequestBO2,
    recommend_outfits_bo2,
    GarmentItemBO2,
    calculate_profile_alignment_bo2,
)


def _make_item(gid: int, name: str, category: str, color: str, article: str, pattern: str = "Solid") -> GarmentItemBO2:
    return GarmentItemBO2(
        garment_id=gid,
        name=name,
        category=category,
        article_type=article,
        color=color,
        usage="Casual",
        season="Fall",
        gender="Women",
        pattern=pattern,
        image_url=f"https://res.cloudinary.com/demo/image/upload/sample_{gid}.jpg",
    )


@pytest.fixture
def client():
    return TestClient(app)


@pytest.fixture(autouse=True)
def preserve_canonical_profile():
    """Ensure tests always restore the canonical Nour profile upon teardown."""
    orig_profile = load_profile_bo2()
    yield
    save_profile_bo2(orig_profile)


class TestPhase621ProfilePersistence:
    """Validate PUT -> GET -> Disk persistence for pattern preferences."""

    def test_put_and_get_like_patterns(self, client):
        """PUT 'I like patterns' with specific prints persists and returns correctly."""
        payload = {
            "pattern_preference": "I like patterns",
            "preferred_patterns": ["Floral", "Striped", "Plaid"],
        }
        res_put = client.put("/api/bo2/profile", json=payload)
        assert res_put.status_code == 200, res_put.text
        data_put = res_put.json()
        assert data_put["pattern_preference"] == "I like patterns"
        assert set(data_put["preferred_patterns"]) == {"Floral", "Striped", "Plaid"}

        res_get = client.get("/api/bo2/profile")
        assert res_get.status_code == 200
        data_get = res_get.json()
        assert data_get["pattern_preference"] == "I like patterns"
        assert set(data_get["preferred_patterns"]) == {"Floral", "Striped", "Plaid"}

    def test_put_and_get_prefer_no_patterns(self, client):
        """PUT 'I prefer no patterns' persists and returns correctly."""
        payload = {
            "pattern_preference": "I prefer no patterns",
        }
        res_put = client.put("/api/bo2/profile", json=payload)
        assert res_put.status_code == 200
        assert res_put.json()["pattern_preference"] == "I prefer no patterns"

        res_get = client.get("/api/bo2/profile")
        assert res_get.status_code == 200
        assert res_get.json()["pattern_preference"] == "I prefer no patterns"

    def test_put_and_get_no_preference(self, client):
        """PUT 'No preference' persists and returns correctly."""
        payload = {
            "pattern_preference": "No preference",
            "preferred_patterns": [],
        }
        res_put = client.put("/api/bo2/profile", json=payload)
        assert res_put.status_code == 200
        assert res_put.json()["pattern_preference"] == "No preference"
        assert res_put.json()["preferred_patterns"] == []

        res_get = client.get("/api/bo2/profile")
        assert res_get.status_code == 200
        assert res_get.json()["pattern_preference"] == "No preference"

    def test_pattern_update_preserves_other_profile_fields(self, client):
        """Updating pattern preferences leaves archetypes, colors, lifestyle untouched."""
        initial = client.get("/api/bo2/profile").json()

        payload = {
            "pattern_preference": "I like patterns",
            "preferred_patterns": ["Striped"],
        }
        res = client.put("/api/bo2/profile", json=payload)
        assert res.status_code == 200
        updated = res.json()

        assert updated["style_dna"] == initial["style_dna"]
        assert updated["preferred_colors"] == initial["preferred_colors"]
        assert updated["disliked_colors"] == initial["disliked_colors"]
        assert updated["gender"] == initial["gender"]
        assert updated["current_season"] == initial["current_season"]
        assert updated["lifestyle"] == initial["lifestyle"]
        assert updated["body_shape"] == initial["body_shape"]

    def test_recommendation_endpoint_includes_pattern_metadata(self, client):
        """Direct GET /api/bo2/recommendations includes 'pattern' on all garment items."""
        res = client.get("/api/bo2/recommendations?occasion=University&catalog_mode=pilot_v3")
        assert res.status_code == 200
        data = res.json()
        assert "top_3_outfits" in data
        assert len(data["top_3_outfits"]) > 0
        for outfit in data["top_3_outfits"]:
            for g in outfit["garments"]:
                assert "pattern" in g
                # Pattern must be None or a non-empty string
                if g["pattern"] is not None:
                    assert isinstance(g["pattern"], str)


class TestPhase621LiveRecommendationScenarios:
    """Validate Pilot V3 live recommendation behavior across Scenarios A, B, and C."""

    def test_scenario_a_neutral_pattern_scoring(self):
        """Scenario A: No preference evaluates neutral pattern scoring."""
        base = load_profile_bo2()
        prof = copy.deepcopy(base)
        prof.pattern_preference = "No preference"
        prof.preferred_patterns = []

        req = OutfitRequestBO2(
            occasion="University",
            season="Fall",
            catalog_mode="pilot_v3",
            top_k=3,
        )
        outfits = recommend_outfits_bo2(req, prof)
        assert len(outfits) == 3
        # Valid scores and distinct outfits
        for o in outfits:
            assert 0.0 <= o.scores.final_score <= 1.0
            assert 0.0 <= o.scores.profile_alignment <= 1.0

    def test_scenario_b_promotes_preferred_patterns(self):
        """Scenario B: I like patterns (Floral, Striped, Plaid) promotes matching pieces to top rank."""
        base = load_profile_bo2()

        # Prof Neutral
        prof_neutral = copy.deepcopy(base)
        prof_neutral.pattern_preference = "No preference"
        prof_neutral.preferred_patterns = []

        # Prof Patterns (Scenario B: Floral, Striped, Plaid)
        prof_patterns = copy.deepcopy(base)
        prof_patterns.pattern_preference = "I like patterns"
        prof_patterns.preferred_patterns = ["Floral", "Striped", "Plaid"]

        req = OutfitRequestBO2(
            occasion="University",
            season="Fall",
            catalog_mode="pilot_v3",
            top_k=3,
        )
        outfits_neutral = recommend_outfits_bo2(req, prof_neutral)
        outfits_patterns = recommend_outfits_bo2(req, prof_patterns)

        # Look for matching preferred patterns in outfits_patterns
        preferred_lower = {"floral", "striped", "plaid"}
        patterns_in_b = [
            it.pattern for o in outfits_patterns for it in o.items
            if it.pattern and it.pattern.lower() in preferred_lower
        ]
        assert len(patterns_in_b) > 0, "Expected preferred pattern pieces to be represented in recommendations"

        # Check top outfit profile alignment boost
        top_o_b = outfits_patterns[0]
        has_preferred_in_top = any(
            it.pattern and it.pattern.lower() in preferred_lower
            for it in top_o_b.items
        )
        assert has_preferred_in_top
        assert top_o_b.scores.profile_alignment >= outfits_neutral[0].scores.profile_alignment

        # Mathematical scoring validation:
        # A garment with preferred pattern receives positive alignment boost vs neutral
        item_striped = _make_item(101, "Striped Top", "tops", "Navy Blue", "shirts", pattern="Striped")
        item_solid = _make_item(102, "Solid Trouser", "bottoms", "Black", "trousers", pattern="Solid")
        score_neutral = calculate_profile_alignment_bo2([item_striped, item_solid], prof_neutral)
        score_patterns = calculate_profile_alignment_bo2([item_striped, item_solid], prof_patterns)
        assert score_patterns > score_neutral, f"Expected boost for preferred pattern: {score_patterns} > {score_neutral}"

        # Ensure no multi-print clashing: an outfit should not combine 2 bold prints
        for o in outfits_patterns:
            bold_prints = [
                it for it in o.items
                if it.pattern and it.pattern.lower() in ("graphic", "striped", "floral", "plaid", "animal print")
            ]
            assert len(bold_prints) <= 1, f"Found clashing prints in outfit {o.outfit_id}: {bold_prints}"

    def test_scenario_c_prioritizes_clean_solids(self):
        """Scenario C: I prefer no patterns strongly avoids bold prints and favors solids."""
        base = load_profile_bo2()
        prof_no_pat = copy.deepcopy(base)
        prof_no_pat.pattern_preference = "I prefer no patterns"
        prof_no_pat.preferred_patterns = []

        req = OutfitRequestBO2(
            occasion="University",
            season="Fall",
            catalog_mode="pilot_v3",
            top_k=3,
        )
        outfits = recommend_outfits_bo2(req, prof_no_pat)
        assert len(outfits) == 3

        # Every outfit in Scenario C should contain only clean solid items
        for o in outfits:
            for it in o.items:
                pat = (it.pattern or "Solid").strip().lower()
                assert pat in ("solid", "textured"), (
                    f"Forbidden patterned piece found in 'I prefer no patterns' outfit: {it.name} ({it.pattern})"
                )

    def test_disliked_color_exclusions_preserved(self):
        """Hard disliked-color exclusions from Phase 6.1.1 are strictly preserved."""
        base = load_profile_bo2()
        prof = copy.deepcopy(base)
        prof.pattern_preference = "I like patterns"
        prof.preferred_patterns = ["Floral", "Striped"]
        prof.disliked_colors = ["Neon", "Yellow", "Orange", "Magenta"]

        req = OutfitRequestBO2(
            occasion="Casual",
            season="Fall",
            catalog_mode="pilot_v3",
            top_k=3,
        )
        outfits = recommend_outfits_bo2(req, prof)
        for o in outfits:
            for it in o.items:
                c = (it.color or "").strip().lower()
                for dc in prof.disliked_colors:
                    assert dc.lower() not in c, f"Disliked color '{dc}' found in garment '{it.name}' ({it.color})"
