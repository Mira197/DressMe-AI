"""Offline unit tests; real CLIP tests are explicitly enabled separately."""

from concurrent.futures import ThreadPoolExecutor
import json
from math import isclose
from types import SimpleNamespace

import pytest
from pydantic import ValidationError

from ai.bo1_aya import bo1_aya_clip_runtime as runtime_module
from ai.bo1_aya.bo1_aya_clip_runtime import BO1ClipRuntime, projected_unit_rows
from ai.bo1_aya.bo1_aya_fashion_universe import BO1FashionUniverse, CONFIG_PATH
from ai.bo1_aya.bo1_aya_fashion_universe_contracts import FashionCornerPrediction, FashionUniverseResult


def vector(first=1.0, second=0.0):
    return (first, second, *([0.0] * 510))


class FakeRuntime:
    """Synthetic scores only; this is not evidence of real image accuracy."""
    def __init__(self):
        self.text_calls = 0
        self.prompts = None

    def encode_text(self, prompts):
        self.text_calls += 1
        self.prompts = prompts
        # First corner mean .5; second .6: mean, not max, must win.
        return (vector(), vector(0, 1), vector(.6, .8), vector(.6, .8), *([vector(-1)] * 26))

    def encode_images(self, paths):
        return tuple(vector() for _ in paths)


def test_exact_exported_prompts_and_cached_texts():
    fake = FakeRuntime()
    classifier = BO1FashionUniverse(fake)
    config = json.loads(CONFIG_PATH.read_text(encoding="utf-8"))
    expected = tuple(p for corners in config["universes_and_corners"].values() for pair in corners.values() for p in pair)
    classifier.classify_embedding(vector())
    classifier.classify_embedding(vector())
    assert fake.prompts == expected
    assert len(expected) == 30 and len(classifier.corners) == 15
    assert fake.text_calls == 1
    assert classifier.review_margin == .025


def test_top_two_use_mean_of_individual_cosines_not_max_or_mean_prompt_vector():
    result = BO1FashionUniverse(FakeRuntime()).classify_embedding(vector(4))
    assert result.prediction.corner == "Denim & Bottoms"
    assert result.prediction.score == pytest.approx(.6)
    assert result.second_prediction.corner == "Knit & Tops"
    assert result.second_prediction.score == pytest.approx(.5)
    assert result.score_margin == pytest.approx(.1)
    assert result.verification_status == "predicted_unverified"
    assert result.provenance == "predicted"
    assert result.requires_human_validation is False


def test_ties_are_ambiguous_and_require_human_review():
    fake = FakeRuntime()
    fake.encode_text = lambda prompts: (vector(),) * 30
    result = BO1FashionUniverse(fake).classify_embedding(vector())
    assert result.score_margin == 0
    assert result.ambiguous and result.requires_human_validation
    assert result.verification_status == "review_required"
    assert result.prediction.corner == "Knit & Tops"
    assert result.second_prediction.corner == "Denim & Bottoms"


@pytest.mark.parametrize("margin,ambiguous", [(0.024, True), (0.025, False), (0.026, False)])
def test_exported_margin_boundary(margin, ambiguous):
    result = BO1FashionUniverse(FakeRuntime()).classify_embedding(vector())
    data = result.model_dump()
    data.update(prediction={"universe": "Wardrobe Studio", "corner": "Knit & Tops", "score": margin},
                second_prediction={"universe": "Vanity Lounge", "corner": "Perfume Bar", "score": 0},
                score_margin=margin, ambiguous=ambiguous, requires_human_validation=ambiguous,
                verification_status="review_required" if ambiguous else "predicted_unverified")
    assert FashionUniverseResult.model_validate(data).ambiguous == ambiguous


@pytest.mark.parametrize("bad", [[], [1.0] * 768, [0.0] * 512, [float("nan")] * 512, [float("inf")] * 512])
def test_invalid_image_embedding_rejected(bad):
    with pytest.raises(ValueError):
        BO1FashionUniverse(FakeRuntime()).classify_embedding(bad)


