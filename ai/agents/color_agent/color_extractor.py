"""Color statistics and color-space conversion helpers."""

from typing import Any

import cv2
import numpy as np

from ai.agents.color_agent.schemas import ColorSample


def compute_average_color(region: np.ndarray) -> list[int]:
    """Return the average RGB color of a BGR image region."""
    if not isinstance(region, np.ndarray) or region.size == 0:
        raise ValueError("region must be a non-empty numpy array")
    if region.ndim != 3 or region.shape[2] != 3:
        raise ValueError("region must be a BGR color image")
    rgb = cv2.cvtColor(region, cv2.COLOR_BGR2RGB)
    return np.rint(rgb.reshape(-1, 3).mean(axis=0)).astype(int).tolist()


def extract_dominant_color(region: np.ndarray) -> list[int]:
    """Return a robust RGB dominant color using a compact OpenCV k-means."""
    if not isinstance(region, np.ndarray) or region.size == 0:
        raise ValueError("region must be a non-empty numpy array")
    pixels = cv2.cvtColor(region, cv2.COLOR_BGR2RGB).reshape(-1, 3).astype(np.float32)
    if len(pixels) < 4:
        return compute_average_color(region)
    criteria = (cv2.TERM_CRITERIA_EPS + cv2.TERM_CRITERIA_MAX_ITER, 20, 1.0)
    _, labels, centers = cv2.kmeans(
        pixels, min(3, len(pixels)), None, criteria, 3, cv2.KMEANS_PP_CENTERS
    )
    counts = np.bincount(labels.ravel())
    return np.rint(centers[int(np.argmax(counts))]).astype(int).tolist()


def rgb_to_hex(rgb: list[int] | tuple[int, int, int]) -> str:
    return "#{:02X}{:02X}{:02X}".format(*(max(0, min(255, int(value))) for value in rgb))


def rgb_to_lab(rgb: list[int] | tuple[int, int, int]) -> list[float]:
    pixel = np.uint8([[list(rgb)]])
    lab = cv2.cvtColor(pixel, cv2.COLOR_RGB2LAB)[0, 0]
    return [float(value) for value in lab]


def rgb_to_hsv(rgb: list[int] | tuple[int, int, int]) -> list[float]:
    pixel = np.uint8([[list(rgb)]])
    hsv = cv2.cvtColor(pixel, cv2.COLOR_RGB2HSV)[0, 0]
    return [float(value) for value in hsv]


def extract_color_from_mask(image: np.ndarray, mask: np.ndarray) -> ColorSample:
    """Extract a median RGB color from valid pixels selected by a boolean mask."""
    if image.ndim != 3 or image.shape[2] != 3 or mask.shape != image.shape[:2]:
        raise ValueError("image and mask dimensions are incompatible")
    rgb = cv2.cvtColor(image, cv2.COLOR_BGR2RGB)
    pixels = rgb[mask.astype(bool)]
    if len(pixels) == 0:
        raise ValueError("mask contains no valid pixels")
    pixels = pixels[np.all(np.isfinite(pixels), axis=1)]
    color = np.median(pixels, axis=0).astype(int).tolist()
    return {
        "rgb": color,
        "hex": rgb_to_hex(color),
        "lab": rgb_to_lab(color),
        "hsv": rgb_to_hsv(color),
    }


def describe_color(region: np.ndarray) -> ColorSample:
    rgb = extract_dominant_color(region)
    return {"rgb": rgb, "hex": rgb_to_hex(rgb), "lab": rgb_to_lab(rgb), "hsv": rgb_to_hsv(rgb)}


