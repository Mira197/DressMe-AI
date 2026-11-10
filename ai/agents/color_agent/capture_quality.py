"""Deterministic OpenCV quality checks for BO3 captures."""

from __future__ import annotations

import os
from typing import Any

import cv2
import numpy as np
from PIL import Image

from ai.agents.color_agent.face_detector import detect_face


def _float_env(name: str, default: float) -> float:
    try:
        return float(os.getenv(name, default))
    except (TypeError, ValueError):
        return default


MIN_BRIGHTNESS = _float_env("BO3_MIN_BRIGHTNESS", 0.20)
MAX_BRIGHTNESS = _float_env("BO3_MAX_BRIGHTNESS", 0.88)
MIN_BLUR_SCORE = _float_env("BO3_MIN_BLUR_SCORE", 0.12)
MIN_FACE_RATIO = _float_env("BO3_MIN_FACE_RATIO", 0.04)
MIN_QUALITY_SCORE = _float_env("BO3_MIN_QUALITY_SCORE", 0.45)
MAX_DARK_PIXEL_RATIO = _float_env("BO3_MAX_DARK_PIXEL_RATIO", 0.55)
MAX_BRIGHT_PIXEL_RATIO = _float_env("BO3_MAX_BRIGHT_PIXEL_RATIO", 0.55)
# A poor exposure with this proportion of bright pixels is treated as unusable.
CRITICAL_BRIGHT_PIXEL_RATIO = _float_env(
    "BO3_CRITICAL_BRIGHT_PIXEL_RATIO",
    MAX_BRIGHT_PIXEL_RATIO * 0.5,
)
MAX_LIGHTING_DELTA = _float_env("BO3_MAX_LIGHTING_DELTA", 0.28)


def _as_bgr(image: Image.Image | np.ndarray) -> np.ndarray:
    if isinstance(image, Image.Image):
        return cv2.cvtColor(np.asarray(image.convert("RGB")), cv2.COLOR_RGB2BGR)
    if isinstance(image, np.ndarray):
        if image.ndim != 3 or image.shape[2] != 3 or image.size == 0:
            raise ValueError("image must be a non-empty color image")
        return image
    raise TypeError("image must be a PIL image or color numpy array")


def assess_capture_quality(image: Image.Image | np.ndarray) -> dict[str, Any]:
    """Return deterministic quality metrics and whether analysis should proceed."""
    bgr = _as_bgr(image)
    gray = cv2.cvtColor(bgr, cv2.COLOR_BGR2GRAY)
    brightness = float(gray.mean() / 255.0)
    brightness_status = (
        "too_dark" if brightness < MIN_BRIGHTNESS else
        "too_bright" if brightness > MAX_BRIGHTNESS else "good"
    )
    blur_variance = float(cv2.Laplacian(gray, cv2.CV_64F).var())
    blur_score = min(1.0, blur_variance / 500.0)
    blur_status = "blurry" if blur_score < MIN_BLUR_SCORE else "sharp"
    dark_ratio = float(np.mean(gray < 30))
    bright_ratio = float(np.mean(gray > 245))

    warnings: list[str] = []
    try:
        detection = detect_face(image)
        x, y, width, height = detection["bbox"]
        face_ratio = float((width * height) / (bgr.shape[0] * bgr.shape[1]))
        face_visibility = (
            "poor" if face_ratio < MIN_FACE_RATIO else
            "good" if face_ratio >= MIN_FACE_RATIO * 2 else "acceptable"
        )
        face_detected = True
    except (OSError, ValueError, TypeError, cv2.error):
        detection = None
        face_ratio = 0.0
        face_visibility = "poor"
        face_detected = False

    lighting_score = 0.0
    if detection is not None:
        x, y, width, height = detection["bbox"]
        crop = gray[y : y + height, x : x + width]
        midpoint = max(1, crop.shape[1] // 2)
        left_mean = float(crop[:, :midpoint].mean()) / 255.0
        right_mean = float(crop[:, midpoint:].mean()) / 255.0
        lighting_delta = abs(left_mean - right_mean)
        lighting_score = max(0.0, 1.0 - lighting_delta / MAX_LIGHTING_DELTA)
    else:
        lighting_delta = 1.0

    brightness_score = max(
        0.0,
        1.0 - abs(brightness - 0.55) / 0.55,
    )
    exposure_score = max(
        0.0,
        1.0
        - max(
            dark_ratio / max(MAX_DARK_PIXEL_RATIO, 0.01),
            bright_ratio / max(MAX_BRIGHT_PIXEL_RATIO, 0.01),
        ),
    )
    exposure_status = "good" if exposure_score >= 0.5 else "poor"
    critical_overexposure = (
        exposure_status == "poor"
        and bright_ratio >= CRITICAL_BRIGHT_PIXEL_RATIO
    )
    face_score = min(1.0, face_ratio / (MIN_FACE_RATIO * 2)) if face_detected else 0.0
    quality_score = round(
        0.25 * brightness_score
        + 0.25 * blur_score
        + 0.20 * exposure_score
        + 0.20 * face_score
        + 0.10 * lighting_score,
        2,
    )

    if brightness_status == "too_dark":
        warnings.append("Image is too dark")
    if brightness_status == "too_bright":
        warnings.append("Image is too bright")
    if critical_overexposure:
        warnings.append("Image is too overexposed")
    if blur_status == "blurry":
        warnings.append("Image is too blurry")
    if not face_detected:
        warnings.append("No face detected")
    elif face_visibility == "poor":
        warnings.append("Face is too small")
    if lighting_delta > MAX_LIGHTING_DELTA:
        warnings.append("Lighting is uneven")

    critical_failure = (
        not face_detected
        or face_visibility == "poor"
        or blur_status == "blurry"
        or brightness_status in {"too_dark", "too_bright"}
        or dark_ratio > MAX_DARK_PIXEL_RATIO
        or bright_ratio > MAX_BRIGHT_PIXEL_RATIO
        or critical_overexposure
    )
    return {
        "usable": not critical_failure and quality_score >= MIN_QUALITY_SCORE,
        "quality_score": quality_score,
        "brightness": {"score": round(brightness, 3), "status": brightness_status},
        "blur": {"score": round(blur_score, 3), "status": blur_status},
        "exposure": {
            "dark_pixel_ratio": round(dark_ratio, 3),
            "bright_pixel_ratio": round(bright_ratio, 3),
            "status": exposure_status,
        },
        "face": {
            "detected": face_detected,
            "visibility": face_visibility,
            "face_ratio": round(face_ratio, 3),
        },
        "lighting": {
            "score": round(lighting_score, 3),
            "status": "good" if lighting_delta <= MAX_LIGHTING_DELTA else "uneven",
        },
        "warnings": warnings,
    }
