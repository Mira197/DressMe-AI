"""Read-only, offline comparison against the currently cached shared CLIP ID.

This never imports or replaces the shared model singleton and never opens stores.
"""

from __future__ import annotations

from pathlib import Path
from typing import Any

from ai.bo1_aya.bo1_aya_clip_runtime import get_bo1_clip_runtime, projected_unit_rows


def compare_cached_clip(image_path: str | Path) -> dict[str, Any]:
    """Compare all parameter tensors, processing and features on the same input.

    The cached main snapshot represents the shared loader's configured ID, not
    proof of which revision another already-running process has in memory.
    """
    import torch
    from huggingface_hub import try_to_load_from_cache
    from PIL import Image
    from transformers import CLIPModel, CLIPProcessor
    from ai.bo1_aya.bo1_aya_visual_analyzer import BO1VisualAnalyzer

    path = Path(image_path)
    BO1VisualAnalyzer._validate_image(path)
    cached = try_to_load_from_cache("openai/clip-vit-base-patch32", "config.json")
    if not isinstance(cached, str):
        return {"status": "not_compared", "reason": "Current CLIP snapshot is not locally cached"}
    snapshot = Path(cached).parent
    runtime = get_bo1_clip_runtime()
    local_model, local_processor = runtime._load()
    current_processor = CLIPProcessor.from_pretrained(str(snapshot), local_files_only=True)
    current_model = CLIPModel.from_pretrained(str(snapshot), local_files_only=True).to("cpu").eval()
    preprocessing_keys = (
        "do_resize", "size", "resample", "do_center_crop", "crop_size",
        "do_rescale", "rescale_factor", "do_normalize", "image_mean", "image_std", "do_convert_rgb",
    )
    local_processing = {key: getattr(local_processor.image_processor, key, None) for key in preprocessing_keys}
    current_processing = {key: getattr(current_processor.image_processor, key, None) for key in preprocessing_keys}
    local_parameters = local_model.state_dict()
    current_parameters = current_model.state_dict()
    same_keys = local_parameters.keys() == current_parameters.keys()
    differing = [key for key in local_parameters if key not in current_parameters
                 or not torch.equal(local_parameters[key], current_parameters[key])]
    prompts = ["a product photo of a jacket", "a product photo of a perfume bottle"]
    with Image.open(path) as source:
        with source.convert("RGB") as image:
            local_inputs = local_processor(images=image, text=prompts, padding=True, truncation=True, return_tensors="pt")
            current_inputs = current_processor(images=image, text=prompts, padding=True, truncation=True, return_tensors="pt")
    tokenization_equal = all(torch.equal(local_inputs[key], current_inputs[key]) for key in ("input_ids", "attention_mask"))
    pixel_shape_equal = local_inputs["pixel_values"].shape == current_inputs["pixel_values"].shape
    pixel_delta = float((local_inputs["pixel_values"] - current_inputs["pixel_values"]).abs().max()) if pixel_shape_equal else None
    with torch.inference_mode():
        local_image = projected_unit_rows(local_model.get_image_features(pixel_values=local_inputs["pixel_values"]), 1)[0]
        current_image = projected_unit_rows(current_model.get_image_features(pixel_values=current_inputs["pixel_values"]), 1)[0]
        local_text = projected_unit_rows(local_model.get_text_features(input_ids=local_inputs["input_ids"], attention_mask=local_inputs["attention_mask"]), len(prompts))
        current_text = projected_unit_rows(current_model.get_text_features(input_ids=current_inputs["input_ids"], attention_mask=current_inputs["attention_mask"]), len(prompts))
    image_delta = max(abs(a - b) for a, b in zip(local_image, current_image))
    text_delta = max(abs(a - b) for left, right in zip(local_text, current_text) for a, b in zip(left, right))
    return {
        "status": "compared", "cached_revision": snapshot.name,
        "parameter_tensor_count": len(local_parameters),
        "parameters_exactly_equal": same_keys and not differing,
        "differing_parameter_count": len(differing),
        "preprocessing_settings_equal": local_processing == current_processing,
        "image_preprocessing_exactly_equal": pixel_shape_equal and pixel_delta == 0,
        "max_pixel_difference": pixel_delta, "tokenization_equal": tokenization_equal,
        "max_image_embedding_difference": image_delta,
        "image_embedding_cosine": max(-1.0, min(1.0, sum(a * b for a, b in zip(local_image, current_image)))),
        "max_text_embedding_difference": text_delta,
        "compatible_on_checked_inputs": same_keys and not differing and tokenization_equal
        and local_processing == current_processing and pixel_delta == 0 and image_delta <= 1e-5 and text_delta <= 1e-5,
        "scope": "One image and two text prompts; not an authorization to index or migrate.",
    }


def main() -> None:
    import argparse
    import json

    parser = argparse.ArgumentParser(description="Comparaison CLIP BO1 hors ligne, sans écriture")
    parser.add_argument("image", type=Path)
    args = parser.parse_args()
    print(json.dumps(compare_cached_clip(args.image), indent=2))


if __name__ == "__main__":
    main()
