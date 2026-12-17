"""Sampling pipeline for Fashion Benchmark BO2.
Collects ~12-15 images per accessible dataset across categories:
tops, bottoms, outerwear, shoes, accessories.
"""
import os
import json
import shutil
from PIL import Image
from huggingface_hub import hf_hub_download, HfApi
from datasets import load_dataset

OUTPUT_DIR = "dataset_benchmark_bo2"
os.makedirs(OUTPUT_DIR, exist_ok=True)

metadata_records = []

# ==========================================
# 1. BASELINE: Current BO2 Dataset
# ==========================================
print("\n>>> [1/6] Sampling Baseline BO2...")
baseline_dir = os.path.join(OUTPUT_DIR, "images_baseline_bo2")
os.makedirs(baseline_dir, exist_ok=True)

try:
    with open("scratch/phase2e_vto_manifest.json", "r", encoding="utf-8") as f:
        manifest = json.load(f)
    
    # We select 12-13 balanced items from the 13 available baseline hires items
    for item in manifest.get("garments", []):
        gid = item.get("garment_id")
        name = item.get("name")
        cat = item.get("category")
        art = item.get("article_type")
        src_path = item.get("images", {}).get("original_hires_path")
        
        if src_path and os.path.exists(src_path):
            dst_fn = f"baseline_{gid}.jpg"
            dst_path = os.path.join(baseline_dir, dst_fn)
            shutil.copy2(src_path, dst_path)
            
            with Image.open(dst_path) as im:
                w, h = im.size
                
            pres = "person" if item.get("is_model_worn", False) else "isolated product"
            
            metadata_records.append({
                "dataset": "Baseline BO2 (ashraq / Myntra)",
                "id": str(gid),
                "filename": dst_fn,
                "rel_path": f"images_baseline_bo2/{dst_fn}",
                "category": cat,
                "article_type": art,
                "title": name,
                "resolution": f"{w}x{h}",
                "width": w,
                "height": h,
                "presentation": pres,
                "sample_type": "representative",
                "is_ai_generated": False,
                "source": "Qdrant dressme_garments_bo2 / Myntra Catalog"
            })
    print(f"  Sampled {len([m for m in metadata_records if m['dataset'].startswith('Baseline')])} items for Baseline.")
except Exception as e:
    print(f"  Error sampling baseline: {e}")


# ==========================================
# 2. Fashion-1K (Humanbased-AI/Fashion-1K)
# ==========================================
print("\n>>> [2/6] Sampling Fashion-1K...")
f1k_dir = os.path.join(OUTPUT_DIR, "images_f1k_bo2")
os.makedirs(f1k_dir, exist_ok=True)

try:
    # Inspect first 40 images to categorize them accurately
    api = HfApi()
    f1k_images = [f"images/{i:04d}.jpg" for i in range(1, 35)]
    f1k_count = 0
    
    # Known category mapping based on inspecting initial images or progressive download
    # Let's download a small batch (up to 14)
    target_f1k = 14
    for img_rel in f1k_images:
        if f1k_count >= target_f1k:
            break
        try:
            local_cache = hf_hub_download(repo_id="Humanbased-AI/Fashion-1K", filename=img_rel, repo_type="dataset")
            fn = os.path.basename(img_rel)
            dst_fn = f"f1k_{fn}"
            dst_path = os.path.join(f1k_dir, dst_fn)
            shutil.copy2(local_cache, dst_path)
            
            with Image.open(dst_path) as im:
                w, h = im.size
                
            f1k_count += 1
            metadata_records.append({
                "dataset": "Fashion-1K",
                "id": fn.replace(".jpg", ""),
                "filename": dst_fn,
                "rel_path": f"images_f1k_bo2/{dst_fn}",
                "category": "pending_classification",
                "article_type": "flatlay/product",
                "title": f"Fashion-1K Item #{fn.replace('.jpg', '')}",
                "resolution": f"{w}x{h}",
                "width": w,
                "height": h,
                "presentation": "flat-lay", # Fashion-1K is explicitly flat lay & ghost mannequin without humans
                "sample_type": "representative",
                "is_ai_generated": False,
                "source": "Humanbased-AI/Fashion-1K"
            })
        except Exception as err:
            print(f"  Failed image {img_rel}: {err}")
            
    print(f"  Sampled {f1k_count} images for Fashion-1K.")
