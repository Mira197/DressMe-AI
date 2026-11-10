"""Run deterministic capture-quality checks on one or more images."""

from __future__ import annotations

import sys

import cv2
import numpy as np
from PIL import Image

from ai.agents.color_agent.capture_quality import assess_capture_quality


def main() -> None:
    if len(sys.argv) < 2:
        raise SystemExit('Usage: python -m scripts.test_bo3_capture_quality "image.png" [...]')
    for path in sys.argv[1:]:
        source = Image.open(path).convert("RGB")
        variants = {
            "normal": source,
            "dark": Image.fromarray(np.clip(np.asarray(source) * 0.25, 0, 255).astype(np.uint8)),
            "overexposed": Image.fromarray(
                np.clip(np.asarray(source) * 1.8, 0, 255).astype(np.uint8)
            ),
            "blurry": Image.fromarray(cv2.GaussianBlur(np.asarray(source), (31, 31), 0)),
        }
        for name, image in variants.items():
            quality = assess_capture_quality(image)
            print(f"IMAGE: {path} ({name})")
            print("usable:", "YES" if quality["usable"] else "NO")
            print("quality_score:", quality["quality_score"])
            print("brightness:", quality["brightness"])
            print("blur:", quality["blur"])
            print("exposure:", quality["exposure"])
            print("face:", quality["face"])
            print("lighting:", quality["lighting"])
            if quality["warnings"]:
                print("reason:", "; ".join(quality["warnings"]))


if __name__ == "__main__":
    main()
