"""Synthetic BO1 vision unit tests; no CLIP weights or network required."""

from __future__ import annotations

from math import isclose, sqrt
from pathlib import Path
import sys
from types import ModuleType, SimpleNamespace

import pytest
from pydantic import ValidationError

from ai.bo1_aya.bo1_aya_clip_classifier import BO1ClipClassifier
from ai.bo1_aya.bo1_aya_fashion_taxonomy import AMBIGUOUS_CATEGORY_PAIRS, FASHION_CATEGORIES, FashionCategory
from ai.bo1_aya.bo1_aya_visual_analyzer import BO1VisualAnalysis, BO1VisualAnalyzer


def _basis(index: int, scale: float = 1.0) -> tuple[float, ...]:
    values = [0.0] * 512
    values[index] = scale
    return tuple(values)


def _stub_classifier(monkeypatch: pytest.MonkeyPatch) -> BO1ClipClassifier:
    classifier = BO1ClipClassifier()
    rows = tuple(
        _basis(index) for index, category in enumerate(FASHION_CATEGORIES) for _ in category.prompts
    )
    monkeypatch.setattr(classifier, "_encode_text_prompts", lambda prompts: rows)
    return classifier


def test_taxonomy_is_unique_and_prompts_are_category_only() -> None:
    keys = [category.key for category in FASHION_CATEGORIES]
    assert len(keys) == len(set(keys)) == 15
    assert all(len(category.prompts) >= 2 for category in FASHION_CATEGORIES)
    assert all(prompt.strip() for category in FASHION_CATEGORIES for prompt in category.prompts)
    assert all(pair <= set(keys) for pair in AMBIGUOUS_CATEGORY_PAIRS)


def test_top_three_mean_cosine_and_unit_image_vector(monkeypatch: pytest.MonkeyPatch) -> None:
    classifier = _stub_classifier(monkeypatch)
    image = list(_basis(0, 2.0))
    image[1] = 1.0
    image[2] = 0.5
    result = classifier.classify_embedding(image)
    assert [match.category for match in result.top_categories] == [
        FASHION_CATEGORIES[index].key for index in (0, 1, 2)
    ]
    assert isclose(result.top_categories[0].score, 2 / sqrt(5.25))
    assert isclose(sum(value * value for value in result.normalized_embedding), 1.0)
    assert len(result.normalized_embedding) == 512
    assert not result.abstained


def test_prompt_scores_are_averaged_not_maximized(monkeypatch: pytest.MonkeyPatch) -> None:
    categories = (
        FashionCategory("first", ("a", "b")),
        FashionCategory("second", ("c",)),
        FashionCategory("third", ("d",)),
    )
    classifier = BO1ClipClassifier(categories)
    half_match = list(_basis(1, sqrt(3) / 2))
    half_match[0] = 0.5
    monkeypatch.setattr(
        classifier, "_encode_text_prompts", lambda prompts: (_basis(0), _basis(1), tuple(half_match), _basis(2))
    )
    result = classifier.classify_embedding(_basis(0))
    assert result.top_categories[0].category == "second"
    assert isclose(result.top_categories[0].score, 0.5)


def test_ambiguous_pair_and_optional_abstention(monkeypatch: pytest.MonkeyPatch) -> None:
    categories = (
        FashionCategory("jacket", ("jacket",)),
        FashionCategory("blazer", ("blazer",)),
        FashionCategory("coat", ("coat",)),
    )
    near = list(_basis(1, sqrt(1 - 0.98**2)))
    near[0] = 0.98
    rows = (_basis(0), tuple(near), _basis(1))
    classifier = BO1ClipClassifier(categories, min_top_two_margin=0.03)
    monkeypatch.setattr(classifier, "_encode_text_prompts", lambda prompts: rows)
    result = classifier.classify_embedding(_basis(0))
    assert result.ambiguous and result.abstained
    assert isclose(result.score_margin, 0.02, abs_tol=1e-12)
    uncalibrated = BO1ClipClassifier(categories)
    monkeypatch.setattr(uncalibrated, "_encode_text_prompts", lambda prompts: rows)
    assert uncalibrated.classify_embedding(_basis(0)).ambiguous
    assert not uncalibrated.classify_embedding(_basis(0)).abstained


def test_text_embeddings_are_cached_per_classifier(monkeypatch: pytest.MonkeyPatch) -> None:
    classifier = BO1ClipClassifier()
    calls = 0

    def encode(prompts: tuple[str, ...]) -> tuple[tuple[float, ...], ...]:
        nonlocal calls
        calls += 1
        return tuple(_basis(index) for index, category in enumerate(FASHION_CATEGORIES) for _ in category.prompts)

    monkeypatch.setattr(classifier, "_encode_text_prompts", encode)
    classifier.classify_embedding(_basis(0))
    classifier.classify_embedding(_basis(1))
    assert calls == 1


