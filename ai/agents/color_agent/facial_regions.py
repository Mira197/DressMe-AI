"""Approximate facial regions derived from a detected face crop."""

from typing import Any

import numpy as np
import logging

from ai.agents.color_agent.face_parser import parse_face

logger = logging.getLogger(__name__)


def _region(crop: np.ndarray, x1: float, y1: float, x2: float, y2: float) -> np.ndarray:
    height, width = crop.shape[:2]
    left = max(0, min(width - 1, int(width * x1)))
    top = max(0, min(height - 1, int(height * y1)))
    right = max(left + 1, min(width, int(width * x2)))
    bottom = max(top + 1, min(height, int(height * y2)))
    return crop[top:bottom, left:right]


def extract_facial_regions(
    face_crop: np.ndarray,
    landmarks: dict[str, Any] | None = None,
    parsed: dict[str, np.ndarray] | None = None,
) -> dict[str, Any]:
    """Return mask-derived regions when BiSeNet is available, otherwise geometry fallback."""
    if not isinstance(face_crop, np.ndarray) or face_crop.ndim != 3:
        raise ValueError("face_crop must be a color numpy array")

    parsed = parsed if parsed is not None else parse_face(face_crop)
    if parsed is not None and np.count_nonzero(parsed["hair_mask"]) > 20:
        hair_mask = parsed["hair_mask"] & ~parsed["background_mask"]
        skin_mask = parsed["skin_mask"] & ~parsed["background_mask"]
        eye_mask = parsed["left_eye_mask"] | parsed["right_eye_mask"]
        return {
            "skin": [skin_mask],
            "hair": [hair_mask],
            "eyes": [eye_mask],
            "masks": parsed,
            "face_crop": face_crop,
            "segmented": True,
        }
    logger.warning("BiSeNet masks unavailable or empty; using geometric region fallback")
    return {
        "skin": [
            _region(face_crop, 0.16, 0.48, 0.38, 0.72),
            _region(face_crop, 0.62, 0.48, 0.84, 0.72),
            _region(face_crop, 0.38, 0.26, 0.62, 0.40),
        ],
        "hair": [
            _region(face_crop, 0.08, 0.04, 0.30, 0.46),
            _region(face_crop, 0.70, 0.04, 0.92, 0.46),
            _region(face_crop, 0.20, 0.02, 0.80, 0.18),
            _region(face_crop, 0.04, 0.25, 0.20, 0.72),
            _region(face_crop, 0.80, 0.25, 0.96, 0.72),
        ],
        "eyes": [
            _region(face_crop, 0.20, 0.36, 0.42, 0.49),
            _region(face_crop, 0.58, 0.36, 0.80, 0.49),
        ],
        "masks": {},
        "face_crop": face_crop,
        "segmented": False,
    }
