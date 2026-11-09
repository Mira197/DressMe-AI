#ai/vision/image_encoder.py
"""Image embedding generation with CLIP."""

from pathlib import Path

import torch
from PIL import Image

from ai.vision.clip_model import get_clip_model, get_clip_processor, get_device, projected_features


EXPECTED_EMBEDDING_DIMENSION = 512


def encode_image(image_path: str) -> list[float]:
    """Generate a normalized 512-dimensional CLIP embedding for an image."""
    path = Path(image_path)
    if not path.is_file():
        raise FileNotFoundError(f"Image file not found: {image_path}")

    try:
        with Image.open(path) as image:
            rgb_image = image.convert("RGB")
            processor = get_clip_processor()
            model = get_clip_model()
            inputs = processor(images=rgb_image, return_tensors="pt")
    except (OSError, ValueError) as error:
        raise ValueError(f"Unable to open image '{image_path}': {error}") from error

    device = get_device()
    inputs = {name: value.to(device) for name, value in inputs.items()}

    with torch.inference_mode():
        image_features = projected_features(model.get_image_features(**inputs), "image")
        embedding = torch.nn.functional.normalize(image_features, p=2, dim=-1)

    vector = embedding[0].detach().cpu().tolist()
    if len(vector) != EXPECTED_EMBEDDING_DIMENSION:
        raise ValueError(
            "Unexpected CLIP embedding dimension: "
            f"{len(vector)} (expected {EXPECTED_EMBEDDING_DIMENSION})"
        )

    return vector
