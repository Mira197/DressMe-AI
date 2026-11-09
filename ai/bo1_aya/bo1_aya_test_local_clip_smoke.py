"""Opt-in real local CLIP smoke test on a synthetic image, not an accuracy test."""

import os

import pytest


@pytest.mark.skipif(os.environ.get("BO1_RUN_LOCAL_CLIP_SMOKE") != "1",
                    reason="Opt in to real exported CLIP on a synthetic image")
def test_actual_export_shared_by_scanner_fashion_and_text_once(tmp_path, monkeypatch):
    import torch
    from PIL import Image
    from transformers import CLIPModel
    from ai.bo1_aya import bo1_aya_clip_runtime as local
    from ai.bo1_aya.bo1_aya_visual_analyzer import BO1VisualAnalyzer
    from ai.bo1_aya.bo1_aya_fashion_universe import BO1FashionUniverse
    from ai.bo1_aya.bo1_aya_vector_repository import encode_text_query

    torch.set_num_threads(2)
    runtime = local.BO1ClipRuntime()
    monkeypatch.setattr(local, "_DEFAULT_RUNTIME", runtime)
    calls = {"model": 0, "image": 0}
    original_load = CLIPModel.from_pretrained
    original_image = runtime.encode_images

    def load(path, **kwargs):
        calls["model"] += 1
        assert path == str(local.BO1_MODEL_PATH) and kwargs["local_files_only"] is True
        return original_load(path, **kwargs)

    def images(paths):
        calls["image"] += 1
        return original_image(paths)

    monkeypatch.setattr(CLIPModel, "from_pretrained", load)
    monkeypatch.setattr(runtime, "encode_images", images)
    path = tmp_path / "bo1_aya_synthetic_smoke.png"
    Image.new("RGB", (96, 96), (30, 50, 70)).save(path)
    analyzer = BO1VisualAnalyzer()
    fashion = BO1FashionUniverse()
    assert runtime._model is None
    result = analyzer.analyze(path)
    proposal = fashion.classify_embedding(result.embedding)
    attributes = analyzer.suggest_attributes(path, result.embedding, result.predicted_category)
    text = encode_text_query("a product photo of earrings")
    assert len(result.embedding) == len(text) == 512
    assert abs(sum(v*v for v in result.embedding)-1) < 1e-5
    assert len(result.category_matches) == 3 and len(attributes) == 6
    assert proposal.verification_status != "confirmed"
    assert calls == {"model": 1, "image": 1}
