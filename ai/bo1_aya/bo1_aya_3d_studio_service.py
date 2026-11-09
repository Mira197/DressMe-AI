"""Real local-only TripoSR V5 inference. No fallback model or generated demo mesh."""
from __future__ import annotations

from dataclasses import asdict, dataclass
from importlib import import_module, util
from pathlib import Path
from threading import Lock
from typing import Callable
from types import SimpleNamespace
import os
import struct
import sys

from PIL import Image, ImageOps

BO1_ROOT = Path(__file__).resolve().parent
V5_DIR = BO1_ROOT / "bo1_aya_models/bo1_aya_clip_fashion_universe/bo1_aya_v5_integration"
CHECKPOINT_PATH = V5_DIR / "bo1_aya_v5_best.pt"
LOADER_PATH = V5_DIR / "bo1_aya_v5_loader.py"
FULL_EXPORT_DIR = BO1_ROOT / "bo1_aya_models/bo1_aya_triposr_v5_full_deploy"
REQUIRED = ("torch", "tsr", "rembg", "trimesh", "omegaconf", "einops", "torchmcubes", "onnxruntime")


class StudioUnavailable(RuntimeError):
    """Safe operator-facing setup error, containing no upload or secret."""


@dataclass(frozen=True)
class TripoSRV5Status:
    available: bool
    device: str
    cuda_available: bool
    weights_found: bool
    missing: tuple[str, ...]
    warnings: tuple[str, ...]
    model: str = "triposr-v5"


def validate_glb(path: Path) -> None:
    """Require a complete GLB v2 container with mesh JSON and embedded buffer."""
    import json
    size = path.stat().st_size
    if size < 28 or size > 150 * 1024 * 1024:
        raise ValueError("GLB size is invalid")
    with path.open("rb") as source:
        if struct.unpack("<4sII", source.read(12)) != (b"glTF", 2, size):
            raise ValueError("Invalid GLB header")
        length, kind = struct.unpack("<II", source.read(8))
        if kind != 0x4E4F534A or length > size - 20 or length % 4:
            raise ValueError("Invalid GLB JSON chunk")
        scene = json.loads(source.read(length))
        if not scene.get("meshes") or not scene.get("accessors"):
            raise ValueError("GLB contains no mesh")
        if any(b.get("uri") for b in scene.get("buffers", [])) or any(i.get("uri") for i in scene.get("images", [])):
            raise ValueError("External GLB resources are not allowed")
        remaining = size - source.tell()
        if remaining < 8:
            raise ValueError("GLB binary chunk missing")
        binary_length, binary_kind = struct.unpack("<II", source.read(8))
        if binary_kind != 0x004E4942 or binary_length != remaining - 8:
            raise ValueError("Invalid GLB binary chunk")


