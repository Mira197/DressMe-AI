"""Real CLIP CPU tests. Opt in with BO1_RUN_CLIP_INTEGRATION=1.

Requires the already cached openai/clip-vit-base-patch32 weights. No dataset or
Qdrant access is needed. Run with HF_HUB_OFFLINE=1 to avoid Hub requests.
"""

from __future__ import annotations

import os
from pathlib import Path

import pytest


pytestmark = pytest.mark.skipif(
    os.environ.get("BO1_RUN_CLIP_INTEGRATION") != "1",
    reason="Set BO1_RUN_CLIP_INTEGRATION=1 for real CLIP integration tests",
)


@pytest.fixture(scope="module")
def real_clip() -> tuple[object, object, object]:
    torch = pytest.importorskip("torch")
    pytest.importorskip("transformers")
    from ai.bo1_aya.bo1_aya_clip_runtime import get_bo1_clip_runtime
    model, processor = get_bo1_clip_runtime()._load()
    device = torch.device("cpu")
    assert device.type == "cpu"
    assert not model.training
    return model, processor, device


@pytest.fixture(scope="module")
def sample_image(tmp_path_factory: pytest.TempPathFactory) -> Path:
    from PIL import Image

    path = tmp_path_factory.mktemp("bo1_aya_clip_integration") / "bo1_aya_sample.png"
    Image.new("RGB", (80, 80), (28, 55, 110)).save(path)
    return path


def test_projected_image_and_text_features_share_512d_space(
    real_clip: tuple[object, object, object], sample_image: Path,
) -> None:
    import torch
    from PIL import Image

    model, processor, device = real_clip
    with Image.open(sample_image) as image:
        inputs = processor(images=image.convert("RGB"), text=["a photo of a blue shirt"], return_tensors="pt")
    inputs = {key: value.to(device) for key, value in inputs.items()}
    with torch.inference_mode():
        image_output = model.get_image_features(pixel_values=inputs["pixel_values"])
        text_output = model.get_text_features(
            input_ids=inputs["input_ids"], attention_mask=inputs["attention_mask"]
        )
        full_output = model(**inputs)
        raw_vision = model.vision_model(pixel_values=inputs["pixel_values"]).pooler_output
        projected_vision = model.visual_projection(raw_vision)
        raw_text = model.text_model(
            input_ids=inputs["input_ids"], attention_mask=inputs["attention_mask"]
        ).pooler_output
        projected_text = model.text_projection(raw_text)

    image_features = image_output.pooler_output if hasattr(image_output, "pooler_output") else image_output
    text_features = text_output.pooler_output if hasattr(text_output, "pooler_output") else text_output
    assert raw_vision.shape[-1] == 768
    assert image_features.shape == text_features.shape == (1, 512)
    assert torch.allclose(image_features, projected_vision, atol=1e-5)
    assert torch.allclose(text_features, projected_text, atol=1e-5)
    assert torch.all(torch.isfinite(image_features)) and torch.all(torch.isfinite(text_features))
    image_unit = torch.nn.functional.normalize(image_features, dim=-1)
    text_unit = torch.nn.functional.normalize(text_features, dim=-1)
    assert torch.allclose(image_unit, full_output.image_embeds, atol=1e-5)
    assert torch.allclose(text_unit, full_output.text_embeds, atol=1e-5)
    assert torch.allclose(torch.linalg.vector_norm(image_unit, dim=-1), torch.ones(1), atol=1e-5)
    assert torch.allclose(torch.linalg.vector_norm(text_unit, dim=-1), torch.ones(1), atol=1e-5)
    cosine = torch.sum(image_unit * text_unit, dim=-1).item()
    assert -1 <= cosine <= 1
    assert abs(cosine - torch.nn.functional.cosine_similarity(image_features, text_features).item()) < 1e-6


def test_bo1_analyzer_and_classifier_use_projected_features(
    real_clip: tuple[object, object, object], sample_image: Path,
) -> None:
    import torch
    from PIL import Image

    from ai.bo1_aya.bo1_aya_clip_classifier import BO1ClipClassifier
    from ai.bo1_aya.bo1_aya_fashion_taxonomy import FASHION_CATEGORIES
    from ai.bo1_aya.bo1_aya_visual_analyzer import BO1VisualAnalyzer

    model, processor, device = real_clip
    classifier = BO1ClipClassifier()
    analysis = BO1VisualAnalyzer(classifier).analyze(sample_image)
    assert analysis.embedding_dimension == len(analysis.embedding) == 512
    image_vector = torch.tensor(analysis.embedding)
    assert torch.all(torch.isfinite(image_vector))
    assert abs(torch.linalg.vector_norm(image_vector).item() - 1.0) < 1e-5
    with Image.open(sample_image) as image:
        inputs = processor(images=image.convert("RGB"), return_tensors="pt")
    with torch.inference_mode():
        features = model.get_image_features(**{key: value.to(device) for key, value in inputs.items()})
    projected = features.pooler_output if hasattr(features, "pooler_output") else features
    expected = torch.nn.functional.normalize(projected[0].cpu(), dim=-1)
    assert torch.allclose(image_vector, expected, atol=1e-5)
    text_vectors = classifier._cached_text_embeddings()
    assert len(text_vectors) == sum(len(category.prompts) for category in FASHION_CATEGORIES)
    assert all(len(vector) == 512 for vector in text_vectors)
    assert all(torch.isfinite(torch.tensor(vector)).all() for vector in text_vectors)
    assert all(abs(torch.linalg.vector_norm(torch.tensor(vector)).item() - 1.0) < 1e-5 for vector in text_vectors)
    ranked = classifier.classify_embedding(analysis.embedding)
    expected_scores = {
        category.key: sum(
            torch.dot(image_vector, torch.tensor(text_vectors[2 * index + offset])).item()
            for offset in range(2)
        ) / 2
        for index, category in enumerate(FASHION_CATEGORIES)
    }
    expected_top = sorted(expected_scores, key=lambda key: (-expected_scores[key], key))[:3]
    assert [match.category for match in ranked.top_categories] == expected_top
    for match in ranked.top_categories:
        assert abs(match.score - expected_scores[match.category]) < 1e-5
    assert [match.category for match in ranked.top_categories] == [match.category for match in analysis.category_matches]


def test_real_clip_attribute_scores_are_cosines_not_probabilities(
    real_clip: tuple[object, object, object], sample_image: Path,
) -> None:
    from ai.bo1_aya.bo1_aya_visual_analyzer import BO1VisualAnalyzer

    analyzer = BO1VisualAnalyzer()
    analysis = analyzer.analyze(sample_image)
    suggestions = analyzer.suggest_attributes(sample_image, analysis.embedding, analysis.predicted_category)
    assert set(suggestions) == {"color", "style", "season", "pattern", "sleeve_length", "closure"}
    for suggestion in suggestions.values():
        assert suggestion.method in {"clip_cosine", "clip_cosine_and_foreground", "not_applicable"}
        assert all(-1 <= match.score <= 1 for match in suggestion.matches)
        if suggestion.predicted is not None:
            assert suggestion.predicted == suggestion.matches[0].value
