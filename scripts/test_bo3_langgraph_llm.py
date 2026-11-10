"""Run the BO3 LangGraph workflow and print a compact diagnostic report."""

from __future__ import annotations

import os
import sys

from PIL import Image

from ai.agents.color_agent.agent import PersonalColorAnalysisAgent


def main() -> None:
    if len(sys.argv) != 2:
        raise SystemExit('Usage: python -m scripts.test_bo3_langgraph_llm "image.png"')

    result = PersonalColorAnalysisAgent().analyze_image(
        Image.open(sys.argv[1]).convert("RGB")
    )
    reasoning = result.get("reasoning") or {}
    warnings = result.get("warnings", [])
    print("=== BO3 LANGGRAPH + LLM ===")
    print("detect_face: OK")
    print("detect_landmarks:", "FALLBACK" if any("landmarks unavailable" in warning for warning in warnings) else "OK")
    print("segment_face:", "FALLBACK" if any("BiSeNet unavailable" in warning for warning in warnings) else "OK")
    print("extract_colors: OK")
    print("build_profile: OK")
    print("retrieve_qdrant:", "OK" if result.get("similar_profiles") else "FALLBACK")
    print("llm_reasoning:", "OK" if reasoning.get("source") == "qdrant+llm" else "FALLBACK")
    print("build_final_palette: OK")
    print("\nPROFILE:")
    for key in ("skin_tone", "undertone", "hair_color", "eye_color", "contrast"):
        print(f"{key}: {result['profile'].get(key)}")
    print("\nQDRANT TOP:")
    for profile in result.get("similar_profiles", []):
        print(f"score={profile['score']:.4f} dataset_id={profile['dataset_id']} colors={profile['recommended_colors']}")
    print("\nLLM:")
    print("model:", os.getenv("BO3_LLM_MODEL", "llama-3.1-8b-instant"))
    print("confidence:", reasoning.get("confidence", "fallback"))
    print("explanation:", reasoning.get("explanation", "Deterministic palette fallback."))
    print("\nFINAL COLORS:")
    for color in result["palette"].get("recommended_colors", []):
        if isinstance(color, dict):
            print(f"{color['name']:<16} {color['hex']}")
        else:
            print(color)
    if warnings:
        print("\nWARNINGS:")
        for warning in warnings:
            print("-", warning)


if __name__ == "__main__":
    main()
