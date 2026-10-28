"""Data cleaning helpers for the BO3 dataset pipeline."""

from __future__ import annotations

from collections.abc import Iterable
from typing import Any


def normalize_text(value: Any) -> str:
    """Normalize a categorical BO3 value for indexing."""
    return str(value).strip().lower()


def normalize_recommended_colors(value: Any) -> list[str]:
    """Convert CSV or iterable color values into normalized color names."""
    if isinstance(value, str):
        values: Iterable[Any] = value.split(",")
    elif isinstance(value, (list, tuple, set)):
        values = value
    else:
        values = []

    return [normalize_text(color) for color in values if normalize_text(color)]


def clean_bo3_row(row: dict[str, Any]) -> dict[str, Any]:
    """Return the dataset row in the canonical BO3 indexing format."""
    return {
        "id": row["id"],
        "gender": normalize_text(row["gender"]),
        "age_group": normalize_text(row["age_group"]),
        "skin_tone": normalize_text(row["skin_tone"]),
        "undertone": normalize_text(row["undertone"]),
        "hair_color": normalize_text(row["hair_color"]),
        "eye_color": normalize_text(row["eye_color"]),
        "style_preference": normalize_text(row["style_preference"]),
        "recommended_colors": normalize_recommended_colors(
            row["recommended_colors"]
        ),
        "skin_tone_description": str(row["skin_tone_description"]).strip(),
        "image_original": row["image_original"],
    }
