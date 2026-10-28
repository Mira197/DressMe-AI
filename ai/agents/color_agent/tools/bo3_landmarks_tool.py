"""MediaPipe landmarks LangChain tool for BO3."""

from langchain_core.tools import tool
from PIL import Image

from ai.agents.color_agent.face_landmarker import detect_landmarks


@tool
def detect_landmarks_tool(image_path: str) -> dict:
    """Detect facial landmarks using the existing BO3 MediaPipe module."""
    try:
        result = detect_landmarks(Image.open(image_path).convert("RGB"))
        return {
            "available": bool(result.get("available")),
            "landmarks_count": len(result.get("landmarks", [])),
            "left_eye": result.get("left_eye", []),
            "right_eye": result.get("right_eye", []),
            "forehead": result.get("forehead", []),
        }
    except (OSError, ValueError, TypeError, RuntimeError) as error:
        return {"available": False, "warning": f"MediaPipe landmarks unavailable: {error}"}
