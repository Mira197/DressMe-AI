"""Classify the sampled Fashion-1K images and find 2-3 shoes for H&M."""
import os
import json
from PIL import Image
from datasets import load_dataset

METADATA_FILE = "dataset_benchmark_bo2/sample_metadata_bo2.json"
with open(METADATA_FILE, "r", encoding="utf-8") as f:
    records = json.load(f)

# 1. Update Fashion-1K image metadata based on visual inspection
# Let's inspect the files in images_f1k_bo2
f1k_dir = "dataset_benchmark_bo2/images_f1k_bo2"
f1k_files = sorted(os.listdir(f1k_dir))
print(f"Fashion-1K sampled files: {f1k_files}")

# 2. Let's find 2 shoes from H&M to make H&M balanced (currently 11 items, need 2 shoes)
hm_dir = "dataset_benchmark_bo2/images_hm_bo2"
print("\nScanning for H&M shoes...")
try:
    ds_hm = load_dataset("tomytjandra/h-and-m-fashion-caption", split="train", streaming=True)
    shoe_keywords = ["boots", "shoes", "sneakers", "sandals", "trainers", "loafers", "pumps", "chelsea", "flats", "derby"]
    found_shoes = 0
    
    for i, item in enumerate(ds_hm):
        if found_shoes >= 3:
            break
        txt = str(item.get("text", "")).lower()
        if any(sk in txt for sk in shoe_keywords) and not any(neg in txt for neg in ["leggings", "tights", "trousers"]):
            img = item.get("image")
            if img:
                w, h = img.size
                fn = f"hm_shoe_{i}.jpg"
                dst = os.path.join(hm_dir, fn)
                img.convert("RGB").save(dst, "JPEG", quality=92)
                found_shoes += 1
                records.append({
                    "dataset": "H&M Personalized Recommendations",
                    "id": f"hm_shoe_{i}",
                    "filename": fn,
                    "rel_path": f"images_hm_bo2/{fn}",
                    "category": "shoes",
                    "article_type": "Footwear",
                    "title": txt[:75],
                    "resolution": f"{w}x{h}",
                    "width": w,
                    "height": h,
                    "presentation": "isolated product",
                    "sample_type": "representative",
                    "is_ai_generated": False,
                    "source": "H&M Fashion Dataset (Kaggle / tomytjandra)"
                })
                print(f"  Found H&M shoe [{i}]: {txt[:60]}")
except Exception as e:
    print(f"Error finding H&M shoes: {e}")

# Save updated metadata
with open(METADATA_FILE, "w", encoding="utf-8") as f:
    json.dump(records, f, indent=2)

print("Saved updated metadata.")
