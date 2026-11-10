"""Capture quality LangChain tool for BO3."""

from langchain_core.tools import tool
from PIL import Image

from ai.agents.color_agent.capture_quality import assess_capture_quality


@tool
def assess_capture_quality_tool(image_path: str) -> dict:
    """Evaluate whether an image is reliable for personal color analysis."""
    try:
        return assess_capture_quality(Image.open(image_path).convert("RGB"))
    except (OSError, ValueError, TypeError) as error:
        return {
            "usable": False,
            "quality_score": 0.0,
            "warnings": [f"Unable to assess image quality: {error}"],
        }
