"""BO1 zero-shot category ranking using the isolated exported CLIP runtime."""

from __future__ import annotations

from dataclasses import dataclass
from math import isfinite, sqrt
from threading import Lock
from typing import Sequence

from ai.bo1_aya.bo1_aya_config import BO1_EMBEDDING_DIMENSION
from ai.bo1_aya.bo1_aya_clip_runtime import BO1ClipRuntime, get_bo1_clip_runtime
from ai.bo1_aya.bo1_aya_fashion_taxonomy import (
    AMBIGUOUS_CATEGORY_PAIRS,
    FASHION_CATEGORIES,
    FashionCategory,
)


def _unit_vector(values: Sequence[float], *, label: str) -> tuple[float, ...]:
    if len(values) != BO1_EMBEDDING_DIMENSION:
        raise ValueError(f"{label} must have {BO1_EMBEDDING_DIMENSION} dimensions")
    vector = tuple(float(value) for value in values)
    if not all(isfinite(value) for value in vector):
        raise ValueError(f"{label} must contain only finite values")
    norm = sqrt(sum(value * value for value in vector))
    if norm == 0:
        raise ValueError(f"{label} cannot be a zero vector")
    return tuple(value / norm for value in vector)


@dataclass(frozen=True)
class CategoryMatch:
    category: str
    score: float  # Mean cosine similarity over this category's prompt templates.


@dataclass(frozen=True)
class CategoryClassification:
    top_categories: tuple[CategoryMatch, ...]
    normalized_embedding: tuple[float, ...]
    ambiguous: bool
    abstained: bool
    score_margin: float


class BO1ClipClassifier:
    """Ranks categories; an optional margin policy must be calibrated externally."""

    def __init__(
        self,
        categories: tuple[FashionCategory, ...] = FASHION_CATEGORIES,
        *,
        min_top_two_margin: float | None = None,
        runtime: BO1ClipRuntime | None = None,
    ) -> None:
        if len(categories) < 3:
            raise ValueError("At least three categories are required for Top-3")
        keys = [category.key for category in categories]
        if len(set(keys)) != len(keys) or any(not key for key in keys):
            raise ValueError("Category keys must be unique and nonempty")
        if any(not category.prompts or any(not prompt.strip() for prompt in category.prompts) for category in categories):
            raise ValueError("Every category needs nonempty prompts")
        if min_top_two_margin is not None and not 0 <= min_top_two_margin <= 2:
            raise ValueError("min_top_two_margin must be between 0 and 2")
        self._categories = categories
        self.runtime = runtime if runtime is not None else get_bo1_clip_runtime()
        self._min_top_two_margin = min_top_two_margin
        self._text_embeddings: tuple[tuple[float, ...], ...] | None = None
        self._cache_lock = Lock()

    def _encode_text_prompts(self, prompts: tuple[str, ...]) -> tuple[tuple[float, ...], ...]:
        """Use the same process-local model as image and Fashion encoding."""
        rows = self.runtime.encode_text(prompts)
        if len(rows) != len(prompts):
            raise ValueError("CLIP returned an unexpected number of text embeddings")
        return tuple(_unit_vector(row, label="text embedding") for row in rows)

    def _cached_text_embeddings(self) -> tuple[tuple[float, ...], ...]:
        with self._cache_lock:
            if self._text_embeddings is None:
                prompts = tuple(prompt for category in self._categories for prompt in category.prompts)
                self._text_embeddings = self._encode_text_prompts(prompts)
            return self._text_embeddings

    def classify_embedding(self, image_embedding: Sequence[float]) -> CategoryClassification:
        """Return Top-3 mean cosine matches, without probability calibration."""
        image_vector = _unit_vector(image_embedding, label="image embedding")
        text_vectors = self._cached_text_embeddings()
        expected_count = sum(len(category.prompts) for category in self._categories)
        if len(text_vectors) != expected_count:
            raise ValueError("Text embedding count does not match the taxonomy")
        matches: list[CategoryMatch] = []
        index = 0
        for category in self._categories:
            scores = []
            for _ in category.prompts:
                text_vector = _unit_vector(text_vectors[index], label="text embedding")
                cosine = sum(a * b for a, b in zip(image_vector, text_vector))
                scores.append(max(-1.0, min(1.0, cosine)))
                index += 1
            matches.append(CategoryMatch(category.key, sum(scores) / len(scores)))
        top = tuple(sorted(matches, key=lambda item: (-item.score, item.category))[:3])
        margin = top[0].score - top[1].score
        ambiguous = frozenset((top[0].category, top[1].category)) in AMBIGUOUS_CATEGORY_PAIRS
        abstained = self._min_top_two_margin is not None and margin < self._min_top_two_margin
        return CategoryClassification(top, image_vector, ambiguous, abstained, margin)
