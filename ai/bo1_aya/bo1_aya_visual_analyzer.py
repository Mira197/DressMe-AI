"""Local image validation and BO1 category analysis."""

from __future__ import annotations

from math import isclose, isfinite, sqrt
from pathlib import Path
from typing import Literal

from pydantic import Field, model_validator

from ai.bo1_aya.bo1_aya_clip_classifier import BO1ClipClassifier, CategoryClassification
from ai.bo1_aya.bo1_aya_attribute_classifier import BO1AttributeClassifier
from ai.bo1_aya.bo1_aya_contracts import AttributeProvenance, BO1Contract


ACCEPTED_FORMATS = frozenset({"JPEG", "PNG", "WEBP"})
MAX_FILE_BYTES = 25 * 1024 * 1024
MAX_IMAGE_PIXELS = 20_000_000
MAX_IMAGE_SIDE = 8_000


class BO1CategoryMatch(BO1Contract):
    category: str = Field(min_length=1)
    score: float = Field(ge=-1, le=1)


class BO1AttributeMatch(BO1Contract):
    value: str = Field(min_length=1)
    score: float = Field(ge=-1, le=1)


class BO1AttributeSuggestion(BO1Contract):
    predicted: str | None = None
    matches: list[BO1AttributeMatch]
    ambiguous: bool
    score_margin: float = Field(ge=0, le=2)
    method: Literal["clip_cosine", "clip_cosine_and_foreground", "not_applicable"]


class BO1VisualAnalysis(BO1Contract):
    """Prediction only: no garment ownership or user confirmation is implied."""

    image_path: str
    clip_model: Literal["openai/clip-vit-base-patch32"] = "openai/clip-vit-base-patch32"
    embedding_dimension: Literal[512] = 512
    embedding: list[float] = Field(min_length=512, max_length=512)
    category_matches: list[BO1CategoryMatch] = Field(min_length=3, max_length=3)
    predicted_category: str | None = None
    category_provenance: Literal[AttributeProvenance.PREDICTED] | None = None
    ambiguous: bool
    abstained: bool
    score_margin: float = Field(ge=0, le=2)
    attribute_suggestions: dict[Literal["color", "style", "season", "pattern", "sleeve_length", "closure"], BO1AttributeSuggestion] = Field(default_factory=dict)

    @model_validator(mode="after")
    def category_state_is_consistent(self) -> BO1VisualAnalysis:
        if not all(isfinite(value) for value in self.embedding) or not isclose(
            sqrt(sum(value * value for value in self.embedding)), 1.0, abs_tol=1e-5
        ):
            raise ValueError("embedding must be a finite unit vector")
        categories = [match.category for match in self.category_matches]
        scores = [match.score for match in self.category_matches]
        if len(set(categories)) != 3 or scores != sorted(scores, reverse=True):
            raise ValueError("category_matches must be unique and sorted by score")
        if not isclose(self.score_margin, scores[0] - scores[1], abs_tol=1e-5):
            raise ValueError("score_margin must equal the top-two score difference")
        if self.abstained and (self.predicted_category is not None or self.category_provenance is not None):
            raise ValueError("Abstained analysis cannot assert a category")
        if not self.abstained and (
            self.predicted_category != self.category_matches[0].category
            or self.category_provenance != AttributeProvenance.PREDICTED
        ):
            raise ValueError("Predicted category must be the top match and marked predicted")
        return self


class BO1VisualAnalyzer:
    def __init__(self, classifier: BO1ClipClassifier | None = None) -> None:
        self._classifier = classifier if classifier is not None else BO1ClipClassifier()
        self._attributes = BO1AttributeClassifier(self._classifier)
        self._shared_encoder_unsupported = False

    def suggest_attributes(self, path: Path, embedding: list[float], category: str | None) -> dict[str, BO1AttributeSuggestion]:
        """Rank visual attributes; only four reviewed fields are persisted by BO1."""
        suggestions = {}
        for attribute in ("color", "style", "season", "pattern", "sleeve_length", "closure"):
            result = self._attributes.rank(embedding, attribute, category=category, image_path=path)
            suggestions[attribute] = BO1AttributeSuggestion(
                predicted=result.predicted,
                matches=[BO1AttributeMatch(value=item.value, score=item.score) for item in result.matches],
                ambiguous=result.ambiguous, score_margin=result.score_margin, method=result.method,
            )
        return suggestions

    @staticmethod
    def _validate_image(path: Path) -> None:
        if not path.is_file():
            raise FileNotFoundError(f"Image file not found: {path}")
        if path.stat().st_size > MAX_FILE_BYTES:
            raise ValueError(f"Image exceeds {MAX_FILE_BYTES} bytes")
        try:
            from PIL import Image, UnidentifiedImageError
        except ImportError as error:
            raise RuntimeError("Pillow is required for BO1 image validation") from error

        try:
            with Image.open(path) as image:
                if image.format not in ACCEPTED_FORMATS:
                    raise ValueError(f"Unsupported image format: {image.format}")
                width, height = image.size
                if width < 1 or height < 1 or width > MAX_IMAGE_SIDE or height > MAX_IMAGE_SIDE or width * height > MAX_IMAGE_PIXELS:
                    raise ValueError("Image dimensions exceed BO1 limits")
                image.verify()
        except (UnidentifiedImageError, OSError) as error:
            raise ValueError(f"Unreadable or corrupt image: {path}") from error

    def analyze(self, image_path: str | Path) -> BO1VisualAnalysis:
        path = Path(image_path)
        self._validate_image(path)
        from ai.vision.image_encoder import encode_image

        if self._shared_encoder_unsupported:
            embedding = self._encode_image_compat(path)
        else:
            try:
                embedding = encode_image(str(path))
            except AttributeError as error:
                # Shared encoder assumes get_image_features returns a Tensor.
                # Transformers 5.19 returns BaseModelOutputWithPooling instead.
                if "BaseModelOutputWithPooling" not in str(error) or "norm" not in str(error):
                    raise
                self._shared_encoder_unsupported = True
                embedding = self._encode_image_compat(path)
        classification: CategoryClassification = self._classifier.classify_embedding(embedding)
        predicted = None if classification.abstained else classification.top_categories[0].category
        return BO1VisualAnalysis(
            image_path=str(path),
            embedding=list(classification.normalized_embedding),
            category_matches=[{"category": match.category, "score": match.score} for match in classification.top_categories],
            predicted_category=predicted,
            category_provenance=AttributeProvenance.PREDICTED if predicted is not None else None,
            ambiguous=classification.ambiguous,
            abstained=classification.abstained,
            score_margin=classification.score_margin,
        )

    @staticmethod
    def _encode_image_compat(path: Path) -> list[float]:
        """Use only the shared public CLIP accessors for Transformers 5 outputs."""
        import torch
        from PIL import Image

        from ai.vision.clip_model import get_clip_model, get_clip_processor, get_device

        with Image.open(path) as image:
            inputs = get_clip_processor()(images=image.convert("RGB"), return_tensors="pt")
        device = get_device()
        inputs = {name: value.to(device) for name, value in inputs.items()}
        with torch.inference_mode():
            features = get_clip_model().get_image_features(**inputs)
            if hasattr(features, "pooler_output"):
                features = features.pooler_output
            embedding = torch.nn.functional.normalize(features, p=2, dim=-1)
        vector = embedding[0].detach().cpu().tolist()
        if len(vector) != 512:
            raise ValueError(f"Unexpected CLIP image dimension: {len(vector)} (expected 512)")
        return vector
