#ai/vision/clip_model.py
"""Shared CLIP model and processor."""

import torch
from transformers import CLIPModel, CLIPProcessor


MODEL_NAME = "openai/clip-vit-base-patch32"

_device = torch.device("cuda" if torch.cuda.is_available() else "cpu")
_model = None
_processor = None


def get_clip_model() -> CLIPModel:
    """Return the shared CLIP model, loading it only on first use."""
    global _model

    if _model is None:
        _model = CLIPModel.from_pretrained(MODEL_NAME).to(_device)
        _model.eval()

    return _model


def get_clip_processor() -> CLIPProcessor:
    """Return the shared CLIP processor, loading it only on first use."""
    global _processor

    if _processor is None:
        _processor = CLIPProcessor.from_pretrained(MODEL_NAME)

    return _processor


def get_device() -> torch.device:
    """Return the device selected for CLIP inference."""
    return _device
