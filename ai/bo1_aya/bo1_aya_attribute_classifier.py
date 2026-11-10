"""Closed-vocabulary CLIP attribute suggestions for BO1, never probabilities."""

from __future__ import annotations

from collections import Counter
from colorsys import rgb_to_hsv
from dataclasses import dataclass
from math import isfinite
from pathlib import Path
from threading import Lock
from typing import Sequence

from PIL import Image

from ai.bo1_aya.bo1_aya_clip_classifier import BO1ClipClassifier, _unit_vector
from ai.bo1_aya.bo1_aya_article_policy import visual_attribute_applicable


PROMPTS: dict[str, dict[str, tuple[str, ...]]] = {
    "color": {
        name: (f"a photo of a {name} fashion item", f"a product photo of a {name} item")
        for name in ("black", "white", "gray", "blue", "red", "beige", "brown", "green", "pink", "yellow", "purple", "orange")
    },
    "style": {
        "casual": ("a photo of a casual everyday garment", "casual everyday clothing"),
        "formal": ("a photo of formal tailored clothing", "a formal dress garment"),
        "sporty": ("a photo of sportswear clothing", "an athletic sporty garment"),
        "streetwear": ("a photo of streetwear clothing", "an urban streetwear garment"),
    },
    "season": {
        "spring": ("a lightweight spring garment", "clothing worn in spring weather"),
        "summer": ("a lightweight summer garment", "clothing worn in hot summer weather"),
        "autumn": ("an autumn layering garment", "clothing worn in cool autumn weather"),
        "winter": ("a warm winter garment", "clothing worn in cold winter weather"),
        "all_seasons": ("a versatile year-round everyday fashion item worn across all four seasons", "an everyday basic suitable for spring summer autumn and winter with appropriate layering"),
        "spring+autumn": ("a transitional spring and autumn layering garment", "a light outer layer for mild spring and autumn weather"),
    },
    "pattern": {
        "solid": ("a plain solid color garment", "clothing with no printed pattern"),
        "striped": ("a striped garment", "clothing with visible stripes"),
        "floral": ("a floral print garment", "clothing with a flower pattern"),
        "checked": ("a checked plaid garment", "clothing with a checkered pattern"),
        "polka_dot": ("a polka dot garment", "clothing with a dotted pattern"),
    },
    "sleeve_length": {
        "sleeveless": ("a sleeveless garment", "clothing with no sleeves"),
        "short": ("a short sleeve garment", "clothing with short sleeves"),
        "long": ("a long sleeve garment", "clothing with long sleeves"),
    },
    "closure": {
        "buttons": ("a garment with visible front buttons", "button-front clothing"),
        "zipper": ("a garment with a visible front zipper", "zip-front clothing"),
        "pullover": ("a pullover garment without a front closure", "pull-on clothing"),
        "open_front": ("an open-front garment without a closure", "open-front clothing"),
    },
}
PROMPTS["color"].update({
    "gold": ("a product photo of a gold-colored fashion accessory", "a photo of an accessory with a golden appearance"),
    "silver": ("a product photo of a silver-colored fashion accessory", "a photo of an accessory with a silvery appearance"),
})

SLEEVE_CATEGORIES = frozenset({"t_shirt", "shirt", "sweater", "sweatshirt", "jacket", "blazer", "coat", "dress"})
CLOSURE_CATEGORIES = frozenset({"shirt", "sweater", "sweatshirt", "jacket", "blazer", "coat", "dress"})
# Relative margins are conservative UI hints, not validated accuracy thresholds.
MIN_MARGINS = {"color": 0.025, "style": 0.04, "season": 0.07, "pattern": 0.04,
               "sleeve_length": 0.05, "closure": 0.06}


@dataclass(frozen=True)
class AttributeMatch:
    value: str
    score: float


@dataclass(frozen=True)
class AttributeSuggestion:
    predicted: str | None
    matches: tuple[AttributeMatch, ...]
    ambiguous: bool
    score_margin: float
    method: str = "clip_cosine"
    explanation: str | None = None