except Exception as e:
    print(f"  Error sampling Fashion-1K: {e}")


# ==========================================
# 3. ZooClaw-Fashion (srpone/zooclaw-fashion-eval)
# ==========================================
print("\n>>> [3/6] Sampling ZooClaw-Fashion...")
zooclaw_dir = os.path.join(OUTPUT_DIR, "images_zooclaw_bo2")
os.makedirs(zooclaw_dir, exist_ok=True)

try:
    ds_zoo = load_dataset("srpone/zooclaw-fashion-eval", split="corpus", streaming=True)
    
    target_cats = {
        "top": 4,
        "bottom": 3,
        "outerwear": 3,
        "bag": 2,
        "shoes": 2
    }
    cat_counts = {c: 0 for c in target_cats}
    zoo_total = 0
    
    for item in ds_zoo:
        if sum(cat_counts.values()) >= 14:
            break
            
        c_id = item.get("corpus_id")
        cat = str(item.get("category", "")).lower()
        title = item.get("title", "")
        brand = item.get("brand", "")
        demographic = item.get("demographic", "")
        
        mapped_cat = None
        if "top" in cat or "shirt" in title.lower() or "sweater" in title.lower():
            if cat_counts["top"] < target_cats["top"]:
                mapped_cat = "top"
        elif "bottom" in cat or "pant" in title.lower() or "jean" in title.lower() or "skirt" in title.lower():
            if cat_counts["bottom"] < target_cats["bottom"]:
                mapped_cat = "bottom"
        elif "outerwear" in cat or "jacket" in title.lower() or "coat" in title.lower():
            if cat_counts["outerwear"] < target_cats["outerwear"]:
                mapped_cat = "outerwear"
        elif "bag" in cat or "accessory" in cat or "tote" in title.lower():
            if cat_counts["bag"] < target_cats["bag"]:
                mapped_cat = "bag"
        elif "shoe" in cat or "sneaker" in title.lower() or "boot" in title.lower():
            if cat_counts["shoes"] < target_cats["shoes"]:
                mapped_cat = "shoes"
                
        if mapped_cat:
            img = item.get("image")
            if img:
                w, h = img.size
                dst_fn = f"zooclaw_{c_id}.jpg"
                dst_path = os.path.join(zooclaw_dir, dst_fn)
                img.convert("RGB").save(dst_path, "JPEG", quality=92)
                cat_counts[mapped_cat] += 1
                zoo_total += 1
                
                # ZooClaw e-commerce packshots are studio isolated products
                metadata_records.append({
                    "dataset": "ZooClaw-Fashion",
                    "id": str(c_id),
                    "filename": dst_fn,
                    "rel_path": f"images_zooclaw_bo2/{dst_fn}",
                    "category": mapped_cat if mapped_cat != "bag" else "accessories",
                    "article_type": title,
                    "title": f"{brand.upper()} - {title}",
                    "resolution": f"{w}x{h}",
                    "width": w,
                    "height": h,
                    "presentation": "isolated product",
                    "sample_type": "representative",
                    "is_ai_generated": False,
                    "source": f"ZooClaw / LookBench (Brand: {brand}, Demo: {demographic})"
                })
                
    print(f"  Sampled {zoo_total} images for ZooClaw across {cat_counts}.")
except Exception as e:
    print(f"  Error sampling ZooClaw: {e}")


# ==========================================
# 4. Fashion LookMatch (orianrivlin/fashion-lookmatch-dataset)
# ==========================================
print("\n>>> [4/6] Sampling Fashion LookMatch...")
lm_dir = os.path.join(OUTPUT_DIR, "images_lookmatch_bo2")
os.makedirs(lm_dir, exist_ok=True)

