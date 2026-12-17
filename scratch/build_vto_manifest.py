import json
from pathlib import Path

comparison = json.load(open("scratch/phase2e_comparison_results.json", encoding="utf-8"))

vto_items = []

for item in comparison:
    gid = item["garment_id"]
    cat = item["category"]
    is_model = item["has_human_model"]
    
    # Preprocessing recommendations based on CatVTON and IDM-VTON architecture specifications
    if cat in ["tops", "outerwear"]:
        vto_target = "upper_body"
        if not is_model:
            catvton_note = "Direct feed: Resize 900x1200 to 768x1024 with white padding. Clean packshot on white requires zero pre-segmentation."
            idmvton_note = "Direct feed: Pad/center on 768x1024 canvas with pure #FFFFFF background. Excellent candidate for SDXL cross-attention."
        else:
            catvton_note = "Model-worn: CatVTON can process model-worn reference, but applying SCHP Upper-clothes cutout removes donor model skin/hair contamination."
            idmvton_note = "Mandatory preprocessing: Run SCHP semantic parser to isolate Upper-clothes (class 4). Mask model head/arms; composite on white canvas before inpainting."
    elif cat == "bottoms":
        vto_target = "lower_body"
        if not is_model:
            catvton_note = "Direct feed for full-body / lower-body CatVTON: Pad to 768x1024 on white canvas."
            idmvton_note = "IDM-VTON is primarily tuned for upper-body; lower-body requires custom agnostic mask targeting pants/legs region."
        else:
            catvton_note = "Legs present: Apply SCHP Pants (class 6) mask to isolate jeggings/trousers from donor legs before warping."
            idmvton_note = "Requires lower-body segmentation mask; remove donor ankles/shoes before VTO pipeline."
    else:  # footwear, accessories
        vto_target = "accessory / footwear (not supported by standard 2D VTON)"
        catvton_note = "Standard 2D diffusion VTON (CatVTON/IDM-VTON) does NOT support footwear/bags directly. Keep for editorial collage only."
        idmvton_note = "Unsupported by apparel inpainting models. Use 2D editorial collage layer rather than diffusion try-on."

    vto_entry = {
        "garment_id": gid,
        "name": item["name"],
        "category": cat,
        "article_type": item["article_type"],
        "is_model_worn": is_model,
        "vto_target_region": vto_target,
        "is_vto_candidate": cat in ["tops", "outerwear", "bottoms"],
        "images": {
            "current_cloudinary_url": item["cloudinary_url"],
            "current_thumbnail_path": item["original_thumbnail"]["path"],
            "current_thumbnail_resolution": item["original_thumbnail"]["resolution"],
            "realesrgan_x4_path": item["realesrgan_x4"]["path"],
            "realesrgan_x4_resolution": item["realesrgan_x4"]["resolution"],
            "original_hires_path": item["original_hires"]["path"],
            "original_hires_resolution": item["original_hires"]["resolution"]
        },
        "preprocessing_notes": {
            "catvton": catvton_note,
            "idmvton": idmvton_note,
            "quality_tier_comparison_plan": "Test identical target person pose across 3 quality levels: (1) 60x80 upscaled naively, (2) Real-ESRGAN 240x320 upscaled, (3) True 900x1200 downscaled to native model resolution (768x1024)."
        }
    }
    vto_items.append(vto_entry)

vto_manifest = {
    "manifest_version": "1.0",
    "phase": "Phase 2E — High-Resolution Evaluation",
    "total_garments": len(vto_items),
    "vto_eligible_apparel_garments": sum(1 for x in vto_items if x["is_vto_candidate"]),
    "model_worn_garments": sum(1 for x in vto_items if x["is_model_worn"]),
    "packshot_garments": sum(1 for x in vto_items if not x["is_model_worn"]),
    "intended_models": ["CatVTON (Diffusion / Cross-Attention, 768x1024)", "IDM-VTON (Diffusion / SDXL backbone, 768x1024)"],
    "garments": vto_items
}

with open("scratch/phase2e_vto_manifest.json", "w", encoding="utf-8") as f:
    json.dump(vto_manifest, f, indent=2)

print(f"VTO Evaluation Manifest compiled with {len(vto_items)} garments ({vto_manifest['vto_eligible_apparel_garments']} VTO eligible apparel items)!")
print("Saved to scratch/phase2e_vto_manifest.json")
