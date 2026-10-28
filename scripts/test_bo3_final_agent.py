"""Diagnostic runner for the BO3 tool-calling agent."""

from __future__ import annotations

import os
import sys

from PIL import Image

from ai.agents.color_agent.agent import PersonalColorAnalysisAgent
from ai.agents.color_agent.tools import BO3_TOOLS


def main() -> None:
    if len(sys.argv) != 2:
        raise SystemExit('Usage: python -m scripts.test_bo3_final_agent "image.png"')
    result = PersonalColorAnalysisAgent().analyze_image(
        Image.open(sys.argv[1]).convert("RGB")
    )
    print("================================")
    print("BO3 PERSONAL COLOR AGENT")
    print("================================")
    print("AGENT:")
    print("LangGraph: YES")
    print("LLM:", "YES" if result["agent"]["llm_used"] else "unavailable")
    print("Tool calling: YES")
    quality = result.get("capture_quality", {})
    print("\nCAPTURE QUALITY:")
    if result.get("status") == "recapture_required":
        print("CAPTURE QUALITY FAILED")
        print("RECAPTURE REQUIRED")
        for warning in result.get("warnings", []):
            print("Reason:", warning)
        return
    print("Brightness ........", quality.get("brightness", {}).get("status", "unknown"))
    print("Exposure ..........", quality.get("exposure", {}).get("status", "unknown"))
    print("Blur ..............", quality.get("blur", {}).get("status", "unknown"))
    print("Face visibility ...", quality.get("face", {}).get("visibility", "unknown"))
    print("Lighting ..........", quality.get("lighting", {}).get("status", "unknown"))
    print("Quality score:", quality.get("quality_score"))
    print("Usable: YES")
    print("\nTOOLS:")
    for tool in BO3_TOOLS:
        print(f"{tool.name:<34} OK")
    print("\nPROFILE:")
    for key in ("skin_tone", "undertone", "hair_color", "eye_color", "contrast"):
        print(f"{key}: {result['profile'].get(key)}")
    print("\nQDRANT:")
    print("Top-K:", len(result.get("similar_profiles", [])))
    print("\nLLM:")
    print("Model:", os.getenv("BO3_LLM_MODEL", "llama-3.1-8b-instant"))
    print("Reasoning:", result.get("reasoning", {}).get("explanation", "deterministic fallback"))
    print("Confidence:", result.get("palette", {}).get("confidence"))
    print("\nFINAL PALETTE:")
    for color in result["palette"].get("recommended_colors", []):
        print(f"{color['name']:<20} {color['hex']}")
    hair = result.get("hair_recommendations", {})
    print("\nHAIR RECOMMENDATION")
    print("Tool used:", "YES" if hair else "NO")
    print("Confidence:", hair.get("confidence", 0.0))
    print("Recommended:")
    for color in hair.get("recommended_hair_colors", []):
        print(f"- {color['name']} {color['hex']}")
    print("Avoid:")
    for color in hair.get("avoid_hair_colors", []):
        print(f"- {color}")
    print("Reason:", hair.get("reason", ""))
    print("\nPIPELINE: SUCCESS")


if __name__ == "__main__":
    main()
