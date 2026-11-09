"""Offline compatibility tests; no generated geometry is claimed here."""
import pytest

from ai.bo1_aya.bo1_aya_triposr_compat import vit_state_for_runtime


@pytest.mark.parametrize("old,new", [
    ("attention.attention.query", "attention.q_proj"),
    ("attention.attention.key", "attention.k_proj"),
    ("attention.attention.value", "attention.v_proj"),
    ("attention.output.dense", "attention.o_proj"),
    ("intermediate.dense", "mlp.fc1"),
    ("output.dense", "mlp.fc2"),
    ("layernorm_before", "layernorm_before"),
    ("layernorm_after", "layernorm_after"),
])
def test_vit_keys_rename_without_copying_or_modifying_tensor(old, new):
    value = object()
    source = f"image_tokenizer.model.encoder.layer.0.{old}.weight"
    target = f"image_tokenizer.model.layers.0.{new}.weight"
    original = {source: value, "decoder.weight": object()}
    mapped = vit_state_for_runtime(original, {target, "decoder.weight"})
    assert mapped[target] is value
    assert source in original
    assert mapped["decoder.weight"] is original["decoder.weight"]


def test_vit_foreign_and_colliding_keys_are_rejected():
    target = "image_tokenizer.model.layers.0.attention.q_proj.weight"
    with pytest.raises(ValueError, match="architecture"):
        vit_state_for_runtime({"foreign": object()}, {target})
    with pytest.raises(ValueError, match="Duplicate"):
        vit_state_for_runtime({target: object(), "image_tokenizer.model.encoder.layer.0.attention.attention.query.weight": object()}, {target})


def test_older_transformers_checkpoint_is_unchanged():
    state = {"image_tokenizer.model.encoder.layer.0.layernorm_before.weight": object()}
    assert vit_state_for_runtime(state, set(state)) is state


def test_readiness_does_not_enable_generation_after_runtime_load_failure(monkeypatch):
    from ai.bo1_aya.bo1_aya_3d_studio_service import BO1AyaTripoSRV5Service, TripoSRV5Status
    service = BO1AyaTripoSRV5Service()
    monkeypatch.setattr(service, "status", lambda: TripoSRV5Status(True, "cpu", False, True, (), ()))
    def incompatible(device):
        raise RuntimeError("Private absolute path must not reach the HTTP response")
    monkeypatch.setattr(service, "_load_model", incompatible)
    status = service.public_status()
    assert not status["available"] and not status["loaded"]
    assert "Private" not in str(status)


def test_incomplete_full_export_is_reported_without_legacy_fallback(tmp_path):
    from ai.bo1_aya.bo1_aya_3d_studio_service import BO1AyaTripoSRV5Service
    service = BO1AyaTripoSRV5Service(full_export=tmp_path)
    status = service.status()
    assert not status.available
    assert "Export V5: model/model.ckpt" in status.missing
    assert service.model is None