def test_multiple_images_preserve_order_and_config_version():
    classifier = BO1FashionUniverse(FakeRuntime())
    results = classifier.classify_images(["synthetic-shirt.png", "synthetic-perfume.png"])
    assert [r.image_path for r in results] == ["synthetic-shirt.png", "synthetic-perfume.png"]
    assert results[0].config_version == results[1].config_version
    with pytest.raises(ValueError):
        classifier.classify_images([])


def test_strict_public_contracts_never_accept_approval_or_wrong_universe():
    with pytest.raises(ValidationError):
        FashionCornerPrediction(universe="Wardrobe Studio", corner="Perfume Bar", score=.3)
    data = BO1FashionUniverse(FakeRuntime()).classify_embedding(vector()).model_dump()
    for change in ({"verification_status": "confirmed"}, {"score_margin": .8}, {"user_id": "not-allowed"}):
        with pytest.raises(ValidationError):
            FashionUniverseResult.model_validate({**data, **change})


def test_feature_extraction_supports_tensor_and_projected_transformers5_output():
    import torch
    tensor = torch.tensor([vector(3, 4)])
    assert projected_unit_rows(tensor, 1) == projected_unit_rows(SimpleNamespace(pooler_output=tensor), 1)
    row = projected_unit_rows(tensor, 1)[0]
    assert isclose(sum(x*x for x in row), 1, abs_tol=1e-6)


@pytest.mark.parametrize("kind", ["raw768", "zero", "nan", "wrong_rows", "unknown"])
def test_feature_extraction_rejects_invalid_outputs(kind):
    import torch
    outputs = {"raw768": torch.ones(1, 768), "zero": torch.zeros(1, 512),
               "nan": torch.full((1, 512), float("nan")), "wrong_rows": torch.ones(2, 512), "unknown": object()}
    with pytest.raises((ValueError, TypeError)):
        projected_unit_rows(outputs[kind], 1)


def test_runtime_lazy_loads_once_even_concurrently_and_only_from_local_files(monkeypatch):
    from transformers import CLIPModel, CLIPProcessor
    calls = []
    class Model:
        config = SimpleNamespace(projection_dim=512)
        def to(self, device):
            assert device == "cpu"
            return self
        def eval(self):
            calls.append("eval")
    def load_model(path, **kwargs):
        assert path == str(runtime_module.BO1_MODEL_PATH)
        assert kwargs == {"local_files_only": True, "use_safetensors": True}
        calls.append("model")
        return Model()
    def load_processor(path, **kwargs):
        assert kwargs == {"local_files_only": True}
        calls.append("processor")
        return object()
    monkeypatch.setattr(CLIPModel, "from_pretrained", load_model)
    monkeypatch.setattr(CLIPProcessor, "from_pretrained", load_processor)
    runtime = BO1ClipRuntime()
    assert calls == []
    with ThreadPoolExecutor(max_workers=4) as pool:
        pairs = list(pool.map(lambda _: runtime._load(), range(8)))
    assert calls == ["processor", "model", "eval"]
    assert all(pair[0] is pairs[0][0] for pair in pairs)
    assert runtime_module.get_bo1_clip_runtime() is runtime_module.get_bo1_clip_runtime()


def test_incomplete_export_fails_before_any_model_load(monkeypatch, tmp_path):
    monkeypatch.setattr(runtime_module, "BO1_MODEL_PATH", tmp_path)
    with pytest.raises(FileNotFoundError, match="no download"):
        BO1ClipRuntime()._load()


def test_missing_image_fails_before_model_load():
    runtime = BO1ClipRuntime()
    with pytest.raises(FileNotFoundError):
        runtime.encode_images(["bo1_aya_no_such_image.png"])
    assert runtime._model is None