@pytest.mark.parametrize("vector", [[0.0] * 512, [1.0] * 511, [float("nan")] + [0.0] * 511])
def test_invalid_image_embedding_is_rejected(monkeypatch: pytest.MonkeyPatch, vector: list[float]) -> None:
    classifier = _stub_classifier(monkeypatch)
    with pytest.raises(ValueError, match="image embedding"):
        classifier.classify_embedding(vector)


def test_missing_image_is_rejected_before_optional_dependencies() -> None:
    with pytest.raises(FileNotFoundError, match="Image file not found"):
        BO1VisualAnalyzer().analyze("nonexistent-bo1-image.png")


def _install_fake_pillow(
    monkeypatch: pytest.MonkeyPatch, *, corrupt: bool = False,
    image_format: str = "PNG", image_size: tuple[int, int] = (32, 32),
) -> None:
    pil_module = ModuleType("PIL")
    image_module = ModuleType("PIL.Image")

    class UnidentifiedImageError(OSError):
        pass

    class FakeImage:
        format = image_format
        size = image_size

        def __enter__(self) -> FakeImage:
            return self

        def __exit__(self, *args: object) -> None:
            return None

        def verify(self) -> None:
            return None

    def open_image(path: Path) -> FakeImage:
        if corrupt:
            raise UnidentifiedImageError("bad image")
        return FakeImage()

    image_module.open = open_image  # type: ignore[attr-defined]
    pil_module.Image = image_module  # type: ignore[attr-defined]
    pil_module.UnidentifiedImageError = UnidentifiedImageError  # type: ignore[attr-defined]
    monkeypatch.setitem(sys.modules, "PIL", pil_module)
    monkeypatch.setitem(sys.modules, "PIL.Image", image_module)


