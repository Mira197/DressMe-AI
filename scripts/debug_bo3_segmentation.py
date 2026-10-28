"""Save BO3 landmark and segmentation debug artifacts for one image."""

import sys
from pathlib import Path

import cv2
import numpy as np
from PIL import Image

from ai.agents.color_agent.face_landmarker import detect_landmarks
from ai.agents.color_agent.face_detector import detect_face
from ai.agents.color_agent.facial_regions import extract_facial_regions
from ai.agents.color_agent.face_parser import get_debug_info, validate_mask


def _save_mask(path: Path, mask: np.ndarray) -> None:
    cv2.imwrite(str(path), np.where(mask, 255, 0).astype(np.uint8))


if __name__ == "__main__":
    if len(sys.argv) != 2:
        raise SystemExit("Usage: python -m scripts.debug_bo3_segmentation IMAGE")
    output_dir = Path("debug") / "bo3_segmentation"
    output_dir.mkdir(parents=True, exist_ok=True)
    with Image.open(sys.argv[1]) as image:
        original = cv2.cvtColor(np.asarray(image.convert("RGB")), cv2.COLOR_RGB2BGR)
        detection = detect_face(image)
        landmarks = detect_landmarks(image)
        crop = detection["crop"]
        regions = extract_facial_regions(crop, landmarks)

    cv2.imwrite(str(output_dir / "original.png"), original)
    masks = regions.get("masks", {})
    for name, mask in masks.items():
        if name == "parsing_map":
            cv2.imwrite(str(output_dir / f"{name}.png"), mask)
        elif name in {"skin_mask", "hair_mask", "left_eye_mask", "right_eye_mask"}:
            _save_mask(output_dir / f"{name}.png", mask)

    def save_overlay(name: str, mask: np.ndarray, color: tuple[int, int, int]) -> None:
        overlay = crop.copy()
        overlay[mask] = color
        cv2.addWeighted(crop, 0.55, overlay, 0.45, 0, overlay)
        cv2.imwrite(str(output_dir / name), overlay)

    if masks:
        save_overlay("skin_overlay.png", masks["skin_mask"], (0, 180, 255))
        save_overlay("hair_overlay.png", masks["hair_mask"], (255, 80, 0))
        hair = np.zeros_like(crop)
        skin = np.zeros_like(crop)
        hair[masks["hair_mask"]] = crop[masks["hair_mask"]]
        skin[masks["skin_mask"]] = crop[masks["skin_mask"]]
        cv2.imwrite(str(output_dir / "hair_extracted.png"), hair)
        cv2.imwrite(str(output_dir / "skin_extracted.png"), skin)

    overlay = crop.copy()
    height, width = crop.shape[:2]
    for x, y in landmarks.get("landmarks", []):
        cv2.circle(overlay, (int(x * width), int(y * height)), 1, (0, 255, 0), -1)
    cv2.imwrite(str(output_dir / "face_landmarks.png"), overlay)
    debug = get_debug_info()
    print("=== BISENET DEBUG ===")
    print("Model loaded:", "YES" if debug.get("model_loaded") else "NO")
    print("Checkpoint:", debug.get("checkpoint", "none"))
    print("Device:", debug.get("device", "unknown"))
    print("Input shape:", debug.get("input_shape", "unknown"))
    print("Input dtype:", debug.get("input_dtype", "unknown"))
    print("Logits shape:", debug.get("logits_shape", "unknown"))
    print("Logits dtype:", debug.get("logits_dtype", "unknown"))
    print("Unique classes:", debug.get("classes", "unknown"))
    for key in ("skin_mask", "hair_mask", "left_eye_mask", "right_eye_mask"):
        if key in masks:
            print(f"{key.replace('_mask', '').title()} pixels:", validate_mask(masks[key], key))
    print(f"Debug artifacts saved to: {output_dir}")
    print("BiSeNet masks:", "yes" if masks else "fallback")
