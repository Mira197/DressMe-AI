import os
import json
from PIL import Image

def resize_and_padding(image, size=(768, 1024)):
    w, h = image.size
    target_w, target_h = size
    if w / h < target_w / target_h:
        new_h = target_h
        new_w = w * target_h // h
    else:
        new_w = target_w
        new_h = h * target_w // w
    image_resized = image.resize((new_w, new_h), Image.Resampling.LANCZOS)
    padding = Image.new("RGB", size, (255, 255, 255))
    padding.paste(image_resized, ((target_w - new_w) // 2, (target_h - new_h) // 2))
    return padding

garments = [
    {
        "id": 2288,
        "name": "Nike Women Black T-shirt",
        "type": "Dark T-shirt (packshot)",
        "archetype": "packshot",
        "target_person": "female_model_8.png",
        "cloth_type": "upper",
        "paths": {
            "version_a_60x80": "scratch/pilot_images/original/2288.jpg",
            "version_b_realesrgan_240x320": "scratch/pilot_images/upscaled_realesrgan/2288.png",
            "version_c_hires_900x1200": "scratch/phase2e_images/original_hires/2288.jpg"
        }
    },
    {
        "id": 2049,
        "name": "ADIDAS Men's Slim Fit White T-shirt",
        "type": "White T-shirt (packshot)",
        "archetype": "packshot",
        "target_person": "male_model_5.png",
        "cloth_type": "upper",
        "paths": {
            "version_a_60x80": "scratch/pilot_images/original/2049.jpg",
            "version_b_realesrgan_240x320": "scratch/pilot_images/upscaled_realesrgan/2049.png",
            "version_c_hires_900x1200": "scratch/phase2e_images/original_hires/2049.jpg"
        }
    },
    {
        "id": 39727,
        "name": "Arrow Woman Blue Shirt",
        "type": "Blue shirt (packshot)",
        "archetype": "packshot",
        "target_person": "female_model_8.png",
        "cloth_type": "upper",
        "paths": {
            "version_a_60x80": "scratch/pilot_images/original/39727.jpg",
            "version_b_realesrgan_240x320": "scratch/pilot_images/upscaled_realesrgan/39727.png",
            "version_c_hires_900x1200": "scratch/phase2e_images/original_hires/39727.jpg"
        }
    },
    {
        "id": 20232,
        "name": "Wrangler Women Felt Blue Sweater",
        "type": "Sweater (model-worn)",
        "archetype": "model_worn",
        "target_person": "female_model_8.png",
        "cloth_type": "upper",
        "paths": {
            "version_a_60x80": "scratch/pilot_images/original/20232.jpg",
            "version_b_realesrgan_240x320": "scratch/pilot_images/upscaled_realesrgan/20232.png",
            "version_c_hires_900x1200": "scratch/phase2e_images/original_hires/20232.jpg"
        },
        "schp_cutout": "scratch/pilot_images/schp_v2_esrgan/20232_240x320_esrgan_garment.png"
    },
    {
        "id": 19342,
        "name": "UCB Women Solid Black Jacket",
        "type": "Jacket (model-worn)",
        "archetype": "model_worn",
        "target_person": "female_model_8.png",
        "cloth_type": "upper",
        "paths": {
            "version_a_60x80": "scratch/pilot_images/original/19342.jpg",
            "version_b_realesrgan_240x320": "scratch/pilot_images/upscaled_realesrgan/19342.png",
            "version_c_hires_900x1200": "scratch/phase2e_images/original_hires/19342.jpg"
        },
        "schp_cutout": "scratch/pilot_images/schp_v2_esrgan/19342_240x320_esrgan_garment.png"
    }
]

os.makedirs('scratch/vto_pilot_assets/preprocessed_inputs', exist_ok=True)

manifest_records = []

for g in garments:
    gid = g["id"]
    print(f"Processing Garment #{gid}: {g['name']}...")
    garment_entry = {
        "id": gid,
        "name": g["name"],
        "type": g["type"],
        "archetype": g["archetype"],
        "target_person_image": f"scratch/vto_pilot_assets/targets/{g['target_person']}",
        "versions": {}
    }
    
    for v_key, v_path in g["paths"].items():
        assert os.path.exists(v_path), f"Missing asset {v_path}"
        orig_img = Image.open(v_path).convert("RGB")
        w_orig, h_orig = orig_img.size
        
        # Standardize via CatVTON resize_and_padding to (768, 1024)
        padded_img = resize_and_padding(orig_img, (768, 1024))
        out_name = f"{gid}_{v_key}_padded_768x1024.jpg"
        out_path = os.path.join('scratch/vto_pilot_assets/preprocessed_inputs', out_name)
        padded_img.save(out_path, quality=95)
        
        garment_entry["versions"][v_key] = {
            "source_path": v_path,
            "source_dimensions": f"{w_orig}x{h_orig}",
            "filesize_bytes": os.path.getsize(v_path),
            "preprocessed_catvton_path": out_path,
            "preprocessed_dimensions": "768x1024"
        }
        print(f"  [{v_key}] {w_orig}x{h_orig} -> 768x1024 padded saved to {out_path}")
        
    manifest_records.append(garment_entry)

with open('scratch/vto_pilot_assets/pilot_selection_manifest.json', 'w', encoding='utf-8') as f:
    json.dump({
        "pilot_name": "DressMe BO2 - Phase 2F CatVTON Controlled Experiment Testbed",
        "description": "5 representative upper-body garments prepared across 3 quality tiers with official CatVTON preprocessing and licensed reference models.",
        "garments": manifest_records
    }, f, indent=2)

print("\nSuccessfully prepared all pilot garment assets and generated pilot_selection_manifest.json!")
