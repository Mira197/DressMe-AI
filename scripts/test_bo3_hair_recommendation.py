"""Focused checks for the deterministic BO3 hair recommendation tool."""

from __future__ import annotations

import importlib.util
import re
from pathlib import Path

_TOOL_PATH = (
    Path(__file__).resolve().parents[1]
    / "ai"
    / "agents"
    / "color_agent"
    / "tools"
    / "bo3_hair_recommendation_tool.py"
)
_SPEC = importlib.util.spec_from_file_location("bo3_hair_recommendation_tool", _TOOL_PATH)
if _SPEC is None or _SPEC.loader is None:
    raise ImportError(f"Unable to load {_TOOL_PATH}")
_MODULE = importlib.util.module_from_spec(_SPEC)
_SPEC.loader.exec_module(_MODULE)
recommend_hair_colors_tool = _MODULE.recommend_hair_colors_tool

CASES = [
    (
        "exact",
        {
            "skin_tone": "fair",
            "undertone": "cool",
            "hair_color": "LIGHT BROWN",
            "eye_color": " gray ",
            "contrast": "Medium",
        },
    ),
    (
        "warm",
        {
            "skin_tone": "light",
            "undertone": "warm",
            "hair_color": "medium brown",
            "eye_color": "hazel",
            "contrast": "medium",
        },
    ),
    (
        "neutral",
        {
            "skin_tone": "fair",
            "undertone": "neutral",
            "hair_color": "light brown",
            "eye_color": "hazel",
            "contrast": "low",
        },
    ),
    (
        "fallback",
        {
            "skin_tone": "unknown",
            "undertone": "unknown",
            "hair_color": "unknown",
            "eye_color": "unknown",
            "contrast": "unknown",
        },
    ),
]


def main() -> None:
    print("=== BO3 HAIR COLOR RECOMMENDATION ===")
    for profile_type, profile in CASES:
        result = recommend_hair_colors_tool.invoke({"profile": profile})
        print("\n----------------------------------------")
        print(f"PROFILE TYPE: {profile_type}")
        print("INPUT PROFILE:")
        for field in ("skin_tone", "undertone", "hair_color", "eye_color", "contrast"):
            print(f"{field}: {profile[field]}")
        print("MATCHED RULE:", result.get("matched_rule", {}))
        print("MATCH SCORE:", result.get("best_score", 0))
        print("MAX SCORE: 12")
        print("SCORE BREAKDOWN:", result.get("score_breakdown", {}))
        print("Confidence:", result["confidence"])
        print("RECOMMENDED:")
        for position, color in enumerate(result["recommended_hair_colors"], start=1):
            assert re.fullmatch(r"#[0-9A-Fa-f]{6}", color["hex"])
            print(f"- {color['name']} {color['hex']}")
        print("AVOID:")
        for color in result["avoid_hair_colors"]:
            print("-", color)
        print("REASON:", result["reason"])
        print("WARNINGS:", result.get("warnings", []))

        if profile_type == "exact":
            expected_names = {"ash blonde", "mushroom brown", "light ash brown", "beige blonde"}
            assert result["best_score"] == 12
            assert result["score_breakdown"] == {
                "undertone": 4,
                "skin_tone": 3,
                "eye_color": 2,
                "contrast": 2,
                "current_hair_color": 1,
            }
            assert result["confidence"] == 1.0
            assert expected_names.issubset(
                {color["name"] for color in result["recommended_hair_colors"]}
            )
            assert result["reason"] != "No reliable hair-color recommendation found."
        elif profile_type in {"warm", "neutral"}:
            assert result["recommended_hair_colors"]
            assert result["confidence"] > 0
            assert result["reason"]
            assert result["reason"] != "No reliable hair-color recommendation found."
        else:
            assert result["recommended_hair_colors"] == []
            assert result["best_score"] == 0
            assert result["confidence"] == 0.0
            assert result["reason"] == "No reliable hair-color recommendation found."
            assert result["warnings"]

        print("PASS")

    print("\nFINAL:")
    print("PASS: exact, warm, neutral, and fallback profiles validated.")


if __name__ == "__main__":
    main()
