"""Hair-only regression tests; no models, network, or external services."""

import logging
import colorsys
import unittest

import cv2
import numpy as np

from ai.agents.color_agent.color_classifier import classify_hair_color
from ai.agents.color_agent.color_extractor import describe_regions, rgb_to_lab


class HairColorTests(unittest.TestCase):
    def test_categories_and_warm_brown_regressions(self):
        samples = [
            ([20, 18, 17], "Black"),
            ([65, 43, 32], "Dark Brown"),
            ([110, 75, 50], "Brown"),
            ([160, 120, 85], "Light Brown"),
            ([220, 195, 135], "Blonde"),
            ([185, 80, 35], "Red"),  # copper
            ([115, 40, 25], "Red"),  # auburn
            ([200, 95, 40], "Red"),  # ginger
            ([170, 170, 168], "Gray"),
            ([220, 220, 218], "Gray"),
            ([120, 80, 60], "Brown"),
            ([85, 55, 40], "Dark Brown"),
            ([120, 65, 50], "Dark Brown"),  # red reflections, moderate saturation
            ([80, 30, 20], "Dark Brown"),  # saturated but dark
        ]
        for rgb, expected in samples:
            with self.subTest(rgb=rgb):
                self.assertEqual(classify_hair_color(rgb, rgb_to_lab(rgb)), expected)
                self.assertEqual(classify_hair_color(rgb), expected)

    def test_warm_brown_range(self):
        # A range of moderate orange/red-brown colors, not a single fixture.
        for hue in (8, 16, 24, 32):
            for saturation in (0.35, 0.50, 0.60):
                for value in (0.28, 0.38, 0.48, 0.58):
                    rgb = [round(c * 255) for c in colorsys.hsv_to_rgb(hue / 360, saturation, value)]
                    with self.subTest(rgb=rgb):
                        self.assertIn(classify_hair_color(rgb, rgb_to_lab(rgb)), ("Dark Brown", "Brown", "Light Brown"))

    def test_mask_isolation_and_highlights(self):
        rgb = np.full((40, 40, 3), [250, 20, 20], dtype=np.uint8)
        hair = np.zeros((40, 40), dtype=bool)
        hair[5:35, 5:35] = True
        rgb[hair] = [120, 80, 60]
        rgb[10:12, 10:30] = [255, 255, 255]
        rgb[15:17, 10:30] = [5, 5, 5]
        skin = np.zeros_like(hair)
        skin[20:24, 20:24] = True
        rgb[skin] = [210, 160, 140]
        eye = np.zeros_like(hair)
        eye[0, 0] = True
        masks = {"hair_mask": hair, "skin_mask": skin,
                 "background_mask": ~hair & ~skin & ~eye,
                 "left_eye_mask": eye, "right_eye_mask": eye}
        result = describe_regions({"segmented": True, "masks": masks,
                                   "face_crop": cv2.cvtColor(rgb, cv2.COLOR_RGB2BGR)})
        self.assertEqual(result["hair"]["rgb"], [120, 80, 60])
        self.assertEqual(classify_hair_color(result["hair"]["rgb"], result["hair"]["lab"]), "Brown")

    def test_debug_fields(self):
        with self.assertLogs("ai.agents.color_agent.color_classifier", level=logging.DEBUG) as logs:
            classify_hair_color([120, 80, 60])
        for field in ("RGB", "HSV", "LAB", "BRIGHTNESS", "LABEL"):
            self.assertTrue(any(f"HAIR {field}:" in entry for entry in logs.output))


if __name__ == "__main__":
    logging.basicConfig(level=logging.DEBUG, format="%(message)s")
    unittest.main()
