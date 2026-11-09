"""Lossless ViT checkpoint key compatibility for the local V5 export.

Transformers 5 renamed the ViT encoder modules. Tensor values and shapes are
unchanged here; strict=True remains mandatory in the original export loader.
"""
from __future__ import annotations


def vit_state_for_runtime(state: dict, expected_keys: set[str]) -> dict:
    """Rename only old ViT keys when this runtime expects the new names."""
    prefix = "image_tokenizer.model."
    if not any(key.startswith(prefix + "layers.") for key in expected_keys):
        return state
    replacements = {
        ".attention.attention.query.": ".attention.q_proj.",
        ".attention.attention.key.": ".attention.k_proj.",
        ".attention.attention.value.": ".attention.v_proj.",
        ".attention.output.dense.": ".attention.o_proj.",
        ".intermediate.dense.": ".mlp.fc1.",
        ".output.dense.": ".mlp.fc2.",
    }
    converted = {}
    for key, value in state.items():
        target = key
        if key.startswith(prefix + "encoder.layer."):
            target = key.replace(prefix + "encoder.layer.", prefix + "layers.", 1)
            for old, new in replacements.items():
                if old in target:
                    target = target.replace(old, new, 1)
                    break
        if target in converted:
            raise ValueError("Duplicate key after ViT compatibility mapping")
        converted[target] = value
    # Reject incomplete/foreign checkpoints; never discard unknown tensors.
    if set(converted) != expected_keys:
        raise ValueError("V5 checkpoint architecture does not match the local runtime")
    return converted
