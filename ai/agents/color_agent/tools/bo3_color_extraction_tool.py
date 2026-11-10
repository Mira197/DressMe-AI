"""Color extraction LangChain tool for BO3."""

from langchain_core.tools import tool
from PIL import Image

from ai.agents.color_agent.bo3_nodes import _extract_profile_from_image


@tool
def extract_personal_colors_tool(image_path: str) -> dict:
    """Extract the structured personal color profile from an image."""
    return _extract_profile_from_image(Image.open(image_path).convert("RGB"))["profile"]
