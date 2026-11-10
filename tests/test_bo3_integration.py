"""Exercise the BO3 route without downloading models or touching services."""
import io
import sys
import types

from fastapi.testclient import TestClient
from PIL import Image

from backend.app.bo3_main import app


def test_color_analysis_route_preserves_input_and_output(monkeypatch):
    seen = {}

    class Agent:
        def analyze_image(self, image, style_preference=None, image_bytes=None):
            seen.update(size=image.size, preference=style_preference)
            return {"palette": {"recommended_colors": [{"name": "Cream", "hex": "#abcdef"}]}}

    module = types.ModuleType("ai.agents.color_agent.agent")
    module.PersonalColorAnalysisAgent = Agent
    monkeypatch.setitem(sys.modules, module.__name__, module)
    image = io.BytesIO()
    Image.new("RGB", (8, 8)).save(image, format="PNG")
    response = TestClient(app).post(
        "/color-analysis/analyze",
        files={"image": ("portrait.png", image.getvalue(), "image/png")},
        data={"style_preference": "casual"},
    )
    assert response.status_code == 200
    assert seen == {"size": (8, 8), "preference": "casual"}
    assert response.json()["palette"]["recommended_colors"] == [
        {"name": "Cream", "hex": "#ABCDEF", "resolved": True}
    ]
    assert "/color-analysis/analyze" in app.openapi()["paths"]
