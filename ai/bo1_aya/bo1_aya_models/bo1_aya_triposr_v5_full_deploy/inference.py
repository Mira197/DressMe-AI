
import argparse
import sys
from pathlib import Path

import numpy as np
import torch
from PIL import Image
from omegaconf import OmegaConf

BASE = Path(__file__).resolve().parent
sys.path.insert(0, str(BASE / "source"))

from tsr.system import TSR


def load_model(device=None):
    device = device or (
        "cuda" if torch.cuda.is_available() else "cpu"
    )

    cfg = OmegaConf.load(BASE / "model" / "config.yaml")
    OmegaConf.resolve(cfg)

    # DINO ne necessite aucun telechargement.
    cfg.image_tokenizer.pretrained_model_name_or_path = str(
        BASE / "dino_config"
    )

    model = TSR(cfg)

    state = torch.load(
        BASE / "model" / "model.ckpt",
        map_location="cpu",
        weights_only=True
    )

    model.load_state_dict(state, strict=True)
    model = model.to(device).eval()
    model.renderer.set_chunk_size(2048)

    return model, device


def prepare_image(path):
    with Image.open(path) as im:
        rgba = np.asarray(
            im.convert("RGBA"),
            dtype=np.float32
        ) / 255.0

    # Fond gris utilise pour les tests RGBench V5
    rgb = (
        rgba[..., :3] * rgba[..., 3:4]
        + 0.5 * (1.0 - rgba[..., 3:4])
    )

    return Image.fromarray(
        np.uint8(np.clip(rgb * 255, 0, 255)),
        "RGB"
    )


def reconstruct(image_path, output_path, resolution=128):
    model, device = load_model()
    image = prepare_image(image_path)

    with torch.inference_mode():
        scene_codes = model(image, device=device)

        mesh = model.extract_mesh(
            scene_codes,
            has_vertex_color=True,
            resolution=resolution,
            threshold=25.0
        )[0]

    if len(mesh.faces) == 0:
        raise RuntimeError("Aucune surface 3D extraite")

    output_path = Path(output_path)
    output_path.parent.mkdir(
        parents=True,
        exist_ok=True
    )

    mesh.export(str(output_path))

    print("GLB genere :", output_path)
    return output_path


if __name__ == "__main__":
    parser = argparse.ArgumentParser()

    parser.add_argument(
        "--image", required=True
    )
    parser.add_argument(
        "--output", default="result.glb"
    )
    parser.add_argument(
        "--resolution",
        type=int,
        default=128
    )

    args = parser.parse_args()

    reconstruct(
        args.image,
        args.output,
        args.resolution
    )
