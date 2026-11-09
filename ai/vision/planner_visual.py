"""Real photo/text CLIP scores. Photos and vectors are cached independently of E5."""

import hashlib
import json
import math
import os
from pathlib import Path
from threading import RLock
from urllib.parse import urlparse

from ai.vision.clip_model import MODEL_NAME

MAX_IMAGE_BYTES = 10 * 1024 * 1024
MAX_IMAGE_PIXELS = 25_000_000
_cache_lock = RLock()

OCCASION_TEXT = {
    "work": "a professional smart casual outfit for an office presentation",
    "office": "a professional smart casual outfit for an office presentation",
    "bureau": "a professional smart casual outfit for an office presentation",
    "business": "a professional smart casual outfit for an office presentation",
    "study": "a comfortable casual outfit for a university class",
    "university": "a comfortable casual outfit for a university class",
    "campus": "a comfortable casual outfit for a university class",
    "cours": "a comfortable casual outfit for a university class",
    "casual": "a comfortable everyday casual outfit",
    "walk": "a comfortable outfit with sneakers for a walking city tour",
    "walking": "a comfortable outfit with sneakers for a walking city tour",
    "outdoor": "a comfortable outfit with sneakers for an outdoor walking activity",
    "promenade": "a comfortable outfit with sneakers for a walking city tour",
    "travel": "a comfortable practical outfit for travel",
    "voyage": "a comfortable practical outfit for travel",
    "evening": "an elegant outfit for an evening dinner",
    "dinner": "an elegant outfit for an evening dinner",
    "soirée": "an elegant outfit for an evening dinner",
    "formal": "a formal elegant outfit for a special event",
    "party": "an elegant outfit for a party",
    "sport": "a comfortable sports outfit for an active day",
    "eid": "an elegant outfit for a Tunisian Eid family gathering, traditional or contemporary clothing",
    "ramadan": "a comfortable elegant outfit for a Tunisian Ramadan family evening",
    "wedding": "an elegant guest outfit for a Tunisian wedding celebration",
    "henna": "a traditional Tunisian embroidered guest outfit for a henna celebration",
    "graduation": "a smart elegant outfit for a graduation ceremony",
    "beach": "a light summer outfit with sandals for a seaside walk",
}
STYLE_TEXT = {"classique": "classic", "décontracté": "casual", "chic": "elegant",
              "minimaliste": "minimalist", "sportif": "sporty", "professionnel": "professional"}


class VisualUnavailableError(RuntimeError):
    pass


def _normalize(vector: list[float]) -> list[float]:
    norm = math.sqrt(sum(value * value for value in vector))
    if not math.isfinite(norm) or norm <= 1e-12:
        raise ValueError("Invalid CLIP vector")
    return [value / norm for value in vector]


def _validate_image(path: Path):
    from PIL import Image

    with Image.open(path) as image:
        if image.format not in {"JPEG", "PNG", "WEBP"}:
            raise ValueError("Unsupported garment image format")
        if image.width * image.height > MAX_IMAGE_PIXELS:
            raise ValueError("Garment image has too many pixels")
        image.verify()


