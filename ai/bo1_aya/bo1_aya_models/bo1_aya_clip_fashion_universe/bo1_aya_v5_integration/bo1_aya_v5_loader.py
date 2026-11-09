
from pathlib import Path
import torch
from tsr.system import TSR

def load_bo1_aya_v5(
    checkpoint_path=None,
    device=None
):
    if device is None:
        device = "cuda" if torch.cuda.is_available() else "cpu"

    if checkpoint_path is None:
        checkpoint_path = (
            Path(__file__).resolve().parent
            / "bo1_aya_v5_best.pt"
        )

    model = TSR.from_pretrained(
        "stabilityai/TripoSR",
        config_name="config.yaml",
        weight_name="model.ckpt"
    ).to(device).eval()

    checkpoint = torch.load(
        checkpoint_path,
        map_location="cpu",
        weights_only=True
    )

    model.post_processor.load_state_dict(
        checkpoint["post_processor"],
        strict=True
    )

    model.decoder.load_state_dict(
        checkpoint["decoder"],
        strict=True
    )

    model.renderer.set_chunk_size(4096)

    return model