def _pixel_color(r: int, g: int, b: int) -> str:
    h, s, v = rgb_to_hsv(r / 255, g / 255, b / 255)
    if v < 0.2:
        return "black"
    if s < 0.16:
        return "white" if v > 0.82 else "gray"
    if 0.07 <= h < 0.16 and s < 0.55:
        return "beige"
    if 0.04 <= h < 0.14 and v < 0.65:
        return "brown"
    if h < 0.04 or h >= 0.96:
        return "red"
    if h < 0.12:
        return "orange"
    if h < 0.18:
        return "yellow"
    if h < 0.46:
        return "green"
    if h < 0.72:
        return "blue"
    if h < 0.84:
        return "purple"
    return "pink"


def foreground_color(path: Path, *, category: str | None = None) -> tuple[str, float] | None:
    """Estimate item color only when center pixels separate from border background."""
    with Image.open(path) as opened:
        image = opened.convert("RGB")
        image.thumbnail((128, 128))
    width, height = image.size
    pixels = image.load()
    if pixels is None:
        return None
    corners = [pixels[x, y] for x, y in ((0, 0), (width - 1, 0), (0, height - 1), (width - 1, height - 1))]
    background = tuple(sorted(pixel[channel] for pixel in corners)[2] for channel in range(3))
    votes: Counter[str] = Counter()
    chromatic_votes: Counter[str] = Counter()
    selected = 0
    total = 0
    for y in range(height // 8, height * 7 // 8, 2):
        for x in range(width // 8, width * 7 // 8, 2):
            total += 1
            r, g, b = pixels[x, y]
            if sum((channel - base) ** 2 for channel, base in zip((r, g, b), background)) < 55 ** 2:
                continue
            selected += 1
            color_name = _pixel_color(r, g, b)
            votes[color_name] += 1
            if color_name not in ("black", "white", "gray"):
                chromatic_votes[color_name] += 1
    if selected < max(12, total // 10) or not votes:
        return None

    # For cosmetics (lipstick, lip gloss, nail polish), the product tint is often surrounded
    # by a neutral casing or cap (black tube, silver wand, white lid). If a distinct chromatic
    # hue is present on the product tip/body, it represents the product shade.
    is_cosmetic = category in {"lipstick", "lip_gloss", "nail_polish"}
    if is_cosmetic and chromatic_votes:
        chroma_dominant, chroma_count = chromatic_votes.most_common(1)[0]
        if chroma_count >= selected * 0.15 or chroma_count >= sum(chromatic_votes.values()) * 0.50:
            return chroma_dominant, chroma_count / selected

    dominant, count = votes.most_common(1)[0]
    return dominant, count / selected


class BO1AttributeClassifier:
    """Ranks attribute prompts against the same projected 512D image embedding."""

    def __init__(self, clip: BO1ClipClassifier) -> None:
        self.clip = clip
        self._text_cache: dict[str, tuple[tuple[float, ...], ...]] = {}
        self._lock = Lock()

    def _text_vectors(self, attribute: str) -> tuple[tuple[float, ...], ...]:
        with self._lock:
            if attribute not in self._text_cache:
                prompts = tuple(prompt for templates in PROMPTS[attribute].values() for prompt in templates)
                self._text_cache[attribute] = self.clip._encode_text_prompts(prompts)
            return self._text_cache[attribute]

    def rank(self, embedding: Sequence[float], attribute: str, *, category: str | None = None,
             image_path: Path | None = None, category_reliable: bool = False) -> AttributeSuggestion:
        if attribute not in PROMPTS:
            raise ValueError("Unknown BO1 attribute")
        if attribute == "sleeve_length" and category not in SLEEVE_CATEGORIES:
            return AttributeSuggestion(None, (), True, 0.0, "not_applicable")
        if attribute == "closure" and category not in CLOSURE_CATEGORIES:
            return AttributeSuggestion(None, (), True, 0.0, "not_applicable")
        if not visual_attribute_applicable(attribute, category):
            # Null/empty keeps existing API scalar contracts intact; only
            # sleeves/closure may persist the literal not_applicable.
            return AttributeSuggestion(None, (), True, 0.0, "clip_cosine")
        if attribute == "season" and category == "sunglasses" and category_reliable:
            return AttributeSuggestion("all_seasons", (), True, 0.0, "category_use_hint",
                "Sunglasses can be used for sun protection in any season. All Seasons is a use suggestion based on the identified category, not a photo measurement of UV protection. Confirm your intended use or leave the season Unknown.")
        vector = _unit_vector(embedding, label="image embedding")
        text_vectors = self._text_vectors(attribute)
        expected = sum(len(templates) for templates in PROMPTS[attribute].values())
        if len(text_vectors) != expected:
            raise ValueError("CLIP returned an unexpected number of attribute embeddings")
        ranked = []
        offset = 0
        for name, templates in PROMPTS[attribute].items():
            scores = [sum(a * b for a, b in zip(vector, _unit_vector(text_vectors[offset + index], label="text embedding")))
                      for index in range(len(templates))]
            offset += len(templates)
            ranked.append(AttributeMatch(name, max(-1.0, min(1.0, sum(scores) / len(scores)))))
        ranked.sort(key=lambda item: (-item.score, item.value))
        top = tuple(ranked[:3])
        margin = top[0].score - top[1].score
        confident = isfinite(margin) and margin >= MIN_MARGINS[attribute]
        method = "clip_cosine"
        if attribute == "color":
            estimate = foreground_color(image_path, category=category) if image_path is not None else None
            # Never infer color from background-dominated pixels or CLIP alone.
            top_matches = [m.value for m in top]
            is_cosmetic = category in {"lipstick", "lip_gloss", "nail_polish"}
            if is_cosmetic and estimate:
                # In cosmetics, if the visible cosmetic hue appears in the top CLIP candidates
                # and foreground analysis detects the shade, accept the product shade.
                fg_color, fg_ratio = estimate
                match_pos = top_matches.index(fg_color) if fg_color in top_matches else -1
                if match_pos != -1 and fg_ratio >= 0.15:
                    confident = True
                    # If the chromatic product color was ranked #2 behind packaging neutral (e.g. black tube),
                    # prioritize the actual product shade.
                    if match_pos > 0:
                        reordered = [top[match_pos]] + [m for i, m in enumerate(top) if i != match_pos]
                        top = tuple(reordered)
                else:
                    confident = False
            else:
                confident = bool(confident and estimate and estimate[0] == top[0].value and estimate[1] >= 0.55)
            if top[0].value in {"gold", "silver"}:
                # RGB cannot prove a metallic finish or material. Even the
                # real CLIP Top-1 appearance must be explicitly reviewed.
                confident = False
            method = "clip_cosine_and_foreground"
        elif attribute == "season":
            # CLIP ranks visual/use descriptions, not thermal performance. Even a
            # strong recommendation needs human confirmation of actual use/lining.
            versatile = category in {"jeans", "shirt", "t_shirt", "trousers", "shoes", "bag", "accessory",
                                     "earrings", "necklace", "bracelet", "ring", "watch", "hair_clip", "headband", "scrunchie"}
            confident = confident and top[0].score >= 0.25
            if category == "sunglasses" and not category_reliable:
                confident = False
            if top[0].value == "all_seasons" and not versatile:
                confident = False
            return AttributeSuggestion(
                top[0].value if confident else None, top, True, margin, method,
                "Season suitability needs your review. Check actual fabric, lining, thickness, layering, climate and intended use; a photo cannot establish these reliably. "
                + ("This category can be versatile year-round, but is not automatically All Seasons." if versatile else
                   "Use visible coverage and design as clues, not proof of warmth or fabric composition."),
            )
        return AttributeSuggestion(top[0].value if confident else None, top, not confident, margin, method)
