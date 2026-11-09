#ai/vision/clip_model.py
"""Shared CLIP model and processor."""

import os
from threading import RLock


MODEL_NAME = "openai/clip-vit-base-patch32"

_model = None
_processor = None
_load_lock = RLock()


def get_clip_model():
    """Return the shared CLIP model, loading it only on first use."""
    global _model

    with _load_lock:
        if _model is None:
            from transformers import CLIPModel

            _model = CLIPModel.from_pretrained(MODEL_NAME).to(get_device())
            _model.eval()

    return _model


def get_clip_processor():
    """Return the shared CLIP processor, loading it only on first use."""
    global _processor

    with _load_lock:
        if _processor is None:
            from transformers import CLIPProcessor

            _processor = CLIPProcessor.from_pretrained(MODEL_NAME)

    return _processor


def get_device():
    """Return the device selected for CLIP inference."""
    import torch

    return torch.device(os.getenv("DRESSME_CLIP_DEVICE", "cpu"))


def projected_features(output, kind: str):
    """Transformers 4 returns Tensor; newer versions may return ModelOutput."""
    import torch

    if isinstance(output, torch.Tensor):
        return output
    for field in (f"{kind}_embeds", "pooler_output"):
        value = getattr(output, field, None)
        if isinstance(value, torch.Tensor):
            return value
    raise TypeError(f"Unsupported CLIP {kind} output: {type(output).__name__}")
