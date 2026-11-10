"""Image embedding generation for BO3 using the shared CLIP model."""

import torch
from PIL import Image

from ai.vision.clip_model import (
    get_clip_processor,
    get_device,
    get_clip_model,
    projected_features,
)


EXPECTED_EMBEDDING_DIMENSION = 512


def encode_image_profile(image: Image.Image) -> list[float]:
    """Return a normalized 512-dimensional embedding for a PIL image."""
    if not isinstance(image, Image.Image):
        raise TypeError("image must be a PIL.Image.Image instance")

    rgb_image = image.convert("RGB")
    processor = get_clip_processor()
    inputs = processor(images=rgb_image, return_tensors="pt")
    device = get_device()
    inputs = {name: value.to(device) for name, value in inputs.items()}

    with torch.inference_mode():
        image_features = projected_features(get_clip_model().get_image_features(**inputs), "image")
        embedding = torch.nn.functional.normalize(image_features, p=2, dim=-1)

    vector = embedding[0].detach().cpu().tolist()
    if len(vector) != EXPECTED_EMBEDDING_DIMENSION:
        raise ValueError(
            "Unexpected CLIP embedding dimension: "
            f"{len(vector)} (expected {EXPECTED_EMBEDDING_DIMENSION})"
        )

    return vector
