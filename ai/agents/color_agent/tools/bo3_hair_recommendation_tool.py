"""Deterministic BO3 hair-color recommendations backed by local JSON."""

from __future__ import annotations

import json
import re
from pathlib import Path
from typing import Any

from langchain_core.tools import tool

_HEX_PATTERN = re.compile(r"^#[0-9A-Fa-f]{6}$")
_KNOWLEDGE_PATH = Path(__file__).resolve().parents[1] / "data" / "bo3_hair_color_knowledge.json"
_HAIR_KNOWLEDGE: list[dict[str, Any]] | None = None
_WEIGHTS = {
    "undertone": 4,
    "skin_tone": 3,
    "eye_color": 2,
    "contrast": 2,
    "current_hair_color": 1,
}
_MATCH_FIELDS = (
    ("undertone", "undertone"),
    ("skin_tone", "skin_tone"),
    ("eye_color", "eye_color"),
    ("contrast", "contrast"),
    ("current_hair_color", "hair_color"),
)


def _normalize(value: Any) -> str:
    return str(value).strip().lower()


def _load_hair_knowledge() -> list[dict[str, Any]]:
    global _HAIR_KNOWLEDGE
    if _HAIR_KNOWLEDGE is None:
        with _KNOWLEDGE_PATH.open("r", encoding="utf-8") as file:
            loaded = json.load(file)
        if not isinstance(loaded, list):
            raise ValueError("Hair-color knowledge base must contain a list of rules.")
        _HAIR_KNOWLEDGE = [rule for rule in loaded if isinstance(rule, dict)]
    return _HAIR_KNOWLEDGE


def _rule_score(rule: dict[str, Any], profile: dict[str, str]) -> tuple[int, tuple[int, ...]]:
    matches = tuple(
        int(_normalize(rule.get(field)) == profile[profile_field])
        for field, profile_field in _MATCH_FIELDS
    )
    score = sum(matches[index] * _WEIGHTS[field] for index, field in enumerate(_WEIGHTS))
    return score, matches


@tool
def recommend_hair_colors_tool(profile: dict) -> dict:
    """
    Recommend suitable hair colors from the BO3 hair-color
    knowledge base using the user's personal color profile.
    """
    knowledge = _load_hair_knowledge()
    normalized_profile = {
        "skin_tone": _normalize(profile.get("skin_tone", "")),
        "undertone": _normalize(profile.get("undertone", "")),
        "hair_color": _normalize(profile.get("hair_color", "")),
        "eye_color": _normalize(profile.get("eye_color", "")),
        "contrast": _normalize(profile.get("contrast", "")),
    }
    ranked = sorted(
        ((_rule_score(rule, normalized_profile), index, rule) for index, rule in enumerate(knowledge)),
        key=lambda item: (item[0][0], item[0][1], -item[1]),
        reverse=True,
    )
    if not ranked:
        return {
            "recommended_hair_colors": [],
            "avoid_hair_colors": [],
            "reason": "No reliable hair-color recommendation found.",
            "confidence": 0.0,
            "best_score": 0,
            "score_breakdown": {field: 0 for field, _ in _MATCH_FIELDS},
            "matched_rule": {},
            "warnings": ["No sufficiently similar rule found in the hair-color knowledge base."],
        }

    (best_score, best_matches), _, best_rule = ranked[0]
    if not (best_matches[0] and best_matches[1]):
        fallback = [item for item in ranked if item[0][1][0] and item[0][1][1]]
        if not fallback:
            return {
                "recommended_hair_colors": [],
                "avoid_hair_colors": [],
                "reason": "No reliable hair-color recommendation found.",
                "confidence": 0.0,
                "best_score": 0,
                "score_breakdown": {field: 0 for field, _ in _MATCH_FIELDS},
                "matched_rule": {},
                "warnings": ["No sufficiently similar rule found in the hair-color knowledge base."],
            }
        (best_score, best_matches), _, best_rule = fallback[0]

    warnings: list[str] = []
    score_breakdown = {
        field: match * _WEIGHTS[field]
        for (field, _), match in zip(_MATCH_FIELDS, best_matches)
    }
    recommended: list[dict[str, str]] = []
    for color in best_rule.get("recommended_hair_colors", []):
        if not isinstance(color, dict):
            continue
        name = str(color.get("name", "")).strip()
        hex_value = str(color.get("hex", "")).strip()
        if not _HEX_PATTERN.fullmatch(hex_value):
            warnings.append(f"Invalid HEX ignored for hair color: {name or hex_value}")
            continue
        recommended.append({"name": name, "hex": hex_value})

    return {
        "recommended_hair_colors": recommended,
        "avoid_hair_colors": [
            str(color).strip()
            for color in best_rule.get("avoid_hair_colors", [])
            if str(color).strip()
        ],
        "reason": str(best_rule.get("reason", "")),
        "confidence": max(0.0, min(1.0, best_score / 12)),
        "best_score": best_score,
        "score_breakdown": score_breakdown,
        "matched_rule": {
            field: best_rule.get(field, "")
            for field in ("skin_tone", "undertone", "eye_color", "contrast", "current_hair_color")
        },
        "score": best_score,
        "warnings": warnings,
    }
