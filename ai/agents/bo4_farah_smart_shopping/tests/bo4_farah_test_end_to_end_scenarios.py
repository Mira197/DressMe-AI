from decimal import Decimal
import io
import shutil
import uuid
from PIL import Image
import pytest
from starlette.testclient import TestClient

from ai.agents.bo4_farah_smart_shopping.bo4_farah_api import create_app
from ai.agents.bo4_farah_smart_shopping.bo4_farah_image_service import ImageStore
from ai.agents.bo4_farah_smart_shopping.data.bo4_farah_dataset_validator import BO4_ROOT


def synthetic_image(color='red', fmt='PNG'):
    stream = io.BytesIO()
    Image.new('RGB', (8, 8), color).save(stream, format=fmt)
    return stream.getvalue()


@pytest.fixture
def client_and_store(monkeypatch):
    # This module tests local recovery, never the operator's live provider.
    monkeypatch.setenv('BO4_FARAH_ALLOW_GROQ_API','0')
    root = BO4_ROOT / f"bo4_farah_test_e2e_{uuid.uuid4().hex}"
    root.mkdir(parents=True, exist_ok=True)
    store = ImageStore(root / "bo4_farah_uploads")
    app = create_app(store=store, load_trained_compatibility=False, local_visual_demo=False)
    client = TestClient(app)
    try:
        yield client, store
    finally:
        shutil.rmtree(root, ignore_errors=True)


def _upload(client, color="red"):
    res = client.post("/bo4/images", content=synthetic_image(color), headers={"Content-Type": "image/png"})
    assert res.status_code == 201
    return res.json()["image_id"]


def test_scenario_1_affordable_category_combination_is_not_compatibility_evidence(client_and_store):
    client, _ = client_and_store
    candidate_id = _upload(client, "green")
    bottom_id = _upload(client, "blue")
    shoes_id = _upload(client, "black")
    
    payload = {
        "candidate": {"image_id": candidate_id, "category": "tops"},
        "wardrobe": [
            {"image_id": bottom_id, "category": "bottoms"},
            {"image_id": shoes_id, "category": "footwear"},
        ],
        "price": "60",
        "budget": "150",
        "currency": "TND",
        "provider": "local",
        "cloud_consent": False,
    }
    res = client.post("/bo4/analyze", json=payload)
    assert res.status_code == 200, res.text
    data = res.json()
    # Colored synthetic rectangles have categories, no labeled compatibility or
    # declared shopping need. Generated compositions cannot justify purchase.
    assert data["shopping_verdict"] == "REVIEW"
    assert data["decision"]["recommendation"] == "insufficient_information"
    assert data['purchase_assessment']['idea_count']>0
    assert data['decision_criteria']['style_compatibility_validated'] is False


def test_scenario_2_budget_exceeded_skips(client_and_store):
    client, _ = client_and_store
    candidate_id = _upload(client, "yellow")
    wardrobe_id = _upload(client, "blue")

    payload = {
        "candidate": {"image_id": candidate_id, "category": "tops"},
        "wardrobe": [{"image_id": wardrobe_id, "category": "bottoms"}],
        "price": "250",
        "budget": "100",
        "currency": "TND",
        "provider": "local",
    }
    res = client.post("/bo4/analyze", json=payload)
    assert res.status_code == 200, res.text
    data = res.json()
    assert data["shopping_verdict"] == "SKIP"
    assert data["decision"]["recommendation"] == "skip"
    assert "exceeds" in data["decision"]["explanation"].lower() or "dépasse" in data["decision"]["explanation"].lower()


def test_scenario_3_duplicate_photo_needs_local_clarification(client_and_store):
    client, _ = client_and_store
    bytes_data = synthetic_image("purple")
    res1 = client.post("/bo4/images", content=bytes_data, headers={"Content-Type": "image/png"})
    res2 = client.post("/bo4/images", content=bytes_data, headers={"Content-Type": "image/png"})
    
    payload = {
        "candidate": {"image_id": res1.json()["image_id"], "category": "tops"},
        "wardrobe": [{"image_id": res2.json()["image_id"], "category": "tops"}],
        "price": "50",
        "budget": "100",
        "currency": "TND",
        "provider": "local",
    }
    res = client.post("/bo4/analyze", json=payload)
    assert res.status_code == 200, res.text
    data = res.json()
    # Identical photo bytes establish an image match, not physical ownership or
    # catalog identity. The local conservative policy asks for clarification.
    assert data["shopping_verdict"] == "REVIEW"
    assert data['image_evidence']['exact_match_image_ids']==[res2.json()['image_id']]
    assert data['image_evidence']['product_identity_verified'] is False


def test_scenario_4_missing_data_returns_review(client_and_store):
    client, _ = client_and_store
    candidate_id = _upload(client, "orange")

    # No wardrobe items, no price, no budget
    payload = {
        "candidate": {"image_id": candidate_id, "category": "tops"},
        "provider": "local",
    }
    res = client.post("/bo4/analyze", json=payload)
    assert res.status_code == 200, res.text
    data = res.json()
    assert data["shopping_verdict"] == "REVIEW"
    assert data["decision"]["recommendation"] == "insufficient_information"


def test_scenario_5_groq_disabled_fallback_works(client_and_store):
    client, _ = client_and_store
    candidate_id = _upload(client, "green")
    bottom_id = _upload(client, "blue")
    shoes_id = _upload(client, "black")

    payload = {
        "candidate": {"image_id": candidate_id, "category": "tops"},
        "wardrobe": [
            {"image_id": bottom_id, "category": "bottoms"},
            {"image_id": shoes_id, "category": "footwear"},
        ],
        "price": "60",
        "budget": "150",
        "currency": "TND",
        "provider": "groq",
        "cloud_consent": True,
    }
    res = client.post("/bo4/analyze", json=payload)
    assert res.status_code == 200, res.text
    data = res.json()
    assert data["mode"] == "local_tools_no_llm"
    assert data["shopping_verdict"] == "REVIEW"
    assert data['provider_warning']=='groq_server_disabled'
