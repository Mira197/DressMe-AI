"""Face detection LangChain tool for BO3."""

from langchain_core.tools import tool
from PIL import Image

from ai.agents.color_agent.face_detector import detect_face


@tool
def detect_face_tool(image_path: str) -> dict:
    """Detect the main face in an image and return its bounding box."""
    try:
        detection = detect_face(Image.open(image_path).convert("RGB"))
        return {"detected": True, "bbox": list(detection["bbox"])}
    except (OSError, ValueError, TypeError) as error:
        return {"detected": False, "warning": str(error)}