class VisualScorer:
    def __init__(self, cache_dir: str | Path | None = None):
        self.cache_dir = Path(cache_dir or os.getenv("DRESSME_AI_CACHE", ".cache/dressme"))
        self._image_vectors: dict[str, list[float]] = {}
        self._text_vectors: dict[str, list[float]] = {}
        self.last_evidence: dict = {}

    def _image_file(self, garment: dict) -> Path:
        local = garment.get("image_path")
        if local:
            path = Path(local).resolve()
            if not path.is_file() or path.stat().st_size > MAX_IMAGE_BYTES:
                raise ValueError("Local garment image missing or too large")
            _validate_image(path)
            return path
        url = garment.get("image_url") or garment.get("image")
        if not isinstance(url, str):
            raise ValueError(f"Image missing for garment {garment.get('id')}")
        parsed = urlparse(url)
        if (parsed.scheme != "https" or parsed.hostname != "images.unsplash.com" or
                parsed.username or parsed.password or parsed.port not in {None, 443}):
            raise ValueError("Demo image URL must use https://images.unsplash.com")
        path = self.cache_dir / "images" / f"{hashlib.sha256(url.encode()).hexdigest()}.img"
        if path.is_file():
            _validate_image(path)
            return path
        import httpx

        path.parent.mkdir(parents=True, exist_ok=True)
        data = bytearray()
        with httpx.Client(timeout=30, follow_redirects=False) as client:
            with client.stream("GET", url) as response:
                response.raise_for_status()
                if response.status_code != 200:
                    raise ValueError("Image redirects are not allowed")
                if not response.headers.get("content-type", "").startswith("image/"):
                    raise ValueError("Garment URL did not return an image")
                for block in response.iter_bytes():
                    data.extend(block)
                    if len(data) > MAX_IMAGE_BYTES:
                        raise ValueError("Garment image download too large")
        temporary = path.with_suffix(".tmp")
        try:
            temporary.write_bytes(data)
            _validate_image(temporary)
            temporary.replace(path)
        finally:
            temporary.unlink(missing_ok=True)
        return path

    def _image_vector(self, garment: dict) -> list[float]:
        path = self._image_file(garment)
        digest = hashlib.sha256(path.read_bytes()).hexdigest()
        key = hashlib.sha256(f"{MODEL_NAME}:{digest}".encode()).hexdigest()
        if key in self._image_vectors:
            return self._image_vectors[key]
        vector_path = self.cache_dir / "clip-vectors" / f"{key}.json"
        vector = None
        if vector_path.is_file():
            saved = json.loads(vector_path.read_text(encoding="utf-8"))
            if saved.get("model") == MODEL_NAME and saved.get("image_sha256") == digest:
                vector = saved.get("vector")
        if not isinstance(vector, list) or len(vector) != 512:
            from ai.vision.image_encoder import encode_image

            vector = encode_image(str(path))
            vector_path.parent.mkdir(parents=True, exist_ok=True)
            vector_path.write_text(json.dumps({"model": MODEL_NAME, "image_sha256": digest,
                "dimensions": 512, "vector": vector}), encoding="utf-8")
        vector = _normalize(vector)
        self._image_vectors[key] = vector
        return vector

    @staticmethod
    def describe_event(event: dict) -> str:
        occasion = str(event.get("occasion", "casual")).lower().strip()
        description = OCCASION_TEXT.get(occasion, "an outfit for an everyday activity")
        styles = event.get("preferred_styles") or event.get("styles") or []
        translated = [STYLE_TEXT.get(style.lower(), style.lower()) for style in styles
                      if isinstance(style, str) and style.strip()]
        if translated:
            description += ", " + ", ".join(translated[:4]) + " style"
        return "A photo of " + description.removeprefix("a ")

    def score_outfits(self, garments: list[dict], outfits: list[dict], events: list[dict]) -> dict:
        if not events or not outfits:
            return {}
        try:
            with _cache_lock:
                by_id = {str(garment["id"]): garment for garment in garments}
                needed = {str(item) for outfit in outfits for item in outfit["item_ids"]}
                if not needed.issubset(by_id):
                    raise ValueError("Outfit refers to an unknown garment")
                image_vectors = {item: self._image_vector(by_id[item]) for item in sorted(needed)}
                outfit_vectors = {}
                for outfit in outfits:
                    ids = [str(item) for item in outfit["item_ids"]]
                    if not ids:
                        raise ValueError("Cannot encode an empty outfit")
                    outfit_vectors[str(outfit["id"])] = _normalize([
                        sum(image_vectors[item][index] for item in ids) / len(ids)
                        for index in range(512)
                    ])
                prompts = {str(event["id"]): self.describe_event(event) for event in events}
                missing = list(dict.fromkeys(text for text in prompts.values() if text not in self._text_vectors))
                if missing:
                    from ai.vision.text_encoder import encode_texts

                    self._text_vectors.update(zip(missing, encode_texts(missing), strict=True))
                scores = {}
                for event_id, prompt in prompts.items():
                    text_vector = self._text_vectors[prompt]
                    scores[event_id] = {outfit_id: round(max(0.0, min(100.0, 50 * (1 + sum(
                        image * text for image, text in zip(vector, text_vector, strict=True))))), 4)
                        for outfit_id, vector in outfit_vectors.items()}
                self.last_evidence = {"model": MODEL_NAME, "dimensions": 512,
                    "garments_encoded": sorted(needed), "prompts": prompts,
                    "score_transform": "50 * (1 + cosine); similarity, not probability",
                    "aggregation": "normalized mean of garment photo embeddings",
                    "limitation": "Visual similarity is not a compatibility or preference probability; verify dataset labels and illustration provenance."}
                return scores
        except Exception as exc:
            raise VisualUnavailableError(f"Analyse CLIP indisponible ({type(exc).__name__}). Vérifier le modèle et les photos.") from exc
