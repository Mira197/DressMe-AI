"""Palette construction LangChain tool for BO3."""

import re

from langchain_core.tools import tool

from backend.app.services.color_resolver import resolve_color_sync

_HEX_PATTERN = re.compile(r"^#[0-9A-Fa-f]{6}$")


@tool
def build_palette_tool(profile: dict, candidate_colors: list[str]) -> dict:
    """Build a validated palette from Qdrant candidate colors."""
    colors = [resolve_color_sync(color) for color in candidate_colors]
    valid = [color for color in colors if _HEX_PATTERN.fullmatch(color["hex"])]
    return {"recommended_colors": valid, "profile": profile}
