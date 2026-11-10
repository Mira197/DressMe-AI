"""Run the complete BO3 image analysis pipeline."""

import sys
from PIL import Image

from ai.agents.color_agent.agent import PersonalColorAnalysisAgent


if __name__ == "__main__":
    if len(sys.argv) != 2:
        raise SystemExit("Usage: python -m scripts.test_bo3_full_pipeline IMAGE.jpg")
    with Image.open(sys.argv[1]) as image:
        result = PersonalColorAnalysisAgent().analyze_image(image)
    print("\nProfil:")
    print(result["profile"])
    print("\nTop 5 Qdrant:")
    for profile in result["similar_profiles"]:
        print(profile)
    print("\nPalette finale:")
    print(result["palette"])
