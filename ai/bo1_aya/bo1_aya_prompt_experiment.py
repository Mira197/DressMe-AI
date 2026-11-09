"""Read-only, offline CLIP prompt/crop comparison; never changes BO1 services."""

from __future__ import annotations

import argparse
import json
import os
from collections import Counter
from pathlib import Path
from typing import Sequence

from PIL import Image

from ai.bo1_aya.bo1_aya_attribute_classifier import PROMPTS, _pixel_color, foreground_color
from ai.bo1_aya.bo1_aya_clip_classifier import BO1ClipClassifier, _unit_vector
from ai.bo1_aya.bo1_aya_fashion_taxonomy import FASHION_CATEGORIES
from ai.bo1_aya.bo1_aya_visual_analyzer import BO1VisualAnalyzer


def _prompt_variants(attribute: str, value: str, category: str) -> tuple[str, str]:
    garment = category.replace("_", " ")
    label = value.replace("_", " ")
    if attribute == "category":
        return (f"a studio product photograph of a {label} isolated on a plain background",
                f"a front view of a {label} garment showing its full shape")
    if attribute == "sleeve_length":
        sleeves = {
            "sleeveless": (f"a studio product photograph of a sleeveless {garment}",
                           f"a front view of a {garment} without sleeves"),
            "short": (f"a studio product photograph of a short-sleeved {garment}",
                      f"a front view of a {garment} with short sleeves"),
            "long": (f"a studio product photograph of a long-sleeved {garment}",
                     f"a front view of a {garment} with long sleeves"),
        }
        return sleeves[value]
    if attribute == "closure":
        closures = {
            "buttons": (f"a studio product photograph of a {garment} with front buttons",
                        f"a close view of the button-fastened front of a {garment}"),
            "zipper": (f"a studio product photograph of a {garment} with a front zipper",
                       f"a close view of the zip-fastened front of a {garment}"),
            "pullover": (f"a studio product photograph of a pullover {garment} without front fasteners",
                         f"a close view of the plain front of a pullover {garment}"),
            "open_front": (f"a studio product photograph of a {garment} worn open without front fasteners",
                           f"a close view of the unfastened open front of a {garment}"),
        }
        return closures[value]
    descriptions = {
        "color": (f"a studio product photograph of a {label} {garment}",
                  f"a front view of a {garment} made of {label} colored fabric"),
        "style": (f"a studio product photograph of a {label} style {garment}",
                  f"a front view of a {garment} with a {label} clothing style"),
        "season": (f"a studio product photograph of a {garment} for {label} weather",
                   f"a front view of a {garment} worn during {label}"),
        "pattern": (f"a studio product photograph of a {garment} with a {label} pattern",
                    f"a front view of a {label} patterned {garment}"),
    }
    return descriptions[attribute]


def _embed_image(image: Image.Image) -> tuple[float, ...]:
    import torch
    from ai.vision.clip_model import get_clip_model, get_clip_processor, get_device

    inputs = get_clip_processor()(images=image.convert("RGB"), return_tensors="pt")
    inputs = {key: value.to(get_device()) for key, value in inputs.items()}
    with torch.inference_mode():
        output = get_clip_model().get_image_features(**inputs)
        if hasattr(output, "pooler_output"):
            output = output.pooler_output
    return _unit_vector(output[0].detach().cpu().tolist(), label="crop image embedding")


def _rank(clip: BO1ClipClassifier, embedding: Sequence[float], attribute: str,
          category: str) -> dict[str, object]:
    values = (tuple(item.key for item in FASHION_CATEGORIES) if attribute == "category"
              else tuple(PROMPTS[attribute]))
    prompts = tuple(prompt for value in values for prompt in _prompt_variants(attribute, value, category))
    encoded = clip._encode_text_prompts(prompts)
    image = _unit_vector(embedding, label="image embedding")
    ranked = []
    for index, value in enumerate(values):
        scores = [sum(a * b for a, b in zip(image, encoded[2 * index + j])) for j in (0, 1)]
        ranked.append({"value": value, "score": round(sum(scores) / 2, 6),
                       "formulation_scores": [round(score, 6) for score in scores]})
    ranked.sort(key=lambda row: (-row["score"], row["value"]))
    return {"top3": ranked[:3], "margin": round(ranked[0]["score"] - ranked[1]["score"], 6),
            "all_scores": ranked}


