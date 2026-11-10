"""BiSeNet face parsing LangChain tool for BO3."""

from langchain_core.tools import tool
from PIL import Image

from ai.agents.color_agent.face_parser import parse_face


@tool
def segment_face_tool(image_path: str) -> dict:
    """Segment skin, hair, and eye regions using the existing BO3 parser."""
    try:
        masks = parse_face(Image.open(image_path).convert("RGB"))
        if masks is None:
            return {"skin_available": False, "hair_available": False, "eyes_available": False, "method": "fallback"}
        return {
            "skin_available": bool(masks["skin_mask"].any()),
            "hair_available": bool(masks["hair_mask"].any()),
            "eyes_available": bool((masks["left_eye_mask"] | masks["right_eye_mask"]).any()),
            "method": "bisenet",
        }
    except (OSError, ValueError, TypeError, RuntimeError) as error:
        return {"skin_available": False, "hair_available": False, "eyes_available": False, "method": "fallback", "warning": str(error)}
