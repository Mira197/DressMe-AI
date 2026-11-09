"""Offline foundation checks; test inputs are fixtures, not model outputs."""

from decimal import Decimal
import os
from pathlib import Path
import subprocess
import sys

import pytest
from pydantic import ValidationError

from ai.agents.bo4_farah_smart_shopping.bo4_farah_config import BO4FarahSettings
from ai.agents.bo4_farah_smart_shopping.bo4_farah_schemas import (
    BudgetContext, ShoppingDecision, ShoppingProduct, ShoppingRequest, WardrobeItem,
)
from ai.agents.bo4_farah_smart_shopping.bo4_farah_state import create_bo4_farah_state


@pytest.fixture
def clean_settings_environment(monkeypatch):
    for field in BO4FarahSettings.model_fields:
        monkeypatch.delenv(field, raising=False)


@pytest.mark.parametrize("amount", [Decimal("0"), "0", "19.990", "1000000.01"])
def test_exact_money(amount):
    product = ShoppingProduct(product_id="fixture", price=amount)
    budget = BudgetContext(budget=amount)
    assert product.price == budget.budget == Decimal(amount)
    restored = ShoppingProduct.model_validate_json(product.model_dump_json())
    assert restored.price == product.price
    assert Decimal("0.1") + Decimal("0.2") == Decimal("0.3")


@pytest.mark.parametrize("amount", ["-1", "NaN", "Infinity", "-Infinity", "bad", 0.1, True, 12])
def test_invalid_money(amount):
    with pytest.raises(ValidationError):
        ShoppingProduct(product_id="fixture", price=amount)
    with pytest.raises(ValidationError):
        BudgetContext(budget=amount)


@pytest.mark.parametrize("field", ["compatibility_score", "redundancy_score", "budget_score", "confidence"])
@pytest.mark.parametrize("score", [-0.01, 1.01, float("nan"), float("inf"), "0.5", True])
def test_invalid_scores(field, score):
    with pytest.raises(ValidationError):
        ShoppingDecision(user_id="fixture-user", product_id="fixture", recommendation="consider",
                         explanation="Test fixture", **{field: score})


@pytest.mark.parametrize("score", [0.0, 0.5, 1.0, None])
def test_valid_scores(score):
    decision = ShoppingDecision(user_id="fixture-user", product_id="fixture",
                                recommendation="consider", explanation="Test fixture",
                                compatibility_score=score, redundancy_score=score,
                                budget_score=score, confidence=score)
    assert decision.compatibility_score == score
    with pytest.raises(ValidationError):
        decision.confidence = 2.0


@pytest.mark.parametrize("recommendation", ["buy", "skip", "consider", "insufficient_information"])
def test_allowed_recommendations(recommendation):
    assert ShoppingDecision(user_id="u", product_id="p", recommendation=recommendation,
                            explanation="Test fixture").recommendation == recommendation


def test_unknown_recommendation_rejected():
    with pytest.raises(ValidationError):
        ShoppingDecision(user_id="u", product_id="p", recommendation="approved",
                         explanation="Test fixture")


def test_missing_information():
    product = ShoppingProduct(product_id="p")
    request = ShoppingRequest(user_id="u", product=product)
    assert product.price is None and product.currency is None and product.image_path is None
    assert request.wardrobe_items is None and request.budget is None
    assert WardrobeItem(product_id="w").category is None
    assert BudgetContext().budget is None
    assert ShoppingRequest(user_id="u", product=product, wardrobe_items=[]).wardrobe_items == []


@pytest.mark.parametrize("values", [{"product_id": 1}, {"product_id": " "},
                                    {"product_id": "p", "currency": "eur"},
                                    {"product_id": "p", "currency": "EURO"},
                                    {"product_id": "p", "unexpected": 1}])
def test_strict_contract(values):
    with pytest.raises(ValidationError):
        ShoppingProduct(**values)


def test_defaults(clean_settings_environment):
    settings = BO4FarahSettings()
    assert settings.BO4_AGENT_NAME == "bo4_farah_smart_shopping"
    assert settings.BO4_QDRANT_COLLECTION == "dressme_bo4_farah_shopping_knowledge"
    assert settings.BO4_CLIP_MODEL_NAME == "openai/clip-vit-base-patch32"
    assert settings.BO4_SIMILARITY_THRESHOLD == 0.85
    assert settings.QDRANT_URL is None and settings.QDRANT_API_KEY is None


