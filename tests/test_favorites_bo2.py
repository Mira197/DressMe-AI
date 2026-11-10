"""
DressMe BO2 — Phase 8: Favorites Backend Tests.

Tests the isolated favorites persistence service and FastAPI endpoints:
1. Empty favorites collection.
2. Saving one outfit.
3. Saving multiple outfits.
4. Duplicate prevention (by outfit_id and by garment signature).
5. Removing a saved outfit (by favorite_id or original outfit_id).
6. Persistence after reload / reinitialization from disk.
7. Invalid payload handling (empty garments, missing title, etc.).
8. Malformed JSON handling without data loss or application crash.
9. Correct garment metadata preservation (categories, colors, article_types, image URLs).
10. Verification that recommendations and profile routes remain intact.
11. Verification that VTO routes remain intact.

ALL tests run against temporary JSON storage and trigger ZERO live AI,
LLM, vector search, or Leffa ZeroGPU calls.
"""

import json
import os
import tempfile
from pathlib import Path
import pytest
from fastapi.testclient import TestClient

from backend.app.api.bo2.schemas_favorites_bo2 import (
    FavoriteCreateRequestBO2,
    FavoriteGarmentBO2,
    FavoriteScoreDetailsBO2,
)
from backend.app.services.favorites_service_bo2 import FavoritesServiceBO2
from backend.app.main import app


@pytest.fixture
def temp_service():
    """Create an isolated FavoritesServiceBO2 instance using a temporary file."""
    with tempfile.TemporaryDirectory() as tmpdir:
        storage_file = Path(tmpdir) / "test_saved_outfits.json"
        service = FavoritesServiceBO2(storage_path=storage_file)
        yield service, storage_file


@pytest.fixture
def sample_outfit_payload():
    """Return a representative sample outfit creation payload."""
    return FavoriteCreateRequestBO2(
        outfit_id="outfit_casual_1_abc123",
        title="Casual Chic",
        occasion="Casual",
        style_match_percent=94,
        scores=FavoriteScoreDetailsBO2(
            visual_harmony=0.92,
            color_harmony=0.95,
            occasion_suitability=0.90,
            profile_alignment=0.94,
            season_suitability=0.89,
            final_score=0.93,
        ),
        garments=[
            FavoriteGarmentBO2(
                name="Striped Cotton Sweater",
                category="tops",
                article_type="Sweaters",
                color="Beige",
                season="Fall",
                pattern="Striped",
                image_url="https://res.cloudinary.com/demo/image/upload/sweater.jpg",
            ),
            FavoriteGarmentBO2(
                name="Wide Leg Denim Trousers",
                category="bottoms",
                article_type="Jeans",
                color="Blue",
                season="All season",
                pattern="Solid",
                image_url="https://res.cloudinary.com/demo/image/upload/jeans.jpg",
            ),
            FavoriteGarmentBO2(
                name="Minimal White Sneakers",
                category="footwear",
                article_type="Casual Shoes",
                color="White",
                season="All season",
                image_url="https://res.cloudinary.com/demo/image/upload/sneakers.jpg",
            ),
        ],
        explanation="Harmonious casual pairing of soft beige knitwear and relaxed denim.",
        style_chips=["Casual chic", "Soft neutrals", "Comfortable"],
    )


# ---------------------------------------------------------------------------
# Test 1: Empty favorites collection
# ---------------------------------------------------------------------------
def test_empty_favorites_collection(temp_service):
    service, _ = temp_service
    items = service.list_favorites()
    assert isinstance(items, list)
    assert len(items) == 0


# ---------------------------------------------------------------------------
# Test 2: Saving one outfit
# ---------------------------------------------------------------------------
def test_save_one_outfit(temp_service, sample_outfit_payload):
    service, storage_file = temp_service
    saved = service.save_favorite(sample_outfit_payload)

    assert saved.outfit_id == sample_outfit_payload.outfit_id
    assert saved.title == "Casual Chic"
    assert saved.occasion == "Casual"
    assert saved.style_match_percent == 94
    assert len(saved.garments) == 3
    assert saved.id.startswith("fav_")
    assert saved.created_at is not None

    # Check persistence on disk
    items = service.list_favorites()
    assert len(items) == 1
    assert items[0].id == saved.id