def test_corrupt_image_is_rejected_with_decoder_mock(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    image = tmp_path / "broken.png"
    image.write_bytes(b"not an image")
    _install_fake_pillow(monkeypatch, corrupt=True)
    with pytest.raises(ValueError, match="Unreadable or corrupt image"):
        BO1VisualAnalyzer().analyze(image)


@pytest.mark.parametrize(
    ("image_format", "size", "message"),
    [
        ("GIF", (32, 32), "Unsupported image format"),
        ("PNG", (8_001, 10), "Image dimensions exceed BO1 limits"),
        ("PNG", (5_000, 5_000), "Image dimensions exceed BO1 limits"),
    ],
)
def test_image_format_and_dimension_limits(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch,
    image_format: str, size: tuple[int, int], message: str,
) -> None:
    image = tmp_path / "sample"
    image.write_bytes(b"synthetic bytes")
    _install_fake_pillow(monkeypatch, image_format=image_format, image_size=size)
    with pytest.raises(ValueError, match=message):
        BO1VisualAnalyzer().analyze(image)


def test_analyzer_returns_prediction_without_invented_identity(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    image = tmp_path / "sample.png"
    image.write_bytes(b"synthetic bytes: decoder mocked")
    _install_fake_pillow(monkeypatch)
    shared_encoder = ModuleType("ai.vision.image_encoder")
    shared_encoder.encode_image = lambda path: list(_basis(0, 2.0))  # type: ignore[attr-defined]
    monkeypatch.setitem(sys.modules, "ai.vision.image_encoder", shared_encoder)
    result = BO1VisualAnalyzer(_stub_classifier(monkeypatch)).analyze(image)
    assert isinstance(result, BO1VisualAnalysis)
    assert result.embedding_dimension == len(result.embedding) == 512
    assert isclose(sum(value * value for value in result.embedding), 1.0)
    assert result.predicted_category == "t_shirt"
    assert result.category_provenance == "predicted"
    assert len(result.category_matches) == 3
    assert "user_id" not in result.model_dump()
    assert "garment_id" not in result.model_dump()
    assert "color" not in result.model_dump()


def test_analysis_contract_rejects_unconfirmed_or_extra_fields(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    image = tmp_path / "sample.png"
    image.write_bytes(b"synthetic bytes")
    _install_fake_pillow(monkeypatch)
    shared_encoder = ModuleType("ai.vision.image_encoder")
    shared_encoder.encode_image = lambda path: list(_basis(0))  # type: ignore[attr-defined]
    monkeypatch.setitem(sys.modules, "ai.vision.image_encoder", shared_encoder)
    result = BO1VisualAnalyzer(_stub_classifier(monkeypatch)).analyze(image)
    with pytest.raises(ValidationError, match="Extra inputs are not permitted"):
        BO1VisualAnalysis.model_validate({**result.model_dump(), "user_id": "fabricated"})
    with pytest.raises(ValidationError, match="Abstained analysis cannot assert a category"):
        BO1VisualAnalysis.model_validate({**result.model_dump(), "abstained": True})


def test_shared_text_encoder_uses_public_model_processor_and_inference(monkeypatch: pytest.MonkeyPatch) -> None:
    entered = 0

    class InferenceContext:
        def __enter__(self) -> None:
            nonlocal entered
            entered += 1

        def __exit__(self, *args: object) -> None:
            return None

    fake_torch = ModuleType("torch")
    fake_torch.inference_mode = InferenceContext  # type: ignore[attr-defined]
    monkeypatch.setitem(sys.modules, "torch", fake_torch)
    shared_clip = ModuleType("ai.vision.clip_model")
    fake_tensor = SimpleNamespace(to=lambda device: object())
    fake_features = SimpleNamespace(detach=lambda: SimpleNamespace(cpu=lambda: SimpleNamespace(tolist=lambda: [list(_basis(0, 2.0))])))
    shared_clip.get_clip_processor = lambda: lambda **kwargs: {"input_ids": fake_tensor}  # type: ignore[attr-defined]
    shared_clip.get_clip_model = lambda: SimpleNamespace(get_text_features=lambda **kwargs: fake_features)  # type: ignore[attr-defined]
    shared_clip.get_device = lambda: "cpu"  # type: ignore[attr-defined]
    monkeypatch.setitem(sys.modules, "ai.vision.clip_model", shared_clip)
    vectors = BO1ClipClassifier()._encode_text_prompts(("a photo of a t-shirt",))
    assert entered == 1
    assert len(vectors[0]) == 512
    assert isclose(sum(value * value for value in vectors[0]), 1.0)


def test_text_encoder_accepts_transformers_pooled_output(monkeypatch: pytest.MonkeyPatch) -> None:
    import torch

    shared_clip = ModuleType("ai.vision.clip_model")
    shared_clip.get_clip_processor = lambda: lambda **kwargs: {"input_ids": torch.ones((1, 3), dtype=torch.long)}  # type: ignore[attr-defined]
    shared_clip.get_clip_model = lambda: SimpleNamespace(  # type: ignore[attr-defined]
        get_text_features=lambda **kwargs: SimpleNamespace(pooler_output=torch.ones((1, 512)))
    )
    shared_clip.get_device = lambda: torch.device("cpu")  # type: ignore[attr-defined]
    monkeypatch.setitem(sys.modules, "ai.vision.clip_model", shared_clip)
    vectors = BO1ClipClassifier()._encode_text_prompts(("a photo of a shirt",))
    assert len(vectors[0]) == 512
    assert isclose(sum(value * value for value in vectors[0]), 1.0)


def test_analyzer_recovers_from_shared_encoder_output_incompatibility(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch,
) -> None:
    import torch
    from PIL import Image

    image_path = tmp_path / "bo1_aya_test_image.png"
    Image.new("RGB", (16, 16), "blue").save(image_path)
    shared_encoder = ModuleType("ai.vision.image_encoder")
    calls = 0

    def incompatible_encoder(path: str) -> list[float]:
        nonlocal calls
        calls += 1
        raise AttributeError("'BaseModelOutputWithPooling' object has no attribute 'norm'")

    shared_encoder.encode_image = incompatible_encoder  # type: ignore[attr-defined]
    monkeypatch.setitem(sys.modules, "ai.vision.image_encoder", shared_encoder)
    shared_clip = ModuleType("ai.vision.clip_model")
    shared_clip.get_clip_processor = lambda: lambda **kwargs: {"pixel_values": torch.ones((1, 3, 16, 16))}  # type: ignore[attr-defined]
    shared_clip.get_clip_model = lambda: SimpleNamespace(  # type: ignore[attr-defined]
        get_image_features=lambda **kwargs: SimpleNamespace(pooler_output=torch.ones((1, 512)))
    )
    shared_clip.get_device = lambda: torch.device("cpu")  # type: ignore[attr-defined]
    monkeypatch.setitem(sys.modules, "ai.vision.clip_model", shared_clip)
    analyzer = BO1VisualAnalyzer(_stub_classifier(monkeypatch))
    first = analyzer.analyze(image_path)
    second = analyzer.analyze(image_path)
    assert calls == 1
    assert len(first.embedding) == len(second.embedding) == 512
    assert isclose(sum(value * value for value in first.embedding), 1.0)