def _rough_contrast_crop(image: Image.Image) -> tuple[Image.Image, dict[str, object]]:
    """Only a border-contrast bounding box, not a clothing segmentation mask."""
    small = image.convert("RGB")
    small.thumbnail((256, 256))
    width, height = small.size
    pixels = small.load()
    assert pixels is not None
    corners = [pixels[x, y] for x, y in ((0, 0), (width - 1, 0), (0, height - 1), (width - 1, height - 1))]
    background = tuple(sorted(pixel[channel] for pixel in corners)[2] for channel in range(3))
    selected = [(x, y) for y in range(height) for x in range(width)
                if sum((channel - base) ** 2 for channel, base in zip(pixels[x, y], background)) >= 55 ** 2]
    if not selected:
        return image.copy(), {"method": "border_contrast", "usable": False, "reason": "no distinct pixels"}
    x0, y0 = min(x for x, _ in selected), min(y for _, y in selected)
    x1, y1 = max(x for x, _ in selected) + 1, max(y for _, y in selected) + 1
    padding_x, padding_y = max(1, width // 40), max(1, height // 40)
    x0, y0 = max(0, x0 - padding_x), max(0, y0 - padding_y)
    x1, y1 = min(width, x1 + padding_x), min(height, y1 + padding_y)
    scale_x, scale_y = image.width / width, image.height / height
    box = (int(x0 * scale_x), int(y0 * scale_y), int(x1 * scale_x), int(y1 * scale_y))
    return image.crop(box), {"method": "border_contrast", "usable": True, "box": box,
                             "selected_fraction": round(len(selected) / (width * height), 4),
                             "background_rgb": background}


def _color_diagnostics(path: Path) -> dict[str, object]:
    with Image.open(path) as opened:
        image = opened.convert("RGB")
        image.thumbnail((128, 128))
    width, height = image.size
    pixels = image.load()
    assert pixels is not None
    corners = [pixels[x, y] for x, y in ((0, 0), (width - 1, 0), (0, height - 1), (width - 1, height - 1))]
    background = tuple(sorted(pixel[channel] for pixel in corners)[2] for channel in range(3))
    votes: Counter[str] = Counter()
    selected = total = 0
    for y in range(height // 8, height * 7 // 8, 2):
        for x in range(width // 8, width * 7 // 8, 2):
            total += 1
            rgb = pixels[x, y]
            if sum((channel - base) ** 2 for channel, base in zip(rgb, background)) < 55 ** 2:
                continue
            selected += 1
            votes[_pixel_color(*rgb)] += 1
    estimate = foreground_color(path)
    return {"background_rgb": background, "selected_center_pixels": selected,
            "sampled_center_pixels": total, "selected_fraction": round(selected / total, 4) if total else 0,
            "color_votes": dict(votes.most_common()),
            "foreground_estimate": list(estimate) if estimate is not None else None}


def run(path: Path) -> dict[str, object]:
    os.environ["HF_HUB_OFFLINE"] = "1"
    os.environ["TRANSFORMERS_OFFLINE"] = "1"
    if not path.is_file():
        raise FileNotFoundError("Reference image is not available")
    BO1VisualAnalyzer._validate_image(path)
    analyzer = BO1VisualAnalyzer()
    baseline = analyzer.analyze(path)
    attributes = analyzer.suggest_attributes(path, baseline.embedding, baseline.predicted_category)
    with Image.open(path) as opened:
        full = opened.convert("RGB")
    rough, rough_info = _rough_contrast_crop(full)
    detail_box = (int(full.width * 0.34), int(full.height * 0.17),
                  int(full.width * 0.66), int(full.height * 0.85))
    detail = full.crop(detail_box)
    crops = {"full": tuple(baseline.embedding), "rough_garment_crop": _embed_image(rough),
             "central_closure_crop": _embed_image(detail)}
    category = baseline.predicted_category or baseline.category_matches[0].category
    compared = {}
    for name, embedding in crops.items():
        fields = ("category", "color", "style", "season", "pattern", "sleeve_length", "closure")
        if name == "central_closure_crop":
            fields = ("closure", "color", "pattern")
        compared[name] = {field: _rank(analyzer._classifier, embedding, field, category) for field in fields}
    return {
        "source_filename": path.name, "image_size": [full.width, full.height],
        "model": "openai/clip-vit-base-patch32", "embedding_dimension": 512,
        "conditioned_category": category,
        "baseline": {
            "category": {"predicted": baseline.predicted_category, "ambiguous": baseline.ambiguous,
                         "abstained": baseline.abstained, "margin": baseline.score_margin,
                         "top3": [match.model_dump() for match in baseline.category_matches]},
            "attributes": {name: result.model_dump() for name, result in attributes.items()},
        },
        "color_diagnostics": _color_diagnostics(path),
        "crops": {"rough_garment_crop": rough_info, "central_closure_crop": {"box": detail_box}},
        "conditioned_prompt_comparison": compared,
        "notes": ["Experimental prompt ranking is unthresholded and does not replace BO1 decisions.",
                  "The rough crop is a contrast bounding box, not a perfect garment mask.",
                  "One annotated image cannot estimate accuracy or calibrate thresholds."],
    }


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--image", type=Path, required=True)
    parser.add_argument("--compact", action="store_true", help="Print only Top-3, margins and diagnostics")
    args = parser.parse_args()
    outcome = run(args.image)
    if args.compact:
        comparison = outcome["conditioned_prompt_comparison"]
        outcome["conditioned_prompt_comparison"] = {
            crop: {name: {"top3": row["top3"], "margin": row["margin"]}
                   for name, row in fields.items()}
            for crop, fields in comparison.items()
        }
    print(json.dumps(outcome, indent=2, ensure_ascii=False))