def _describe_masked_hair(image: np.ndarray, masks: dict[str, np.ndarray]) -> ColorSample:
    """Use only semantic hair pixels, with a conservative boundary inset."""
    mask = masks["hair_mask"].astype(bool).copy()
    for name in ("skin_mask", "background_mask", "left_eye_mask", "right_eye_mask"):
        mask &= ~masks[name].astype(bool)
    interior = cv2.erode(mask.astype(np.uint8), np.ones((3, 3), np.uint8)).astype(bool)
    if np.count_nonzero(interior) >= max(8, np.count_nonzero(mask) // 2):
        mask = interior
    pixels = cv2.cvtColor(image, cv2.COLOR_BGR2RGB)[mask]
    if not len(pixels):
        raise ValueError("hair mask contains no valid pixels")
    # Symmetric percentile trimming removes extreme shadows and highlights,
    # without deleting naturally blond or gray hair by an absolute RGB cutoff.
    lightness = cv2.cvtColor(pixels.reshape(-1, 1, 3), cv2.COLOR_RGB2LAB)[:, 0, 0]
    low, high = np.percentile(lightness, [5, 95])
    pixels = pixels[(lightness >= low) & (lightness <= high)]
    color = np.rint(np.median(pixels, axis=0)).astype(int).tolist()
    return {"rgb": color, "hex": rgb_to_hex(color), "lab": rgb_to_lab(color), "hsv": rgb_to_hsv(color)}


def _hair_pixels(regions: list[np.ndarray], skin_rgb: list[int]) -> np.ndarray:
    pixels = np.concatenate(
        [cv2.cvtColor(region, cv2.COLOR_BGR2RGB).reshape(-1, 3) for region in regions],
        axis=0,
    ).astype(np.float32)
    lab_pixels = cv2.cvtColor(pixels.reshape(-1, 1, 3).astype(np.uint8), cv2.COLOR_RGB2LAB)
    skin_lab = cv2.cvtColor(
        np.uint8([[skin_rgb]]), cv2.COLOR_RGB2LAB
    )[0, 0].astype(np.float32)
    distances = np.linalg.norm(lab_pixels.reshape(-1, 3) - skin_lab, axis=1)
    hsv = cv2.cvtColor(pixels.reshape(-1, 1, 3).astype(np.uint8), cv2.COLOR_RGB2HSV)
    value = hsv[:, 0, 2]
    saturation = hsv[:, 0, 1]
    not_background = ~((value > 242) & (saturation < 35))
    not_skin = distances > 14
    not_parasite = saturation < 245
    filtered = pixels[not_background & not_skin & not_parasite]
    return filtered if len(filtered) >= 8 else pixels[not_background]


def extract_hair_color(regions: list[np.ndarray], skin_rgb: list[int]) -> list[int]:
    """Extract a plausible hair RGB color from multiple filtered regions."""
    pixels = _hair_pixels(regions, skin_rgb)
    if len(pixels) < 4:
        return np.rint(np.median(pixels, axis=0)).astype(int).tolist()
    cluster_count = min(4, len(pixels))
    criteria = (cv2.TERM_CRITERIA_EPS + cv2.TERM_CRITERIA_MAX_ITER, 30, 1.0)
    _, labels, centers = cv2.kmeans(
        pixels, cluster_count, None, criteria, 4, cv2.KMEANS_PP_CENTERS
    )
    counts = np.bincount(labels.ravel(), minlength=cluster_count)
    center_labs = cv2.cvtColor(
        np.rint(centers).clip(0, 255).astype(np.uint8).reshape(-1, 1, 3),
        cv2.COLOR_RGB2LAB,
    )[:, 0, 0]
    valid = counts >= max(2, int(len(pixels) * 0.03))
    # Dark hair is easily contaminated by a bright background, so prefer the
    # darkest substantial cluster. Lighter clusters remain available for blond hair.
    valid_indices = np.flatnonzero(valid)
    if len(valid_indices) == 0:
        selected = int(np.argmax(counts))
    else:
        selected = int(valid_indices[np.argmin(center_labs[valid_indices])])
    return np.rint(centers[selected]).clip(0, 255).astype(int).tolist()


def describe_regions(regions: dict[str, Any]) -> dict[str, Any]:
    if regions.get("segmented"):
        image = regions["face_crop"]
        skin = extract_color_from_mask(image, regions["masks"]["skin_mask"])
        hair = _describe_masked_hair(image, regions["masks"])
        eyes = extract_color_from_mask(
            image,
            regions["masks"]["left_eye_mask"] | regions["masks"]["right_eye_mask"],
        )
        return {
            "skin": [skin],
            "hair": hair,
            "eyes": [eyes],
            "skin_average": skin,
            "eyes_average": eyes,
        }
    skin_colors = [describe_color(region) for region in regions["skin"]]
    eye_colors = [describe_color(region) for region in regions["eyes"]]
    skin_rgb = np.rint(np.mean([color["rgb"] for color in skin_colors], axis=0)).astype(int).tolist()
    eye_rgb = np.rint(np.mean([color["rgb"] for color in eye_colors], axis=0)).astype(int).tolist()
    hair_rgb = extract_hair_color(regions["hair"], skin_rgb)
    return {
        "skin": skin_colors,
        "hair": {"rgb": hair_rgb, "hex": rgb_to_hex(hair_rgb), "lab": rgb_to_lab(hair_rgb)},
        "eyes": eye_colors,
        "skin_average": {"rgb": skin_rgb, "hex": rgb_to_hex(skin_rgb), "lab": rgb_to_lab(skin_rgb)},
        "eyes_average": {"rgb": eye_rgb, "hex": rgb_to_hex(eye_rgb), "lab": rgb_to_lab(eye_rgb)},
    }