try:
    ds_lm = load_dataset("orianrivlin/fashion-lookmatch-dataset", split="train", streaming=True)
    
    target_lm = {
        "top": 3,
        "bottom": 3,
        "jacket": 3,
        "sneakers": 3,
        "bag": 2
    }
    counts_lm = {c: 0 for c in target_lm}
    lm_total = 0
    
    for i, item in enumerate(ds_lm):
        if sum(counts_lm.values()) >= 14:
            break
            
        cat = str(item.get("category", "")).lower()
        color = item.get("color")
        style = item.get("style_tags", [])
        caption = item.get("caption", "")
        
        target_bucket = None
        if cat in ["t_shirt", "shirt", "sweater"] and counts_lm["top"] < target_lm["top"]:
            target_bucket = "top"
        elif cat in ["pants", "jeans", "shorts", "skirt"] and counts_lm["bottom"] < target_lm["bottom"]:
            target_bucket = "bottom"
        elif cat in ["jacket", "coat", "blazer"] and counts_lm["jacket"] < target_lm["jacket"]:
            target_bucket = "jacket"
        elif cat in ["sneakers", "boots", "shoes"] and counts_lm["sneakers"] < target_lm["sneakers"]:
            target_bucket = "sneakers"
        elif cat in ["bag", "backpack", "accessory", "hat"] and counts_lm["bag"] < target_lm["bag"]:
            target_bucket = "bag"
            
        if target_bucket:
            img = item.get("image")
            if img:
                w, h = img.size
                dst_fn = f"lookmatch_{i}.jpg"
                dst_path = os.path.join(lm_dir, dst_fn)
                img.convert("RGB").save(dst_path, "JPEG", quality=92)
                counts_lm[target_bucket] += 1
                lm_total += 1
                
                cat_label = {
                    "top": "tops",
                    "bottom": "bottoms",
                    "jacket": "outerwear",
                    "sneakers": "shoes",
                    "bag": "accessories"
                }[target_bucket]
                
                metadata_records.append({
                    "dataset": "Fashion LookMatch",
                    "id": f"sdxl_{i}",
                    "filename": dst_fn,
                    "rel_path": f"images_lookmatch_bo2/{dst_fn}",
                    "category": cat_label,
                    "article_type": cat,
                    "title": caption[:70],
                    "resolution": f"{w}x{h}",
                    "width": w,
                    "height": h,
                    "presentation": "isolated product",
                    "sample_type": "representative",
                    "is_ai_generated": True,
                    "source": "SDXL Synthetic (orianrivlin/fashion-lookmatch-dataset)"
                })
                
    print(f"  Sampled {lm_total} images for Fashion LookMatch across {counts_lm}.")
except Exception as e:
    print(f"  Error sampling LookMatch: {e}")


# ==========================================
# 5. H&M Personalized Recommendations (tomytjandra/h-and-m-fashion-caption)
# ==========================================
print("\n>>> [5/6] Sampling H&M Dataset...")
hm_dir = os.path.join(OUTPUT_DIR, "images_hm_bo2")
os.makedirs(hm_dir, exist_ok=True)

