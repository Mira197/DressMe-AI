"""Real local weights, opt-in only. Never contacts Groq, SQLite or Qdrant."""

import json
import os
from pathlib import Path

import pytest

from ai.bo1_aya.bo1_aya_clip_runtime import get_bo1_clip_runtime
from ai.bo1_aya.bo1_aya_fashion_universe import BO1FashionUniverse


pytestmark = pytest.mark.skipif(
    os.environ.get("BO1_RUN_FASHION_UNIVERSE_INTEGRATION") != "1",
    reason="Set BO1_RUN_FASHION_UNIVERSE_INTEGRATION=1 for real local CLIP tests",
)
REFERENCE = Path(__file__).resolve().parent / ".cache" / "bo1_aya_demo" / "bo1_aya_images" / "bo1_aya_veste_noire.png"


@pytest.fixture(scope="module")
def classifier():
    return BO1FashionUniverse()


def test_real_local_projected_embeddings_512d_and_singleton(classifier, tmp_path):
    from PIL import Image
    path = tmp_path / "bo1_aya_synthetic_smoke.png"
    Image.new("RGB", (100, 120), (30, 60, 110)).save(path)
    runtime = get_bo1_clip_runtime()
    image_vectors = runtime.encode_images([path, path])
    text_vectors = runtime.encode_text(classifier.prompts)
    assert len(image_vectors) == 2 and len(text_vectors) == 30
    for row in (*image_vectors, *text_vectors):
        assert len(row) == 512
        assert sum(v*v for v in row) == pytest.approx(1, abs=1e-5)
    model, processor = runtime._load()
    assert runtime._load() == (model, processor)
    assert not model.training
    assert next(model.parameters()).device.type == "cpu"


def test_real_available_reference_image_classification(classifier):
    if not REFERENCE.is_file():
        pytest.skip("BO1 demo reference photograph is absent")
    results = classifier.classify_images([REFERENCE, REFERENCE])
    assert results[0] == results[1]
    print("REAL_REFERENCE_RESULT", results[0].model_dump_json())
    # This is a reproducible observation, not a claim of dataset accuracy.
    assert results[0].provenance == "predicted"
    assert results[0].prediction.score >= results[0].second_prediction.score


def test_cached_current_clip_comparison_read_only():
    if not REFERENCE.is_file():
        pytest.skip("BO1 demo reference photograph is absent")
    from ai.bo1_aya.bo1_aya_clip_compatibility import compare_cached_clip
    result = compare_cached_clip(REFERENCE)
    if result["status"] == "not_compared":
        pytest.skip(result["reason"])
    print("REAL_COMPATIBILITY_RESULT", json.dumps(result))
    assert result["parameter_tensor_count"] > 0
    assert result["parameters_exactly_equal"], "Do not mix different CLIP weights"
    assert result["compatible_on_checked_inputs"], "Do not index until preprocessing/features are reconciled"
