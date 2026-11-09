"""Lazy, normalized multilingual E5 embeddings on CPU, separate from CLIP."""

from functools import lru_cache
from threading import Lock

MODEL_NAME = "intfloat/multilingual-e5-small"
EMBEDDING_DIMENSION = 384
_load_lock = Lock()


@lru_cache(maxsize=2)
def _load_model(model_name: str):
    from sentence_transformers import SentenceTransformer

    with _load_lock:
        model = SentenceTransformer(model_name, device="cpu")
        model.max_seq_length = 512
        return model


def prefixed_text(text: str, kind: str) -> str:
    if kind not in {"query", "passage"}:
        raise ValueError("E5 kind must be query or passage")
    if not text.strip():
        raise ValueError("E5 text cannot be empty")
    return f"{kind}: {text.strip()}"


class E5Embedder:
    def __init__(self, model_name: str = MODEL_NAME):
        self.model_name = model_name

    @property
    def model(self):
        return _load_model(self.model_name)

    @property
    def tokenizer(self):
        return self.model.tokenizer

    def encode(self, texts: list[str], kind: str = "passage") -> list[list[float]]:
        if not texts:
            return []
        vectors = self.model.encode([prefixed_text(text, kind) for text in texts],
                                    normalize_embeddings=True, batch_size=16,
                                    show_progress_bar=False, convert_to_numpy=True)
        if vectors.shape[1] != EMBEDDING_DIMENSION:
            raise ValueError(f"Expected {EMBEDDING_DIMENSION} E5 dimensions, got {vectors.shape[1]}")
        return vectors.tolist()