try:
    ds_hm = load_dataset("tomytjandra/h-and-m-fashion-caption", split="train", streaming=True)
    
    target_hm = {
        "top": 3,
        "bottom": 3,
        "outerwear": 3,
        "shoes": 3,
        "accessories": 2
    }
    counts_hm = {c: 0 for c in target_hm}
    hm_total = 0
    
    for i, item in enumerate(ds_hm):
        if sum(counts_hm.values()) >= 14:
            break
            
        txt = str(item.get("text", "")).lower()
        bucket = None
        
        if any(w in txt for w in ["top", "shirt", "blouse", "t-shirt", "tshirt", "sweater"]) and counts_hm["top"] < target_hm["top"]:
            bucket = "top"
        elif any(w in txt for w in ["trousers", "jeans", "pants", "shorts", "skirt", "leggings"]) and counts_hm["bottom"] < target_hm["bottom"]:
            bucket = "bottom"
        elif any(w in txt for w in ["jacket", "coat", "blazer", "cardigan", "hoodie", "parka"]) and counts_hm["outerwear"] < target_hm["outerwear"]:
            bucket = "outerwear"
        elif any(w in txt for w in ["boots", "shoes", "sneakers", "sandals", "pumps", "loafers", "flats"]) and counts_hm["shoes"] < target_hm["shoes"]:
            bucket = "shoes"
        elif any(w in txt for w in ["bag", "belt", "scarf", "hat", "cap", "sunglasses", "tote"]) and counts_hm["accessories"] < target_hm["accessories"]:
            bucket = "accessories"
            
        if bucket:
            img = item.get("image")
            if img:
                w, h = img.size
                dst_fn = f"hm_{i}.jpg"
                dst_path = os.path.join(hm_dir, dst_fn)
                img.convert("RGB").save(dst_path, "JPEG", quality=92)
                counts_hm[bucket] += 1
                hm_total += 1
                
                cat_label = {
                    "top": "tops",
                    "bottom": "bottoms",
                    "outerwear": "outerwear",
                    "shoes": "shoes",
                    "accessories": "accessories"
                }[bucket]
                
                metadata_records.append({
                    "dataset": "H&M Personalized Recommendations",
                    "id": f"hm_cap_{i}",
                    "filename": dst_fn,
                    "rel_path": f"images_hm_bo2/{dst_fn}",
                    "category": cat_label,
                    "article_type": txt.split()[0:3],
                    "title": txt[:75],
                    "resolution": f"{w}x{h}",
                    "width": w,
                    "height": h,
                    "presentation": "isolated product", # H&M catalog packshot style
                    "sample_type": "representative",
                    "is_ai_generated": False,
                    "source": "H&M Fashion Dataset (Kaggle / tomytjandra)"
                })
                
    print(f"  Sampled {hm_total} images for H&M across {counts_hm}.")
except Exception as e:
    print(f"  Error sampling H&M: {e}")


# ==========================================
# 6. Garments2Look (ArtmeScienceLab/Garments2Look)
# ==========================================
print("\n>>> [6/6] Checking Garments2Look accessibility & sample...")
g2l_dir = os.path.join(OUTPUT_DIR, "images_g2l_bo2")
os.makedirs(g2l_dir, exist_ok=True)

# Note limitation: ArtmeScienceLab/Garments2Look is a GATED repo (HTTP 401).
# We inspect if public examples exist in LoRA repo
try:
    api = HfApi()
    lora_files = api.list_repo_files("ArtmeScienceLab/Garments2Look-LoRA", repo_type="model")
    sample_ex = [f for f in lora_files if f.startswith("examples/qwen21/") and f.endswith((".png", ".jpg"))]
    g2l_count = 0
    for s_file in sample_ex[:3]:
        try:
            local_ex = hf_hub_download(repo_id="ArtmeScienceLab/Garments2Look-LoRA", filename=s_file, repo_type="model")
            fn = os.path.basename(s_file)
            dst_fn = f"g2l_{fn}"
            dst_path = os.path.join(g2l_dir, dst_fn)
            shutil.copy2(local_ex, dst_path)
            with Image.open(dst_path) as im:
                w, h = im.size
            g2l_count += 1
            metadata_records.append({
                "dataset": "Garments2Look (Mytheresa/Polyvore)",
                "id": f"g2l_demo_{fn}",
                "filename": dst_fn,
                "rel_path": f"images_g2l_bo2/{dst_fn}",
                "category": "outfit/garments",
                "article_type": "multi-reference tryon",
                "title": f"Garments2Look Official Demo ({fn})",
                "resolution": f"{w}x{h}",
                "width": w,
                "height": h,
                "presentation": "person & flat-lay",
                "sample_type": "curated",
                "is_ai_generated": False,
                "source": "ArtmeScienceLab/Garments2Look (Gated main catalog / Open Demo Sample)"
            })
        except Exception as e_sample:
            print(f"  Could not download sample {s_file}: {e_sample}")
    print(f"  Sampled {g2l_count} demo images for Garments2Look (Main repo is gated/restricted).")
except Exception as e:
    print(f"  Garments2Look access notice: {e}")

# Save full metadata
meta_out = os.path.join(OUTPUT_DIR, "sample_metadata_bo2.json")
with open(meta_out, "w", encoding="utf-8") as f:
    json.dump(metadata_records, f, indent=2)

print(f"\nSuccessfully saved {len(metadata_records)} metadata records to {meta_out}.")