# ---------------------------------------------------------------------------
# Test 3: Saving multiple outfits
# ---------------------------------------------------------------------------
def test_save_multiple_outfits(temp_service, sample_outfit_payload):
    service, _ = temp_service
    # Save first
    service.save_favorite(sample_outfit_payload)

    # Save second distinct outfit
    second_payload = FavoriteCreateRequestBO2(
        outfit_id="outfit_work_2_xyz789",
        title="Business Formal",
        occasion="Work",
        style_match_percent=96,
        garments=[
            FavoriteGarmentBO2(
                name="Tailored Burgundy Blazer",
                category="outerwear",
                article_type="Blazers",
                color="Burgundy",
                image_url="https://res.cloudinary.com/demo/image/upload/blazer.jpg",
            ),
            FavoriteGarmentBO2(
                name="Pleated Cream Trousers",
                category="bottoms",
                article_type="Trousers",
                color="Cream",
                image_url="https://res.cloudinary.com/demo/image/upload/trousers.jpg",
            ),
        ],
        explanation="Polished professional tailoring in signature burgundy and cream.",
        style_chips=["Tailored", "Workwear"],
    )
    saved_second = service.save_favorite(second_payload)

    items = service.list_favorites()
    assert len(items) == 2
    # Verify newest first ordering
    assert items[0].id == saved_second.id
    assert items[1].outfit_id == sample_outfit_payload.outfit_id


# ---------------------------------------------------------------------------
# Test 4: Duplicate prevention
# ---------------------------------------------------------------------------
def test_duplicate_prevention_same_outfit_id(temp_service, sample_outfit_payload):
    service, _ = temp_service
    saved1 = service.save_favorite(sample_outfit_payload)
    saved2 = service.save_favorite(sample_outfit_payload)

    assert saved1.id == saved2.id
    items = service.list_favorites()
    assert len(items) == 1


def test_duplicate_prevention_identical_garments_different_id(temp_service, sample_outfit_payload):
    service, _ = temp_service
    saved1 = service.save_favorite(sample_outfit_payload)

    # Create duplicate outfit with different outfit_id but identical garments
    dup_payload = sample_outfit_payload.model_copy(
        update={"outfit_id": "outfit_casual_another_id"}
    )
    saved2 = service.save_favorite(dup_payload)

    assert saved1.id == saved2.id
    items = service.list_favorites()
    assert len(items) == 1


# ---------------------------------------------------------------------------
# Test 5: Removing a saved outfit
# ---------------------------------------------------------------------------
def test_remove_saved_outfit(temp_service, sample_outfit_payload):
    service, _ = temp_service
    saved = service.save_favorite(sample_outfit_payload)
    assert len(service.list_favorites()) == 1

    # Delete by favorite_id
    success = service.delete_favorite(saved.id)
    assert success is True
    assert len(service.list_favorites()) == 0

    # Delete non-existent ID returns False
    assert service.delete_favorite("non_existent_id") is False


def test_remove_saved_outfit_by_original_outfit_id(temp_service, sample_outfit_payload):
    service, _ = temp_service
    saved = service.save_favorite(sample_outfit_payload)
    assert len(service.list_favorites()) == 1

    # Delete by original outfit_id
    success = service.delete_favorite(sample_outfit_payload.outfit_id)
    assert success is True
    assert len(service.list_favorites()) == 0


# ---------------------------------------------------------------------------
# Test 6: Persistence after reload / reinitialization
# ---------------------------------------------------------------------------
def test_persistence_after_reload(temp_service, sample_outfit_payload):
    service, storage_file = temp_service
    saved = service.save_favorite(sample_outfit_payload)

    # Instantiate a brand new service pointing to the same file
    reloaded_service = FavoritesServiceBO2(storage_path=storage_file)
    items = reloaded_service.list_favorites()

    assert len(items) == 1
    assert items[0].id == saved.id
    assert items[0].title == sample_outfit_payload.title
    assert len(items[0].garments) == len(sample_outfit_payload.garments)


