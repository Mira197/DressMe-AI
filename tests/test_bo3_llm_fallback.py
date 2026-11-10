"""Exercise BO3's graph and API when optional Groq calls fail."""
import io
import asyncio
from types import SimpleNamespace

import groq
import httpx
import pytest
from fastapi.testclient import TestClient
from PIL import Image

from ai.agents.color_agent import bo3_llm, bo3_llm_reasoner, bo3_nodes
from backend.app.bo3_main import app
from backend.app.services import color_resolver


@pytest.fixture
def controlled_perception(monkeypatch):
    monkeypatch.delenv("BO3_HAIRCLIP_API_URL", raising=False)
    monkeypatch.setattr(bo3_nodes, "assess_capture_quality", lambda image: {"usable": True, "quality_score": 1, "warnings": []})
    monkeypatch.setattr(bo3_nodes, "detect_face", lambda image: {"bbox": [0, 0, 8, 8], "crop": image})
    monkeypatch.setattr(bo3_nodes, "detect_landmarks", lambda image: {"available": False})
    monkeypatch.setattr(bo3_nodes, "parse_face", lambda crop: None)
    monkeypatch.setattr(bo3_nodes, "extract_facial_regions", lambda *args, **kwargs: {})
    color = {"rgb": [100, 80, 60], "lab": [50, 10, 10], "hex": "#64503C"}
    monkeypatch.setattr(bo3_nodes, "describe_regions", lambda regions: {"skin_average": color, "hair": color, "eyes_average": color})
    monkeypatch.setattr(bo3_nodes, "analyze_undertone", lambda *args: {"undertone": "warm", "confidence": 0.8})
    monkeypatch.setattr(bo3_nodes, "classify_skin_tone", lambda *args: "light")
    monkeypatch.setattr(bo3_nodes, "classify_hair_color", lambda *args: "medium brown")
    monkeypatch.setattr(bo3_nodes, "classify_eye_color", lambda *args: "hazel")
    monkeypatch.setattr(bo3_nodes, "classify_contrast", lambda *args: "medium")
    result = SimpleNamespace(score=0.9, payload={"dataset_id": 1, "recommended_colors": ["camel"]})
    monkeypatch.setattr(bo3_nodes, "search_by_profile", lambda *args, **kwargs: [result])


def post_image():
    image = io.BytesIO()
    Image.new("RGB", (8, 8)).save(image, format="PNG")
    return TestClient(app).post("/color-analysis/analyze", files={"image": ("test.png", image.getvalue(), "image/png")})


@pytest.mark.parametrize("failure", [
    groq.NotFoundError("model missing", response=httpx.Response(404, request=httpx.Request("POST", "https://example.test")), body=None),
    httpx.ConnectTimeout("timeout"),
    Exception("unexpected error"),
])
def test_api_falls_back_on_llm_failure(controlled_perception, monkeypatch, failure, caplog):
    class BrokenLLM:
        def invoke(self, messages):
            raise failure

    monkeypatch.setattr(bo3_llm, "get_llm_with_tools", lambda: BrokenLLM())
    response = post_image()
    assert response.status_code == 200
    result = response.json()
    assert all(result["profile"].get(field) for field in ("skin_tone", "undertone", "hair_color", "eye_color", "contrast"))
    assert result["palette"]["recommended_colors"][0]["name"] == "camel"
    assert result["hair_recommendations"]["recommended_hair_colors"]
    assert result["agent"]["llm_used"] is False
    assert any("deterministic fallback" in warning for warning in result["warnings"])
    assert "deterministic fallback" in caplog.text


def test_graph_protects_against_unexpected_agent_failure(controlled_perception, monkeypatch):
    def fail(state):
        raise Exception("unexpected failure outside invoke")
    monkeypatch.setattr(bo3_llm, "invoke_reasoning_agent", fail)
    assert post_image().status_code == 200


def test_available_llm_path_is_retained(controlled_perception, monkeypatch):
    monkeypatch.setattr(bo3_llm, "invoke_reasoning_agent", lambda state: SimpleNamespace(content="", tool_calls=[]))
    monkeypatch.setattr(bo3_nodes, "reason_about_palette", lambda *args: {"recommended_colors": [{"name": "camel", "hex": "#C19A6B"}], "explanation": "test", "confidence": 0.8})
    result = post_image().json()
    assert result["agent"]["llm_used"] is True
    assert result["palette"]["recommended_colors"][0]["name"] == "camel"


def test_secondary_groq_calls_fall_back(monkeypatch):
    class BrokenGroq:
        def __init__(self, **kwargs):
            pass

        def with_structured_output(self, schema):
            return self

        def invoke(self, messages):
            raise httpx.ConnectTimeout("timeout")

    monkeypatch.setenv("GROQ_API_KEY", "test-key")
    monkeypatch.setattr("langchain_groq.ChatGroq", BrokenGroq)
    assert bo3_llm_reasoner.reason_about_palette({}, [], ["camel"]) is None
    assert asyncio.run(color_resolver._resolve_with_llm(["unknown shade"])) == {}


def test_api_returns_hair_previews_and_unavailable_fallback(controlled_perception, monkeypatch):
    from ai.agents.color_agent.tools import bo3_hairclip_client
    monkeypatch.setattr(bo3_hairclip_client, "generate_hair_color_preview", lambda image, name: {"success": True, "image_base64": "preview"})
    response = post_image()
    assert response.status_code == 200
    result = response.json()
    assert result["hair_recommendations"]["recommended_hair_colors"]
    assert len(result["hair_tryon"]) == 4
    assert result["hair_tryon"][0]["provider"] == "HairCLIP"
    monkeypatch.setattr(bo3_hairclip_client, "generate_hair_color_preview", lambda image, name: {"success": False, "error": "HairCLIP unavailable (ConnectTimeout)"})
    response = post_image()
    assert response.status_code == 200
    assert response.json()["hair_tryon"] == []
