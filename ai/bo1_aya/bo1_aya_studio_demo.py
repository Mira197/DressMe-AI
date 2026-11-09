"""Explicit read-only V9-X reference asset. Never an inference fallback."""
from pathlib import Path
from hashlib import sha256
import json
import struct

from fastapi import HTTPException
from ai.bo1_aya.bo1_aya_3d_studio_service import BO1_ROOT, validate_glb

DEMO_ROOT = BO1_ROOT / "bo1_aya_models/BO1_AYA_COMPLETE_MODEL"


def demo_path() -> Path:
    path = DEMO_ROOT / "v9x_final.glb"
    if path.is_symlink() or not path.resolve().is_relative_to(DEMO_ROOT.resolve()) or not path.is_file():
        raise HTTPException(503, "Le modèle de référence V9-X FINAL est indisponible")
    try:
        validate_glb(path)
    except (OSError, ValueError):
        raise HTTPException(503, "Le GLB de référence V9-X FINAL est invalide") from None
    return path


def demo_descriptor() -> dict:
    try:
        path = demo_path()
        with path.open("rb") as source:
            source.seek(12)
            length, _ = struct.unpack("<II", source.read(8))
            tree = json.loads(source.read(length))
        primitives = [p for mesh in tree["meshes"] for p in mesh["primitives"]]
        return {"available": True, "name": "V9-X FINAL", "kind": "reference_asset",
                "model_url": "/api/bo1-aya/3d-studio/demo/model.glb",
                "uv_available": all("TEXCOORD_0" in p["attributes"] for p in primitives),
                "embedded_texture": bool(tree.get("textures")) and bool(tree.get("images"))
                    and all("bufferView" in image for image in tree["images"]),
                "generated_from_upload": False, "filename": path.name,
                "byte_length": path.stat().st_size, "sha256": sha256(path.read_bytes()).hexdigest(),
                "vertices": sum(tree["accessors"][p["attributes"]["POSITION"]]["count"] for p in primitives),
                "faces": sum(tree["accessors"][p["indices"] if "indices" in p else p["attributes"]["POSITION"]]["count"] // 3 for p in primitives),
                "vertex_colors": any("COLOR_0" in p["attributes"] for p in primitives)}
    except (HTTPException, KeyError, ValueError, OSError):
        return {"available": False, "name": "V9-X FINAL", "kind": "reference_asset",
                "model_url": None, "uv_available": False, "embedded_texture": False,
                "generated_from_upload": False}
