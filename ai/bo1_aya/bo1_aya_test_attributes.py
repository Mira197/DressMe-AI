"""Offline attribute tests: synthetic color examples are not accuracy benchmarks."""

from __future__ import annotations

from pathlib import Path

import pytest
from PIL import Image, ImageDraw

from ai.bo1_aya.bo1_aya_attribute_classifier import BO1AttributeClassifier, foreground_color
from ai.bo1_aya.bo1_aya_clip_classifier import BO1ClipClassifier


def _image(path: Path, garment: tuple[int, int, int], background: tuple[int, int, int],
           *, pattern: bool = False) -> Path:
    image = Image.new("RGB", (100, 100), background)
    draw = ImageDraw.Draw(image)
    draw.rectangle((18, 18, 82, 82), fill=garment)
    if pattern:
        for x in range(25, 80, 12):
            draw.ellipse((x, 30, x + 5, 35), fill=(255, 255, 255))
    image.save(path)
    return path


@pytest.mark.parametrize(("name", "garment", "background", "expected"), [
    ("black_jacket", (8, 8, 8), (245, 245, 245), "black"),
    ("white_shirt", (250, 250, 250), (15, 15, 15), "white"),
    ("blue_jeans", (24, 56, 170), (250, 250, 250), "blue"),
    ("patterned_dress", (175, 28, 38), (245, 245, 245), "red"),
    ("light_on_dark", (210, 180, 140), (20, 20, 20), "beige"),
    ("dark_on_light", (20, 30, 90), (245, 245, 245), "blue"),
])
def test_synthetic_foreground_color_cases(tmp_path: Path, name: str, garment: tuple[int, int, int],
                                          background: tuple[int, int, int], expected: str) -> None:
    path = _image(tmp_path / f"bo1_aya_{name}.png", garment, background, pattern=name == "patterned_dress")
    estimate = foreground_color(path)
    assert estimate is not None and estimate[0] == expected


def test_flat_image_color_is_unknown(tmp_path: Path) -> None:
    path = tmp_path / "bo1_aya_flat.png"
    Image.new("RGB", (100, 100), "black").save(path)
    assert foreground_color(path) is None


def test_clip_cosine_scores_and_foreground_agreement(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    clip = BO1ClipClassifier()
    basis_black = (1.0,) + (0.0,) * 511
    basis_other = (0.0, 1.0) + (0.0,) * 510
    def encode(prompts: tuple[str, ...]) -> tuple[tuple[float, ...], ...]:
        return tuple(basis_black if "black" in prompt else basis_other for prompt in prompts)
    monkeypatch.setattr(clip, "_encode_text_prompts", encode)
    classifier = BO1AttributeClassifier(clip)
    path = _image(tmp_path / "bo1_aya_black.png", (5, 5, 5), (250, 250, 250))
    result = classifier.rank(basis_black, "color", image_path=path)
    assert result.predicted == "black"
    assert result.matches[0].score == pytest.approx(1.0)
    assert result.method == "clip_cosine_and_foreground"
    assert classifier.rank(basis_black, "color", image_path=None).predicted is None
    assert classifier.rank(basis_black, "sleeve_length", category="jeans").method == "not_applicable"
    assert classifier.rank(basis_black, "closure", category="shoes").matches == ()


def test_unknown_when_clip_and_foreground_disagree(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    clip = BO1ClipClassifier()
    black = (1.0,) + (0.0,) * 511
    other = (0.0, 1.0) + (0.0,) * 510
    monkeypatch.setattr(clip, "_encode_text_prompts", lambda prompts: tuple(black if "black" in prompt else other for prompt in prompts))
    path = _image(tmp_path / "bo1_aya_white.png", (250, 250, 250), (5, 5, 5))
    suggestion = BO1AttributeClassifier(clip).rank(black, "color", image_path=path)
    assert suggestion.predicted is None and suggestion.ambiguous
