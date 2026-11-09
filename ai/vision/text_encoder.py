"""CLIP text embeddings in the same 512-dimensional space as garment photos."""

from ai.vision.clip_model import get_clip_model, get_clip_processor, get_device, projected_features


def encode_texts(texts: list[str]) -> list[list[float]]:
    if not texts:
        return []
    import torch

    inputs = get_clip_processor()(text=texts, padding=True, truncation=True, max_length=77,
                                  return_tensors="pt")
    inputs = {name: value.to(get_device()) for name, value in inputs.items()}
    with torch.inference_mode():
        features = projected_features(get_clip_model().get_text_features(**inputs), "text")
        vectors = torch.nn.functional.normalize(features, p=2, dim=-1)
    if vectors.shape[-1] != 512:
        raise ValueError(f"Expected 512 CLIP dimensions, got {vectors.shape[-1]}")
    return vectors.detach().cpu().tolist()


def encode_text(text: str) -> list[float]:
    if not text.strip():
        raise ValueError("CLIP text cannot be empty")
    return encode_texts([text])[0]
