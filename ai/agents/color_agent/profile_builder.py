"""Build the profile format consumed by the existing profile encoder."""

from typing import Any


def build_profile(
    skin_tone: str,
    undertone: str,
    hair_color: str,
    eye_color: str,
    contrast: str,
    skin_hex: str,
    hair_hex: str,
    eye_hex: str,
    style_preference: str | None = None,
) -> dict[str, Any]:
    return {
        "skin_tone": skin_tone,
        "undertone": undertone,
        "hair_color": hair_color,
        "eye_color": eye_color,
        "contrast": contrast,
        "skin_hex": skin_hex,
        "hair_hex": hair_hex,
        "eye_hex": eye_hex,
        "style_preference": style_preference or "general",
    }
