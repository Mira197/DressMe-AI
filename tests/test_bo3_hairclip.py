import base64
import io

import httpx
import pytest
from PIL import Image

from ai.agents.color_agent.bo3_nodes import hair_tryon_node
from ai.agents.color_agent.tools import bo3_hairclip_client as client


def png_bytes():
    stream = io.BytesIO()
    Image.new("RGB", (3, 3)).save(stream, format="PNG")
    return stream.getvalue()


@pytest.mark.parametrize(("name", "expected"), [
    ("honey blonde", "blond"), ("golden blonde", "blond"),
    ("light golden brown", "brown"), ("caramel brown", "brown"),
    ("auburn", "red"), ("soft black", "black"), ("silver", "gray"),
    ("unsupported shade", None),
])
def test_color_mapping(name, expected):
    assert client.hairclip_model_color(name) == expected


def test_client_sends_original_image_and_preserves_label(monkeypatch):
    image = png_bytes()
    monkeypatch.setenv("BO3_HAIRCLIP_API_URL", "https://example.test")
    def post(url, *, files, data, timeout):
        assert url == "https://example.test/hair-color"
        assert files["image"][1] == image
        assert data == {"color": "blond"}
        assert timeout == 180.0
        return httpx.Response(200, json={"success": True, "image_base64": base64.b64encode(image).decode()}, request=httpx.Request("POST", url))
    monkeypatch.setattr(client.httpx, "post", post)
    result = client.generate_hair_color_preview(image, "honey blonde")
    assert result["success"] and result["name"] == "honey blonde"


def test_client_invalid_or_unavailable(monkeypatch):
    monkeypatch.setenv("BO3_HAIRCLIP_API_URL", "https://example.test")
    def fail(*args, **kwargs):
        raise httpx.ConnectTimeout("unavailable")
    monkeypatch.setattr(client.httpx, "post", fail)
    assert client.generate_hair_color_preview(png_bytes(), "blonde")["success"] is False
    monkeypatch.setattr(client.httpx, "post", lambda *args, **kwargs: httpx.Response(200, json={"success": True, "image_base64": "not-base64"}, request=httpx.Request("POST", "https://example.test")))
    assert client.generate_hair_color_preview(png_bytes(), "blonde")["success"] is False


def test_node_limits_previews_and_survives_failures(monkeypatch):
    calls = []
    def generate(image, name):
        calls.append(name)
        return {"success": True, "image_base64": "data"}
    monkeypatch.setattr(client, "generate_hair_color_preview", generate)
    colors = [{"name": f"color {i}", "hex": "#123456"} for i in range(6)]
    state = {"image_bytes": b"image", "hair_recommendations": {"recommended_hair_colors": colors}}
    result = hair_tryon_node(state)
    assert len(result["hair_tryon"]) == len(calls) == 4
    assert result["hair_tryon"][0]["name"] == "color 0"
    monkeypatch.setattr(client, "generate_hair_color_preview", lambda *args: {"success": False, "error": "HairCLIP unavailable (ConnectTimeout)"})
    assert hair_tryon_node(state)["hair_tryon"] == []
