"""BO1-only, offline CLIP runtime. Importing this module loads no model."""

from __future__ import annotations

from pathlib import Path
from threading import RLock
from typing import Any, Sequence


BO1_MODEL_ROOT = Path(__file__).resolve().parent / "bo1_aya_models" / "bo1_aya_clip_fashion_universe"
BO1_MODEL_PATH = BO1_MODEL_ROOT / "bo1_aya_clip_model"
EMBEDDING_DIMENSION = 512


def projected_unit_rows(output: Any, expected_rows: int) -> tuple[tuple[float, ...], ...]:
    """Accept Tensor or projected get_*_features output (Transformers 5.19).

    Do not pass raw vision_model/text_model outputs here: their pooled values
    are not necessarily projected. Never apply a second projection.
    """
    import torch

    features = output if isinstance(output, torch.Tensor) else getattr(output, "pooler_output", None)
    if not isinstance(features, torch.Tensor):
        raise TypeError("CLIP feature output must contain a projected Tensor")
    if features.ndim != 2 or tuple(features.shape) != (expected_rows, EMBEDDING_DIMENSION):
        raise ValueError("CLIP must return one projected 512D vector per input")
    features = features.detach().float()
    norms = torch.linalg.vector_norm(features, dim=-1, keepdim=True)
    if not torch.isfinite(features).all() or not torch.isfinite(norms).all() or (norms <= 0).any():
        raise ValueError("CLIP embeddings must be finite and nonzero")
    return tuple(tuple(row) for row in (features / norms).cpu().tolist())


class BO1ClipRuntime:
    """One lazy CPU model/processor pair; loading and inference are serialized.

    The default factory is process-cached. No shared CLIP accessor, network
    fallback, database, Qdrant client or environment-secret loader is used.
    """

    def __init__(self) -> None:
        self._model: Any = None
        self._processor: Any = None
        self._lock = RLock()

    def _load(self) -> tuple[Any, Any]:
        with self._lock:
            if self._model is None:
                required = ("config.json", "model.safetensors", "processor_config.json", "tokenizer.json", "tokenizer_config.json")
                if any(not (BO1_MODEL_PATH / name).is_file() for name in required):
                    raise FileNotFoundError("Incomplete BO1 local CLIP export; no download will be attempted")
                from transformers import CLIPModel, CLIPProcessor

                processor = CLIPProcessor.from_pretrained(str(BO1_MODEL_PATH), local_files_only=True)
                model = CLIPModel.from_pretrained(
                    str(BO1_MODEL_PATH), local_files_only=True, use_safetensors=True,
                )
                if model.config.projection_dim != EMBEDDING_DIMENSION:
                    raise ValueError("BO1 local CLIP projection must be 512D")
                model.to("cpu")
                model.eval()
                self._model, self._processor = model, processor
            return self._model, self._processor

    def encode_text(self, prompts: Sequence[str]) -> tuple[tuple[float, ...], ...]:
        if not prompts or any(not isinstance(prompt, str) or not prompt.strip() for prompt in prompts):
            raise ValueError("At least one nonempty CLIP prompt is required")
        import torch

        with self._lock:
            model, processor = self._load()
            inputs = processor(text=list(prompts), padding=True, truncation=True, return_tensors="pt")
            with torch.inference_mode():
                return projected_unit_rows(model.get_text_features(**inputs), len(prompts))

    def encode_images(self, paths: Sequence[str | Path]) -> tuple[tuple[float, ...], ...]:
        """Encode validated RGB images. All opened Pillow images are closed."""
        if not paths:
            raise ValueError("At least one image is required")
        from contextlib import ExitStack
        import torch
        from PIL import Image
        from ai.bo1_aya.bo1_aya_visual_analyzer import BO1VisualAnalyzer

        resolved = [Path(path) for path in paths]
        for path in resolved:
            BO1VisualAnalyzer._validate_image(path)
        with self._lock, ExitStack() as stack:
            model, processor = self._load()
            images = []
            for path in resolved:
                source = stack.enter_context(Image.open(path))
                images.append(stack.enter_context(source.convert("RGB")))
            inputs = processor(images=images, return_tensors="pt")
            with torch.inference_mode():
                return projected_unit_rows(model.get_image_features(**inputs), len(paths))


_DEFAULT_RUNTIME = BO1ClipRuntime()


def get_bo1_clip_runtime() -> BO1ClipRuntime:
    """Return the process-wide BO1 runtime; weights load only on first encoding."""
    return _DEFAULT_RUNTIME
