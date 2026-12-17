"""Classify Fashion-1K sampled images and verify categories across all datasets."""
import os
import sys
import json
from PIL import Image

sys.path.insert(0, os.path.abspath("."))
import torch
from ai.vision.clip_model import get_clip_model, get_clip_processor, get_device

METADATA_FILE = "dataset_benchmark_bo2/sample_metadata_bo2.json"
with open(METADATA_FILE, "r", encoding="utf-8") as f:
    records = json.load(f)

# Classify Fashion-1K images using local CLIP zero-shot classification
model = get_clip_model()
processor = get_clip_processor()
device = get_device()

labels = [
    "a top or tshirt or blouse",
    "bottoms or pants or jeans or skirt",
    "outerwear or jacket or coat or blazer",
    "a dress or one-piece outfit",
    "shoes or sneakers or boots or heels",
    "accessories or handbag or belt or hat or scarf"
]
label_map = {
    0: "tops",
    1: "bottoms",
    2: "outerwear",
    3: "dresses",
    4: "shoes",
    5: "accessories"
}

text_inputs = processor(text=labels, return_tensors="pt", padding=True).to(device)
with torch.no_grad():
    raw_tf = model.get_text_features(**text_inputs)
    tensor = raw_tf.pooler_output if hasattr(raw_tf, "pooler_output") else (raw_tf if isinstance(raw_tf, torch.Tensor) else raw_tf[0])
    text_features = tensor / tensor.norm(dim=-1, keepdim=True)

f1k_records = [r for r in records if r["dataset"] == "Fashion-1K"]
for r in f1k_records:
    img_path = os.path.join("dataset_benchmark_bo2", r["rel_path"])
    with Image.open(img_path) as im:
        rgb = im.convert("RGB")
    img_input = processor(images=rgb, return_tensors="pt").to(device)
    with torch.no_grad():
        raw_im = model.get_image_features(**img_input)
        im_tensor = raw_im.pooler_output if hasattr(raw_im, "pooler_output") else (raw_im if isinstance(raw_im, torch.Tensor) else raw_im[0])
        img_features = im_tensor / im_tensor.norm(dim=-1, keepdim=True)
        sim = (img_features @ text_features.T)[0]
        best_idx = sim.argmax().item()
        cat = label_map[best_idx]
        r["category"] = cat
        r["title"] = f"Fashion-1K {cat.capitalize()} ({r['filename']})"
        print(f"{r['filename']} -> {cat} (sim={sim[best_idx]:.3f})")

# Count distribution per dataset
print("\n=== Dataset Sample Counts & Categories ===")
by_dataset = {}
for r in records:
    ds = r["dataset"]
    by_dataset.setdefault(ds, []).append(r)

for ds, items in by_dataset.items():
    cats = {}
    for it in items:
        c = it.get("category", "unknown")
        cats[c] = cats.get(c, 0) + 1
    print(f"{ds}: {len(items)} items -> {cats}")

with open(METADATA_FILE, "w", encoding="utf-8") as f:
    json.dump(records, f, indent=2)

print("\nUpdated sample_metadata_bo2.json successfully.")
