"""Optional remote HairCLIP preview client; no local image processing."""
import base64
import binascii
import logging
import os
import re
from typing import Any

import httpx

logger = logging.getLogger("uvicorn.error")


def hairclip_model_color(name: str) -> str | None:
    """Map recommendation labels to supported HairCLIP base colors."""
    words = set(re.findall(r"[a-z]+", name.lower()))
    if words & {"gray", "grey", "silver"}:
        return "gray"
    if words & {"black", "ebony"}:
        return "black"
    if words & {"red", "auburn", "copper", "burgundy"}:
        return "red"
    if words & {"brown", "brunette", "chestnut", "caramel"}:
        return "brown"
    if words & {"blonde", "blond"}:
        return "blond"
    return None


def generate_hair_color_preview(image_bytes: bytes, color_name: str) -> dict[str, Any]:
    result = {"success": False, "name": color_name, "image_base64": None, "provider": "HairCLIP"}
    url = os.getenv("BO3_HAIRCLIP_API_URL", "").strip().rstrip("/")
    model_color = hairclip_model_color(color_name)
    logger.info("[BO3][HairCLIP] requested color: %s; mapped color: %s", color_name, model_color)
    if not url:
        return {**result, "error": "HairCLIP service is not configured"}
    if not image_bytes or not model_color:
        return {**result, "error": "Image or supported hair color unavailable"}
    try:
        image_type = "image/png" if image_bytes.startswith(b"\x89PNG\r\n\x1a\n") else "image/jpeg" if image_bytes.startswith(b"\xff\xd8\xff") else "application/octet-stream"
        filename = "portrait.png" if image_type == "image/png" else "portrait.jpg" if image_type == "image/jpeg" else "portrait"
        response = httpx.post(
            f"{url}/hair-color", files={"image": (filename, image_bytes, image_type)},
            data={"color": model_color}, timeout=180.0,
        )
        logger.info("[BO3][HairCLIP] HTTP status: %s", response.status_code)
        response.raise_for_status()
        payload = response.json()
        if isinstance(payload, dict):
            logger.info("[BO3][HairCLIP] success: %s; base64 received: %s", payload.get("success") is True, bool(payload.get("image_base64")))
            logger.info("[BO3][HairCLIP] response requested color: %s; model color: %s", str(payload.get("requested_color", ""))[:80], str(payload.get("model_color", ""))[:80])
        if not isinstance(payload, dict) or payload.get("success") is not True:
            raise ValueError("HairCLIP did not return a successful preview")
        encoded = payload.get("image_base64")
        if not isinstance(encoded, str) or not encoded:
            raise ValueError("HairCLIP returned no image")
        decoded = base64.b64decode(encoded, validate=True)
        if not decoded.startswith(b"\x89PNG\r\n\x1a\n"):
            raise ValueError("HairCLIP did not return a PNG image")
        return {**result, "success": True, "image_base64": encoded, "http_status": response.status_code}
    except (httpx.HTTPError, ValueError, TypeError, binascii.Error) as error:
        logger.warning("[BO3][HairCLIP] request or response failed: %s", type(error).__name__)
        return {**result, "error": f"HairCLIP unavailable ({type(error).__name__})"}
    except Exception as error:
        logger.warning("[BO3][HairCLIP] unexpected failure: %s", type(error).__name__)
        return {**result, "error": f"HairCLIP unavailable ({type(error).__name__})"}
