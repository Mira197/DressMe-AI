"""Weighted palette aggregation from similar Qdrant profiles."""

from collections import defaultdict
from typing import Any


def recommend_palette(results: list[Any]) -> dict[str, Any]:
    """Rank colors by weighted frequency, using Qdrant similarity scores."""
    weights: dict[str, float] = defaultdict(float)
    for result in results:
        payload = result.payload or {}
        weight = max(0.0, float(result.score))
        for color in payload.get("recommended_colors", []):
            normalized = str(color).strip()
            if normalized:
                weights[normalized] += weight

    ordered = [
        color for color, _ in sorted(weights.items(), key=lambda item: (-item[1], item[0]))
    ]
    return {
        "recommended_colors": ordered,
        "confidence": round(min(1.0, len(results) / 5), 2),
        "explanation": (
            "Palette fusionnee a partir des couleurs recommandees des profils "
            "les plus similaires dans Qdrant."
        ),
    }