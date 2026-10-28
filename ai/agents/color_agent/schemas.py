"""Typed structures used by the BO3 image analysis pipeline."""

from typing import Any, TypedDict


class ColorSample(TypedDict):
    rgb: list[int]
    hex: str
    lab: list[float]


class FaceDetection(TypedDict):
    bbox: tuple[int, int, int, int]
    crop: Any


class ColorProfile(TypedDict, total=False):
    skin_tone: str
    undertone: str
    hair_color: str
    eye_color: str
    contrast: str
    skin_hex: str
    hair_hex: str
    eye_hex: str
    style_preference: str
