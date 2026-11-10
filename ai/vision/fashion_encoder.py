"""FashionCLIP image/text embeddings in a single shared vector space."""
from threading import RLock
from pathlib import Path

import numpy as np
from PIL import Image, ImageOps

MODEL_ID = "patrickjohncyh/fashion-clip"
MODEL_REVISION = "7e3ba62ce16b379a1ab479346b66f192e76f51b7"
DIMENSION = 512


def normalized(vector):
    vector = np.asarray(vector, dtype=np.float32)
    norm = np.linalg.norm(vector, axis=-1, keepdims=True)
    if not np.isfinite(vector).all() or np.any(norm < 1e-8):
        raise ValueError("Invalid embedding.")
    return vector / norm


class FashionEncoder:
    def __init__(self):
        import torch
        from transformers import CLIPModel, CLIPProcessor
        self.torch = torch
        self.lock = RLock()
        self.device = "cuda" if torch.cuda.is_available() else "cpu"
        cache = Path(__file__).resolve().parents[2] / "models" / "fashionclip" / MODEL_REVISION
        source = str(cache) if (cache / "model.safetensors").is_file() else MODEL_ID
        options = {"local_files_only": True} if source != MODEL_ID else {"revision": MODEL_REVISION}
        self.processor = CLIPProcessor.from_pretrained(source, **options)
        self.model = CLIPModel.from_pretrained(source, **options).to(self.device).eval()

    def images(self, images):
        prepared = [ImageOps.exif_transpose(image).convert("RGB") for image in images]
        with self.lock, self.torch.inference_mode():
            inputs = self.processor(images=prepared, return_tensors="pt").to(self.device)
            vectors = self.model.get_image_features(**inputs).cpu().numpy()
        return normalized(vectors)

    def text(self, text):
        return self.texts([text])[0]

    def texts(self, texts):
        with self.lock, self.torch.inference_mode():
            inputs = self.processor(text=texts, truncation=True, padding=True,
                                    max_length=self.model.config.text_config.max_position_embeddings,
                                    return_tensors="pt").to(self.device)
            vector = self.model.get_text_features(**inputs).cpu().numpy()
        return normalized(vector)

    def query(self, text="", image=None, image_weight=0.7):
        if not text.strip() and image is None:
            raise ValueError("Add a description or an image.")
        image_vector = self.images([image])[0] if image is not None else None
        text_vector = self.text(text.strip()) if text.strip() else None
        if image_vector is None:
            return text_vector
        if text_vector is None:
            return image_vector
        return normalized(image_weight * image_vector + (1 - image_weight) * text_vector)


_encoder = None
_load_lock = RLock()


def get_fashion_encoder():
    global _encoder
    with _load_lock:
        if _encoder is None:
            _encoder = FashionEncoder()
        return _encoder
