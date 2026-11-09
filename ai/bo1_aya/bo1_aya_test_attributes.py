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


def test_product_adaptive_colors_across_item_types(tmp_path: Path) -> None:
    clip = BO1ClipClassifier()
    classifier = BO1AttributeClassifier(clip)

    # 1. Red lipstick with black tube on white background
    img_red_lip = Image.new("RGB", (200, 300), "white")
    d = ImageDraw.Draw(img_red_lip)
    d.rectangle([70, 140, 130, 280], fill="black")
    d.polygon([(75, 125), (125, 125), (120, 50), (80, 50)], fill="red")
    path_red_lip = tmp_path / "bo1_aya_red_lip.png"
    img_red_lip.save(path_red_lip)
    emb_red_lip = clip.runtime.encode_images([path_red_lip])[0]
    res_red_lip = classifier.rank(emb_red_lip, "color", category="lipstick", image_path=path_red_lip)
    assert res_red_lip.predicted == "red"
    assert res_red_lip.matches[0].value == "red"
    assert not res_red_lip.ambiguous

    # 2. Pink lipstick with black tube
    img_pink_lip = Image.new("RGB", (200, 300), "white")
    d = ImageDraw.Draw(img_pink_lip)
    d.rectangle([70, 140, 130, 280], fill="black")
    d.polygon([(75, 125), (125, 125), (120, 50), (80, 50)], fill="#FF69B4")
    path_pink_lip = tmp_path / "bo1_aya_pink_lip.png"
    img_pink_lip.save(path_pink_lip)
    emb_pink_lip = clip.runtime.encode_images([path_pink_lip])[0]
    res_pink_lip = classifier.rank(emb_pink_lip, "color", category="lipstick", image_path=path_pink_lip)
    assert res_pink_lip.predicted == "pink"

    # 3. Nude lipstick with black tube
    img_nude_lip = Image.new("RGB", (200, 300), "white")
    d = ImageDraw.Draw(img_nude_lip)
    d.rectangle([70, 140, 130, 280], fill="black")
    d.polygon([(75, 125), (125, 125), (120, 50), (80, 50)], fill="#D2B48C")
    path_nude_lip = tmp_path / "bo1_aya_nude_lip.png"
    img_nude_lip.save(path_nude_lip)
    emb_nude_lip = clip.runtime.encode_images([path_nude_lip])[0]
    res_nude_lip = classifier.rank(emb_nude_lip, "color", category="lipstick", image_path=path_nude_lip)
    assert res_nude_lip.predicted == "beige"

    # 4. Red nail polish with black cap
    img_nail = Image.new("RGB", (200, 300), "white")
    d = ImageDraw.Draw(img_nail)
    d.rectangle([85, 40, 115, 130], fill="black")
    d.rectangle([65, 130, 135, 250], fill="red")
    path_nail = tmp_path / "bo1_aya_nail.png"
    img_nail.save(path_nail)
    emb_nail = clip.runtime.encode_images([path_nail])[0]
    res_nail = classifier.rank(emb_nail, "color", category="nail_polish", image_path=path_nail)
    assert res_nail.predicted == "red"

    # 5. Beige bag
    img_bag = Image.new("RGB", (200, 200), "white")
    d = ImageDraw.Draw(img_bag)
    d.rectangle([50, 60, 150, 170], fill="#E6D7B8")
    path_bag = tmp_path / "bo1_aya_bag.png"
    img_bag.save(path_bag)
    emb_bag = clip.runtime.encode_images([path_bag])[0]
    res_bag = classifier.rank(emb_bag, "color", category="bag", image_path=path_bag)
    assert res_bag.predicted == "beige"

    # 6. Gold jewelry: appearance suggested in matches, but never auto-confirmed (human review required)
    img_gold = Image.new("RGB", (200, 200), "white")
    d = ImageDraw.Draw(img_gold)
    d.ellipse([60, 50, 90, 150], outline="#D4AF37", width=10)
    d.ellipse([110, 50, 140, 150], outline="#D4AF37", width=10)
    path_gold = tmp_path / "bo1_aya_gold.png"
    img_gold.save(path_gold)
    emb_gold = clip.runtime.encode_images([path_gold])[0]
    res_gold = classifier.rank(emb_gold, "color", category="earrings", image_path=path_gold)
    assert res_gold.predicted is None
    assert res_gold.ambiguous is True
    assert "gold" in [m.value for m in res_gold.matches]

    # 7. Black jacket
    img_jacket = Image.new("RGB", (200, 200), "white")
    d = ImageDraw.Draw(img_jacket)
    d.rectangle([50, 40, 150, 180], fill="black")
    path_jacket = tmp_path / "bo1_aya_jacket.png"
    img_jacket.save(path_jacket)
    emb_jacket = clip.runtime.encode_images([path_jacket])[0]
    res_jacket = classifier.rank(emb_jacket, "color", category="jacket", image_path=path_jacket)
    assert res_jacket.matches[0].value == "black"

    # 8. Perfume: color not automatically inferred (abstention)
    res_perfume = classifier.rank(emb_jacket, "color", category="perfume", image_path=path_jacket)
    assert res_perfume.predicted is None
    assert res_perfume.matches == ()

    # 9. Ambiguous multi-color item (blue/yellow split): remains unknown / ambiguous
    img_ambig = Image.new("RGB", (200, 200), "white")
    d = ImageDraw.Draw(img_ambig)
    d.rectangle([50, 50, 100, 150], fill="blue")
    d.rectangle([100, 50, 150, 150], fill="yellow")
    path_ambig = tmp_path / "bo1_aya_ambig.png"
    img_ambig.save(path_ambig)
    emb_ambig = clip.runtime.encode_images([path_ambig])[0]
    res_ambig = classifier.rank(emb_ambig, "color", category="t_shirt", image_path=path_ambig)
    assert res_ambig.predicted is None
    assert res_ambig.ambiguous is True
