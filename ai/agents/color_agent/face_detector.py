"""Local face detection for BO3 using OpenCV Haar cascades."""

from pathlib import Path
from typing import Any

import cv2
import numpy as np
from PIL import Image

from ai.agents.color_agent.schemas import FaceDetection


_CASCADE = cv2.CascadeClassifier(
    str(Path(cv2.data.haarcascades) / "haarcascade_frontalface_default.xml")
)


def _as_bgr_array(image: Image.Image | np.ndarray) -> np.ndarray:
    if isinstance(image, Image.Image):
        if image.width == 0 or image.height == 0:
            raise ValueError("Image is empty")
        return cv2.cvtColor(np.asarray(image.convert("RGB")), cv2.COLOR_RGB2BGR)
    if isinstance(image, np.ndarray):
        if image.size == 0 or image.ndim not in (2, 3):
            raise ValueError("Image array is empty or has an invalid shape")
        if image.ndim == 2:
            return cv2.cvtColor(image, cv2.COLOR_GRAY2BGR)
        if image.shape[2] == 3:
            return image.copy()
        if image.shape[2] == 4:
            return cv2.cvtColor(image, cv2.COLOR_BGRA2BGR)
    raise TypeError("image must be a PIL image or numpy array")


def detect_face(image: Image.Image | np.ndarray) -> FaceDetection:
    """Detect faces and return the largest face and its crop."""
    bgr = _as_bgr_array(image)
    gray = cv2.cvtColor(bgr, cv2.COLOR_BGR2GRAY)
    faces = _CASCADE.detectMultiScale(
        gray, scaleFactor=1.1, minNeighbors=5, minSize=(40, 40)
    )
    if len(faces) == 0:
        raise ValueError("No face detected in image")

    x, y, width, height = max(faces, key=lambda box: int(box[2]) * int(box[3]))
    bbox = (int(x), int(y), int(width), int(height))
    crop = bgr[y : y + height, x : x + width].copy()
    return {"bbox": bbox, "crop": crop}
