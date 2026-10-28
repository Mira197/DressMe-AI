"""Run BO3 face detection on a local image."""

import sys
from pathlib import Path

from PIL import Image

from ai.agents.color_agent.face_detector import detect_face


if __name__ == "__main__":
    if len(sys.argv) != 2:
        raise SystemExit("Usage: python -m scripts.test_bo3_face_detection IMAGE.jpg")
    path = Path(sys.argv[1])
    with Image.open(path) as image:
        result = detect_face(image)
    print("Face detectee: oui")
    print("Bounding box:", result["bbox"])
    print("Dimensions crop:", result["crop"].shape[1], "x", result["crop"].shape[0])