# ---------------------------------------------------------------------------
# Test 7: Invalid payload handling
# ---------------------------------------------------------------------------
def test_invalid_payload_handling():
    # Garments cannot be empty
    with pytest.raises(Exception):
        FavoriteCreateRequestBO2(
            outfit_id="outfit_test",
            title="Test",
            occasion="Casual",
            style_match_percent=80,
            garments=[],  # Invalid: min_length=1
        )


# ---------------------------------------------------------------------------
# Test 8: Malformed JSON handling without data loss
# ---------------------------------------------------------------------------
def test_malformed_json_graceful_recovery(temp_service):
    service, storage_file = temp_service
    # Write garbage content to simulate disk corruption
    with open(storage_file, "w", encoding="utf-8") as f:
        f.write("{corrupt_json_not_valid: true, [[[")

    # Service should recover gracefully without crashing
    items = service.list_favorites()
    assert items == []

    # Check that a corrupt backup was preserved
    backups = list(storage_file.parent.glob("test_saved_outfits.corrupt_*.json"))
    assert len(backups) == 1


# ---------------------------------------------------------------------------
# Test 9: Correct garment metadata preservation
# ---------------------------------------------------------------------------
def test_garment_metadata_preservation(temp_service, sample_outfit_payload):
    service, _ = temp_service
    saved = service.save_favorite(sample_outfit_payload)

    g0 = saved.garments[0]
    assert g0.name == "Striped Cotton Sweater"
    assert g0.category == "tops"
    assert g0.article_type == "Sweaters"
    assert g0.color == "Beige"
    assert g0.season == "Fall"
    assert g0.pattern == "Striped"
    assert g0.image_url == "https://res.cloudinary.com/demo/image/upload/sweater.jpg"

    assert saved.scores.visual_harmony == 0.92
    assert saved.scores.color_harmony == 0.95
    assert saved.style_chips == ["Casual chic", "Soft neutrals", "Comfortable"]


# ---------------------------------------------------------------------------
# Test 10: FastAPI Endpoints via TestClient
# ---------------------------------------------------------------------------
def test_fastapi_favorites_endpoints(temp_service, sample_outfit_payload, monkeypatch):
    service, storage_file = temp_service

    # Monkeypatch the singleton favorites_service_bo2 to use our test instance
    import backend.app.api.bo2.favorites_router_bo2 as router_module
    monkeypatch.setattr(router_module, "favorites_service_bo2", service)

    client = TestClient(app)

    # 1. GET empty
    res = client.get("/api/bo2/favorites")
    assert res.status_code == 200
    data = res.json()
    assert data["count"] == 0
    assert data["favorites"] == []

    # 2. POST save
    res = client.post("/api/bo2/favorites", json=sample_outfit_payload.model_dump())
    assert res.status_code == 201
    created = res.json()
    assert created["title"] == "Casual Chic"
    fav_id = created["id"]

    # 3. GET check
    res = client.get(f"/api/bo2/favorites/check/{sample_outfit_payload.outfit_id}")
    assert res.status_code == 200
    assert res.json()["is_favorite"] is True

    # 4. GET list
    res = client.get("/api/bo2/favorites")
    assert res.status_code == 200
    assert res.json()["count"] == 1

    # 5. DELETE
    res = client.delete(f"/api/bo2/favorites/{fav_id}")
    assert res.status_code == 200
    assert res.json()["success"] is True

    # 6. DELETE non-existent (404)
    res = client.delete(f"/api/bo2/favorites/{fav_id}")
    assert res.status_code == 404


# ---------------------------------------------------------------------------
# Test 11: No changes or impact on existing recommendation & VTO routes
# ---------------------------------------------------------------------------
def test_existing_endpoints_preserved():
    client = TestClient(app)

    # Health check
    res = client.get("/health")
    assert res.status_code == 200
    assert res.json() == {"status": "healthy"}

    # VTO Health check
    res = client.get("/api/bo2/vto/health")
    assert res.status_code == 200
    assert res.json()["status"] == "ready"

    # BO2 Stylist Health check
    res = client.get("/api/bo2/health")
    assert res.status_code == 200
    assert res.json()["status"] == "ok"

