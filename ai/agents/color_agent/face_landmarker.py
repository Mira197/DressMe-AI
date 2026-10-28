"""Optional MediaPipe Face Mesh landmarks for BO3 region geometry."""

from pathlib import Path
from typing import Any
import logging

import cv2
import numpy as np
from PIL import Image

from ai.agents.color_agent.face_detector import detect_face

logger = logging.getLogger(__name__)
_mesh = None


def _get_mesh():
    global _mesh
    if _mesh is None:
        try:
            import mediapipe as mp
        except ImportError:
            return None
        if not hasattr(mp, "solutions"):
            logger.warning("MediaPipe Face Mesh API is unavailable; using fallback")
            return None
        _mesh = mp.solutions.face_mesh.FaceMesh(
            static_image_mode=True,
            max_num_faces=5,
            refine_landmarks=True,
            min_detection_confidence=0.5,
        )
    return _mesh


def detect_landmarks(image: Image.Image | np.ndarray) -> dict[str, Any]:
    """Return the largest face bbox and normalized Face Mesh landmark groups."""
    detection = detect_face(image)
    crop = detection["crop"]
    mesh = _get_mesh()
    if mesh is None:
        logger.warning("MediaPipe is unavailable; using geometric BO3 fallback")
        return {"face_bbox": detection["bbox"], "landmarks": [], "left_eye": [], "right_eye": [], "forehead": [], "face_contour": [], "available": False}

    rgb = cv2.cvtColor(crop, cv2.COLOR_BGR2RGB)
    result = mesh.process(rgb)
    if not result.multi_face_landmarks:
        raise ValueError("No MediaPipe face landmarks detected")
    landmarks = result.multi_face_landmarks[0].landmark
    groups = {
        "left_eye": [33, 133, 159, 145],
        "right_eye": [362, 263, 386, 374],
        "forehead": [10, 67, 103, 109, 151],
        "face_contour": [*range(0, 17), *range(17, 27), 33, 263, 10, 152],
    }
    return {
        "face_bbox": detection["bbox"],
        "landmarks": [(float(point.x), float(point.y)) for point in landmarks],
        **{name: [(float(landmarks[index].x), float(landmarks[index].y)) for index in indices] for name, indices in groups.items()},
        "available": True,
    }
