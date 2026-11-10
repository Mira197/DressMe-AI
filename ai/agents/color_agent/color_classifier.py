"""Explainable coarse color categories for BO3."""

import colorsys
import logging

logger = logging.getLogger(__name__)


def classify_skin_tone(lab: list[float]) -> str:
    lightness = float(lab[0]) * 100 / 255
    if lightness < 25:
        return "deep"
    if lightness < 40:
        return "tan"
    if lightness < 57:
        return "medium"
    if lightness < 75:
        return "light"
    return "fair"


def classify_hair_color(rgb: list[int], lab: list[float] | None = None) -> str:
    """Classify RGB using HSV and OpenCV's uint8 LAB lightness convention.

    Brown and copper share orange hues; redness alone is insufficient. Require
    both strong saturation and red/orange hue before overriding a brown class.
    """
    r, g, b = [float(value) for value in rgb]
    if lab is None:
        from ai.agents.color_agent.color_extractor import rgb_to_lab
        lab = rgb_to_lab(rgb)
    lightness = float(lab[0]) * 100 / 255
    hue, saturation, value = colorsys.rgb_to_hsv(r / 255, g / 255, b / 255)
    hue *= 360
    label = _hair_label(lightness, hue, saturation, value, r, b)
    logger.debug("HAIR RGB: %s", rgb)
    logger.debug("HAIR HSV: H=%.2f degrees S=%.4f V=%.4f", hue, saturation, value)
    logger.debug("HAIR LAB: %s (OpenCV uint8)", lab)
    logger.debug("HAIR BRIGHTNESS: L*=%.2f V=%.4f", lightness, value)
    logger.debug("HAIR LABEL: %s", label)
    return label


def _hair_label(lightness: float, hue: float, saturation: float,
                value: float, r: float, b: float) -> str:
    """Thresholds use L* 0..100, hue degrees, and S/V 0..1."""
    if lightness < 18 or value < 48 / 255:
        return "Black"
    # Measured warm browns have S=.50-.55, vs copper/auburn S=.78-.81.
    # Require a visible signal even for saturated shadows; preserve dark brown.
    red_hue = hue <= 32 or hue >= 345
    if red_hue and saturation >= 0.65 and value >= 0.35 and 24 <= lightness < 65:
        return "Red"
    if lightness >= 45 and saturation < 0.16:
        return "Gray"
    if lightness > 68 and r >= b * 1.05 and saturation < 0.60:
        return "Blonde"
    if lightness < 35:
        return "Dark Brown"
    if lightness < 52:
        return "Brown"
    if lightness < 68:
        return "Light Brown"
    return "Other"


def classify_eye_color(rgb: list[int]) -> str:
    r, g, b = rgb
    h, saturation, value = colorsys.rgb_to_hsv(r / 255, g / 255, b / 255)
    if value < 0.25:
        return "Dark Brown"
    if r > b * 1.25 and r > g * 1.1:
        return "Brown"
    if g > r * 1.15 and g > b * 1.05:
        return "Green" if saturation > 0.18 else "Hazel"
    if b > r * 1.2:
        return "Blue"
    if saturation < 0.18 and value > 0.45:
        return "Gray"
    return "Hazel"


def classify_contrast(skin_lab: list[float], hair_lab: list[float], eye_lab: list[float]) -> str:
    values = [float(skin_lab[0]), float(hair_lab[0]), float(eye_lab[0])]
    spread = max(values) - min(values)
    if spread < 35:
        return "low"
    if spread < 75:
        return "medium"
    return "high"