def test_environment_settings(clean_settings_environment, monkeypatch):
    monkeypatch.setenv("QDRANT_URL", "https://qdrant.example.org")
    monkeypatch.setenv("QDRANT_API_KEY", "fixture-secret")
    monkeypatch.setenv("BO4_SIMILARITY_THRESHOLD", "0.7")
    settings = BO4FarahSettings()
    assert str(settings.QDRANT_URL) == "https://qdrant.example.org/"
    assert settings.BO4_SIMILARITY_THRESHOLD == 0.7
    assert settings.QDRANT_API_KEY.get_secret_value() == "fixture-secret"
    assert "fixture-secret" not in repr(settings)


def test_collection_isolation(clean_settings_environment, monkeypatch):
    monkeypatch.setenv("BO4_QDRANT_COLLECTION", "another_bo_collection")
    with pytest.raises(ValidationError):
        BO4FarahSettings()
    with pytest.raises(ValidationError):
        BO4FarahSettings(BO4_QDRANT_COLLECTION="another_bo_collection")


@pytest.mark.parametrize("threshold", ["-0.1", "1.1", "nan", "inf"])
def test_invalid_threshold(clean_settings_environment, monkeypatch, threshold):
    monkeypatch.setenv("BO4_SIMILARITY_THRESHOLD", threshold)
    with pytest.raises(ValidationError):
        BO4FarahSettings()


def test_state_independence():
    request = ShoppingRequest(user_id="u", product=ShoppingProduct(product_id="p"),
                              wardrobe_items=[WardrobeItem(product_id="w")])
    first = create_bo4_farah_state(request)
    second = create_bo4_farah_state(request)
    first["errors"].append("Fixture error")
    first["wardrobe_context"][0].color = "blue"
    assert second["errors"] == []
    assert request.wardrobe_items[0].color is None
    assert second["wardrobe_context"][0].color is None
    assert first["decision"] is None
    assert all(value is None for value in first["computed_scores"].values())
    assert create_bo4_farah_state(ShoppingRequest(user_id="u", product=request.product))["wardrobe_context"] is None


def test_fresh_import_and_state_without_clip_qdrant_or_network():
    # A fresh interpreter also detects forbidden imports hidden by pytest's module cache.
    script = '''
import importlib.abc
import socket
import sys
class BlockInfrastructure(importlib.abc.MetaPathFinder):
    def find_spec(self, fullname, path=None, target=None):
        if fullname.startswith(("torch", "transformers", "qdrant_client", "ai.vision", "ai.rag", "backend")):
            raise AssertionError("Forbidden infrastructure import: " + fullname)
sys.meta_path.insert(0, BlockInfrastructure())
def blocked(*args, **kwargs):
    raise AssertionError("Network access is forbidden")
class BlockedSocket(socket.socket):
    def __init__(self, *args, **kwargs):
        blocked()
socket.socket = BlockedSocket
socket.create_connection = blocked
socket.getaddrinfo = blocked
from ai.agents.bo4_farah_smart_shopping.bo4_farah_config import BO4FarahSettings
from ai.agents.bo4_farah_smart_shopping.bo4_farah_schemas import ShoppingRequest, ShoppingProduct
from ai.agents.bo4_farah_smart_shopping.bo4_farah_state import create_bo4_farah_state
assert create_bo4_farah_state(ShoppingRequest(user_id="u", product=ShoppingProduct(product_id="p")))["decision"] is None
assert BO4FarahSettings(_env_file=None).QDRANT_URL is None
'''
    environment = os.environ.copy()
    for field in BO4FarahSettings.model_fields:
        environment.pop(field, None)
    environment["PYTHONDONTWRITEBYTECODE"] = "1"
    result = subprocess.run([sys.executable, "-B", "-c", script],
                            cwd=Path(__file__).resolve().parents[4], env=environment,
                            capture_output=True, text=True, timeout=30)
    assert result.returncode == 0, result.stdout + result.stderr