class BO1AyaTripoSRV5Service:
    """One lazy model/session per API service, serialized inference, strict V5 weights."""
    def __init__(self, *, checkpoint: Path = CHECKPOINT_PATH, loader: Path = LOADER_PATH,
                 full_export: Path | None = FULL_EXPORT_DIR) -> None:
        self.checkpoint = Path(checkpoint)
        self.loader = Path(loader)
        # Explicit legacy paths retain their original semantics. A complete export
        # is never treated as an original base checkpoint plus a second overlay.
        self.full_export = (Path(full_export).resolve() if full_export is not None
                            and checkpoint == CHECKPOINT_PATH and loader == LOADER_PATH
                            and Path(full_export).is_dir() else None)
        self.model = None
        self._session = None
        self._lock = Lock()

    def _base_dir(self) -> Path:
        configured = os.environ.get("BO1_TRIPOSR_BASE_DIR")
        if configured:
            return Path(configured).expanduser().resolve()
        default = BO1_ROOT / "bo1_aya_models/bo1_aya_triposr_base"
        if (default / "model.ckpt").is_file():
            return default
        from huggingface_hub import try_to_load_from_cache
        cached = try_to_load_from_cache("stabilityai/TripoSR", "model.ckpt")
        # Snapshot symlinks must not be resolved into the blobs directory.
        return Path(cached).parent if isinstance(cached, str) else default

    def _dino_config(self) -> Path | None:
        configured = os.environ.get("BO1_TRIPOSR_DINO_CONFIG")
        if configured:
            return Path(configured).expanduser().resolve()
        from huggingface_hub import try_to_load_from_cache
        cached = try_to_load_from_cache("facebook/dino-vitb16", "config.json")
        return Path(cached) if isinstance(cached, str) else None

    def _background_model(self) -> Path:
        return Path(os.environ.get("BO1_3D_REMBG_MODEL", str(BO1_ROOT / "bo1_aya_models/bo1_aya_u2net.onnx"))).expanduser().resolve()

    def status(self) -> TripoSRV5Status:
        missing = [f"Python: {name}" for name in REQUIRED
                   if not (name == "tsr" and self.full_export is not None
                           and (self.full_export / "source/tsr/system.py").is_file())
                   and util.find_spec(name) is None]
        cuda = False
        if util.find_spec("torch"):
            import torch
            cuda = torch.cuda.is_available()
        requested = os.environ.get("BO1_3D_DEVICE", "auto")
        device = "cuda" if requested == "cuda" or (requested == "auto" and cuda) else "cpu"
        if requested not in {"auto", "cuda", "cpu"}:
            missing.append("BO1_3D_DEVICE doit être auto, cuda ou cpu")
        if device == "cuda" and not cuda:
            missing.append("CUDA demandé mais indisponible")
        if device == "cpu" and os.environ.get("BO1_3D_ALLOW_CPU") != "1":
            missing.append("CUDA indisponible ou CPU sélectionné ; CPU expérimental activable avec BO1_3D_ALLOW_CPU=1")
        if self.full_export is not None:
            missing.extend(f"Export V5: {name}" for name in (
                "model/model.ckpt", "model/config.yaml", "dino_config/config.json",
                "source/tsr/system.py", "inference.py")
                if not (self.full_export / name).is_file())
        elif not self.checkpoint.is_file():
            missing.append("bo1_aya_v5_best.pt")
        if self.full_export is None and not self.loader.is_file():
            missing.append("bo1_aya_v5_loader.py")
        if self.full_export is None:
            base = self._base_dir()
            missing.extend(f"stabilityai/TripoSR/{name}" for name in ("config.yaml", "model.ckpt") if not (base / name).is_file())
            dino = self._dino_config()
            if dino is None or not dino.is_file():
                missing.append("facebook/dino-vitb16/config.json (configuration locale du tokenizer TripoSR)")
        if not self._background_model().is_file():
            missing.append("u2net.onnx local pour le détourage (BO1_3D_REMBG_MODEL)")
        warnings = ("CPU expérimental : forte consommation mémoire, inférence potentiellement très lente.",) if device == "cpu" else ()
        weights = self.full_export / "model/model.ckpt" if self.full_export else self.checkpoint
        return TripoSRV5Status(not missing, device, cuda, weights.is_file(), tuple(missing), warnings)

    def public_status(self) -> dict:
        status = asdict(self.status())
        if status["available"]:
            try:
                with self._lock:
                    self._load_model(status["device"])
            except Exception:
                status.update(available=False, missing=("Initialisation locale TripoSR V5 impossible : vérifiez la compatibilité du runtime et la mémoire disponible.",))
        weights = self.full_export / "model/model.ckpt" if self.full_export else self.checkpoint
        return {**status, "downloads_enabled": False, "loaded": self.model is not None,
                "checkpoint": {"label": "TripoSR V5", "filename": weights.name,
                    "resource": weights.relative_to(BO1_ROOT).as_posix() if weights.is_relative_to(BO1_ROOT) else weights.name,
                    "format": "complete_state_dict" if self.full_export else "partial_v5_overlay"}}

    def warmup_gpu(self) -> None:
        """Readiness requires actual model/session initialization on CUDA, not a file check."""
        status = self.status()
        if not status.available or status.device != "cuda":
            raise StudioUnavailable("GPU TripoSR V5 incomplet : " + " ; ".join(status.missing))
        with self._lock:
            model = self._load_model("cuda")
            if next(model.parameters()).device.type != "cuda" or self._session is None:
                raise StudioUnavailable("Le modèle et le détourage ne sont pas initialisés sur le service GPU")

    def close(self) -> None:
        with self._lock:
            self.model = None
            self._session = None

    def _load_model(self, device: str):
        if self.model is not None:
            return self.model
        import torch
        if self.full_export is not None:
            return self._load_full_export(device)
        from tsr.system import TSR
        import rembg
        spec = util.spec_from_file_location("bo1_aya_existing_v5_loader", self.loader)
        if spec is None or spec.loader is None:
            raise StudioUnavailable("Impossible de charger bo1_aya_v5_loader.py existant")
        exported = util.module_from_spec(spec)
        # Execute the existing source without writing __pycache__ into the export.
        exec(compile(self.loader.read_bytes(), str(self.loader), "exec"), exported.__dict__)
        if not callable(getattr(exported, "load_bo1_aya_v5", None)):
            raise StudioUnavailable("Le chargeur existant doit exposer load_bo1_aya_v5")
        # Bind only this private module instance. The exported file, global torch
        # and shared TSR class remain untouched; its original function does the load.
        def local_base(model_id, **kwargs):
            if model_id != "stabilityai/TripoSR":
                raise StudioUnavailable("Le chargeur V5 doit utiliser stabilityai/TripoSR")
            return TSR.from_pretrained(str(self._base_dir()), **kwargs)
        def checked_weights(path, **kwargs):
            if Path(path).resolve() != self.checkpoint.resolve():
                raise StudioUnavailable("Le chargeur a demandé un autre checkpoint V5")
            checkpoint = torch.load(path, **{**kwargs, "weights_only": True})
            if not isinstance(checkpoint, dict) or not all(isinstance(checkpoint.get(k), dict) for k in ("post_processor", "decoder")):
                raise StudioUnavailable("Checkpoint V5 incomplet : post_processor et decoder requis")
            if checkpoint.get("base_model", "stabilityai/TripoSR") != "stabilityai/TripoSR":
                raise StudioUnavailable("Le checkpoint V5 ne correspond pas au modèle de base attendu")
            return checkpoint
        exported.TSR = SimpleNamespace(from_pretrained=local_base)
        exported.torch = SimpleNamespace(load=checked_weights, cuda=torch.cuda)
        # Bind only TSR's tokenizer resolver to the local config. No HF globals,
        # CLIP configuration, exported file or process environment is changed.
        tokenizer = import_module("tsr.models.tokenizers.image")
        original = tokenizer.hf_hub_download
        dino = self._dino_config()
        def local_config(repo_id, filename, **kwargs):
            if repo_id != "facebook/dino-vitb16" or filename != "config.json" or dino is None:
                raise StudioUnavailable("Configuration tokenizer TripoSR non disponible localement")
            return str(dino)
        tokenizer.hf_hub_download = local_config
        try:
            model = exported.load_bo1_aya_v5(checkpoint_path=self.checkpoint, device=device)
        finally:
            tokenizer.hf_hub_download = original
        model.renderer.set_chunk_size(4096 if device == "cuda" else 1024)
        session = rembg.new_session("u2net_custom", model_path=str(self._background_model()), providers=["CPUExecutionProvider"])
        self.model, self._session = model, session
        return self.model

    def _load_full_export(self, device: str):
        """Use the user's complete export, strict state dict and local DINO only."""
        import torch
        source = self.full_export / "source"
        existing = sys.modules.get("tsr.system")
        if existing is not None and not Path(existing.__file__).resolve().is_relative_to(source):
            raise StudioUnavailable("Une autre architecture TSR est déjà chargée. Redémarrez BO1 avec l'export V5 local.")
        if str(source) not in sys.path:
            sys.path.insert(0, str(source))
        spec = util.spec_from_file_location("bo1_aya_complete_v5_export", self.full_export / "inference.py")
        exported = util.module_from_spec(spec)
        exec(compile((self.full_export / "inference.py").read_bytes(), str(self.full_export / "inference.py"), "exec"), exported.__dict__)
        from ai.bo1_aya.bo1_aya_triposr_compat import vit_state_for_runtime
        original_tsr = exported.TSR
        expected_keys = set()
        def construct(config):
            model = original_tsr(config)
            expected_keys.update(model.state_dict())
            return model
        def compatible_load(path, **kwargs):
            if Path(path).resolve() != (self.full_export / "model/model.ckpt").resolve():
                raise StudioUnavailable("Le chargeur a demandé un checkpoint extérieur à l'export V5")
            state = torch.load(path, **{**kwargs, "weights_only": True})
            return vit_state_for_runtime(state, expected_keys)
        # Private bindings only: do not patch torch, Transformers or model files.
        exported.TSR = construct
        exported.torch = SimpleNamespace(load=compatible_load, cuda=torch.cuda)
        # The exported load_model uses strict=True, weights_only=True, local
        # config and the full 419M-parameter state dict. Do not apply V5 twice.
        model, actual_device = exported.load_model(device=device)
        if actual_device != device:
            raise StudioUnavailable("Le chargeur V5 n'a pas respecté le périphérique demandé")
        model.renderer.set_chunk_size(4096 if device == "cuda" else 1024)
        session = self._local_background_session()
        self.model, self._session = model, session
        return model

    def _local_background_session(self):
        """Respect rembg's path sandbox without changing shared environment."""
        import onnxruntime as ort
        from rembg.sessions.u2net_custom import U2netCustomSession
        background = self._background_model()
        class BO1BackgroundSession(U2netCustomSession):
            @classmethod
            def rembg_home(cls, *args, **kwargs):
                return str(background.parent)
        options = ort.SessionOptions()
        options.intra_op_num_threads = 4
        options.inter_op_num_threads = 1
        return BO1BackgroundSession("u2net_custom", options, model_path=str(background), providers=["CPUExecutionProvider"])

    def reconstruct_3d(self, image_path: Path, output_glb_path: Path, *, progress: Callable[[str], None] = lambda stage: None) -> Path:
        status = self.status()
        if not status.available:
            raise StudioUnavailable(" ; ".join(status.missing))
        with self._lock:
            import numpy as np
            import torch
            progress("loading_model")
            model = self._load_model(status.device)
            from tsr.utils import remove_background, resize_foreground
            progress("preprocessing")
            with Image.open(image_path) as source:
                img = ImageOps.exif_transpose(source).convert("RGBA")
                img.thumbnail((1536, 1536), Image.Resampling.LANCZOS)
                progress("segmentation")
                rgba = remove_background(img, self._session)
            if rgba.convert("RGBA").getchannel("A").getbbox() is None:
                raise ValueError("Aucun premier plan détecté")
            rgba = resize_foreground(rgba, .85)
            array = np.asarray(rgba).astype(np.float32) / 255.0
            rgb = array[:, :, :3] * array[:, :, 3:4] + (1 - array[:, :, 3:4]) * .5
            conditioning = Image.fromarray((rgb * 255).astype(np.uint8))
            with torch.inference_mode():
                progress("inference")
                codes = model([conditioning], device=status.device)
                progress("extracting_mesh")
                resolution = int(os.environ.get("BO1_3D_MESH_RESOLUTION", "256"))
                if resolution not in {128, 192, 256}:
                    raise StudioUnavailable("BO1_3D_MESH_RESOLUTION doit être 128, 192 ou 256")
                meshes = model.extract_mesh(codes, has_vertex_color=True, resolution=resolution)
                if len(meshes) != 1 or not len(meshes[0].vertices) or not len(meshes[0].faces):
                    raise ValueError("Le modèle n'a produit aucun maillage")
                mesh = meshes[0]
                if not np.isfinite(mesh.vertices).all():
                    raise ValueError("Le maillage contient des coordonnées invalides")
                import trimesh
                progress("postprocessing")
                # Official TSR coordinates are Z-up. Rigid rotation only.
                mesh.apply_transform(trimesh.transformations.rotation_matrix(-np.pi / 2, [1, 0, 0]))
                progress("exporting")
                mesh.export(str(output_glb_path), file_type="glb")
                validate_glb(output_glb_path)
                reloaded = trimesh.load(str(output_glb_path), force="scene", process=False)
                if not reloaded.geometry or not any(len(g.vertices) and len(g.faces) for g in reloaded.geometry.values()):
                    raise ValueError("Le GLB exporté ne contient aucun maillage relisible")
            return output_glb_path
