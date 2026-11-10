"""Embedding LangChain tools for BO3."""

from langchain_core.tools import tool
from PIL import Image

from ai.agents.color_agent.image_profile_encoder import encode_image_profile
from ai.agents.color_agent.profile_encoder import encode_profile


@tool
def encode_color_profile_tool(profile: dict) -> dict:
    """Encode a structured personal color profile with MiniLM."""
    vector = encode_profile({**profile, "style_preference": profile.get("style_preference", "general")})
    return {"embedding_created": True, "dimension": len(vector)}


@tool
def encode_image_tool(image_path: str) -> dict:
    """Encode an image with the shared CLIP model."""
    vector = encode_image_profile(Image.open(image_path).convert("RGB"))
    return {"embedding_created": True, "dimension": len(vector)}
