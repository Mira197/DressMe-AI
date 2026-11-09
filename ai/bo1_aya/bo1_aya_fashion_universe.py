"""Offline Fashion Universe classification, separate from the active pipeline.

PowerShell: python -m ai.bo1_aya.bo1_aya_fashion_universe image1.png image2.jpg
"""

from __future__ import annotations

import json
from hashlib import sha256
from math import isfinite, sqrt
from pathlib import Path
from threading import Lock
from typing import Sequence

from ai.bo1_aya.bo1_aya_clip_runtime import BO1_MODEL_ROOT, BO1ClipRuntime, get_bo1_clip_runtime
from ai.bo1_aya.bo1_aya_fashion_universe_contracts import CORNERS, FashionCornerPrediction, FashionUniverseResult


CONFIG_PATH = BO1_MODEL_ROOT / "bo1_aya_corner_config.json"


def _unit(values: Sequence[float]) -> tuple[float, ...]:
    if len(values) != 512:
        raise ValueError("Fashion Universe requires 512D projected CLIP vectors")
    vector = tuple(float(value) for value in values)
    norm = sqrt(sum(value * value for value in vector))
    if not all(isfinite(value) for value in vector) or not isfinite(norm) or norm <= 0:
        raise ValueError("Embedding must be finite and nonzero")
    return tuple(value / norm for value in vector)


class BO1FashionUniverse:
    """Exact exported prompts; cache text vectors once per classifier instance."""

    def __init__(self, runtime: BO1ClipRuntime | None = None) -> None:
        raw = CONFIG_PATH.read_bytes()
        config = json.loads(raw)
        if config.get("model_id") != "openai/clip-vit-base-patch32":
            raise ValueError("Unexpected Fashion Universe model")
        mapping = config["universes_and_corners"]
        if set(mapping) != set(CORNERS) or any(set(mapping[u]) != set(CORNERS[u]) for u in CORNERS):
            raise ValueError("Fashion Universe must contain exactly the exported 15 corners")
        self.corners = tuple((universe, corner) for universe in mapping for corner in mapping[universe])
        prompts = []
        for universe, corner in self.corners:
            pair = mapping[universe][corner]
            if not isinstance(pair, list) or len(pair) != 2 or any(not isinstance(p, str) or not p.strip() for p in pair):
                raise ValueError("Each corner requires exactly two nonempty exported prompts")
            prompts.extend(pair)
        self.prompts = tuple(prompts)
        self.review_margin = float(config["review_margin"])
        if not isfinite(self.review_margin) or not 0 <= self.review_margin <= 2:
            raise ValueError("Invalid exported review margin")
        self.config_version = "sha256:" + sha256(raw).hexdigest()
        self.runtime = runtime if runtime is not None else get_bo1_clip_runtime()
        self._texts: tuple[tuple[float, ...], ...] | None = None
        self._lock = Lock()

    def _text_vectors(self) -> tuple[tuple[float, ...], ...]:
        with self._lock:
            if self._texts is None:
                vectors = self.runtime.encode_text(self.prompts)
                if len(vectors) != 30:
                    raise ValueError("Expected 30 text embeddings")
                self._texts = tuple(_unit(vector) for vector in vectors)
            return self._texts

    def classify_embedding(self, embedding: Sequence[float], *, image_path: str = "") -> FashionUniverseResult:
        """Rank all corners by mean of the two individual cosine scores."""
        image = _unit(embedding)
        texts = self._text_vectors()
        scores = []
        for index, (universe, corner) in enumerate(self.corners):
            cosines = [max(-1.0, min(1.0, sum(a * b for a, b in zip(image, texts[2 * index + offset])))) for offset in (0, 1)]
            scores.append(FashionCornerPrediction(universe=universe, corner=corner, score=sum(cosines) / 2))
        # Stable ties preserve the exported corner ordering, not a fabricated confidence.
        top = sorted(scores, key=lambda item: -item.score)[:2]
        margin = top[0].score - top[1].score
        ambiguous = margin < self.review_margin
        return FashionUniverseResult(
            image_path=image_path, prediction=top[0], second_prediction=top[1],
            score_margin=margin, review_margin=self.review_margin, ambiguous=ambiguous,
            requires_human_validation=ambiguous,
            verification_status="review_required" if ambiguous else "predicted_unverified",
            config_version=self.config_version,
        )

    def classify_images(self, paths: Sequence[str | Path]) -> list[FashionUniverseResult]:
        """Process in input order with bounded memory; no writes or auto-filing."""
        if not paths:
            raise ValueError("At least one image is required")
        return [self.classify_image(path) for path in paths]

    def classify_image(self, path: str | Path) -> FashionUniverseResult:
        vectors = self.runtime.encode_images([path])
        if len(vectors) != 1:
            raise ValueError("Expected exactly one image embedding")
        return self.classify_embedding(vectors[0], image_path=str(path))


def main() -> None:
    import argparse

    parser = argparse.ArgumentParser(description="BO1 Fashion Universe — local, sans rangement automatique")
    parser.add_argument("images", nargs="+", type=Path)
    args = parser.parse_args()
    try:
        classifier = BO1FashionUniverse()
        for path in args.images:
            print(classifier.classify_image(path).model_dump_json(indent=2))
    except (FileNotFoundError, ValueError, TypeError, OSError) as error:
        parser.exit(2, f"Analyse locale impossible ({type(error).__name__}). Vérifiez les images et l’export BO1.\n")


if __name__ == "__main__":
    main()
