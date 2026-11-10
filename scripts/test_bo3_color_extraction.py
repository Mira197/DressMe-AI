"""Run BO3 color extraction and classification on a local image."""

import sys
import logging
from PIL import Image

from ai.agents.color_agent.color_classifier import (
    classify_contrast, classify_eye_color, classify_hair_color, classify_skin_tone,
)
from ai.agents.color_agent.color_extractor import describe_regions
from ai.agents.color_agent.face_detector import detect_face
from ai.agents.color_agent.face_landmarker import detect_landmarks
from ai.agents.color_agent.facial_regions import extract_facial_regions
from ai.agents.color_agent.undertone_analyzer import analyze_undertone


if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO)
    logging.getLogger("ai.agents.color_agent.color_classifier").setLevel(logging.DEBUG)
    if len(sys.argv) != 2:
        raise SystemExit("Usage: python -m scripts.test_bo3_color_extraction IMAGE.jpg")
    with Image.open(sys.argv[1]) as image:
        detection = detect_face(image)
        colors = describe_regions(extract_facial_regions(detection["crop"], detect_landmarks(image)))
    print("Face detected: yes")
    skin, hair, eyes = colors["skin_average"], colors["hair"], colors["eyes_average"]
    print("Skin RGB:", skin["rgb"])
    print("Skin HEX:", skin["hex"])
    print("Skin LAB:", skin["lab"])
    print("Hair RGB:", hair["rgb"])
    print("Hair HEX:", hair["hex"])
    print("Hair LAB:", hair["lab"])
    print("Hair L*:", hair["lab"][0] * 100 / 255)
    print("Eyes RGB:", eyes["rgb"])
    print("Eyes HEX:", eyes["hex"])
    print("Eyes LAB:", eyes["lab"])
    print("Skin tone:", classify_skin_tone(skin["lab"]))
    print("Undertone:", analyze_undertone(skin["rgb"], skin["lab"]))
    print("Hair color:", classify_hair_color(hair["rgb"], hair["lab"]))
    print("Eye color:", classify_eye_color(eyes["rgb"]))
    print("Contrast:", classify_contrast(skin["lab"], hair["lab"], eyes["lab"]))
