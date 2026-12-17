"""
Phase 2D — SCHP re-run on Real-ESRGAN upscaled images (240x320)
Investigates whether better input resolution improves SCHP parsing results
"""
import sys, os
os.environ["PYTHONIOENCODING"] = "utf-8"

import torch
import numpy as np
from PIL import Image
from pathlib import Path
import json

LABEL_NAMES = {
    0: "Background", 1: "Hat", 2: "Hair", 3: "Sunglasses",
    4: "Upper-clothes", 5: "Skirt", 6: "Pants", 7: "Dress",
    8: "Belt", 9: "Left shoe", 10: "Right shoe", 11: "Face",
    12: "Left leg", 13: "Right leg", 14: "Left arm", 15: "Right arm",
    16: "Bag", 17: "Scarf"
}
GARMENT_IDS = {4, 5, 6, 7, 8, 9, 10, 16, 17}

TEST_CASES = [
    {"id": 21173, "name": "s.Oliver Grey Shirt (model)"},
    {"id": 19342, "name": "UCB Black Jacket (model)"},
    {"id": 20232, "name": "Wrangler Blue Sweater (model)"},
    {"id": 2049,  "name": "ADIDAS White T-shirt"},
]

ESRGAN_DIR = Path("scratch/pilot_images/upscaled_realesrgan")
ORIG_DIR   = Path("scratch/pilot_images/original")
OUT_DIR    = Path("scratch/pilot_images/schp_v2_esrgan")
OUT_DIR.mkdir(parents=True, exist_ok=True)

print("Loading SCHP-ATR model (cached from previous run)...")
from transformers import AutoImageProcessor, AutoModelForSemanticSegmentation
processor = AutoImageProcessor.from_pretrained("pirocheto/schp-atr-18", trust_remote_code=True)
model = AutoModelForSemanticSegmentation.from_pretrained("pirocheto/schp-atr-18", trust_remote_code=True)
model.eval()
print("Model ready\n")

results = []

for case in TEST_CASES:
    gid  = case["id"]
    name = case["name"]

    esrgan_path = ESRGAN_DIR / f"{gid}.png"
    orig_path   = ORIG_DIR   / f"{gid}.jpg"

    if not esrgan_path.exists():
        print(f"[{gid}] ESRGAN image not found, using original")
        img_path = orig_path
    else:
        img_path = esrgan_path

    img = Image.open(img_path).convert("RGB")
    w, h = img.size
    print(f"[{gid}] {name}")
    print(f"     Input: {img_path.name} ({w}x{h})")

    # Additionally test at 512x512 (SCHP was typically trained at 512x512)
    img_512 = img.resize((512, 512), Image.LANCZOS)

    row = {"id": gid, "name": name, "input_size": f"{w}x{h}"}

    for label, test_img in [("240x320_esrgan", img), ("512x512_stretch", img_512)]:
        inputs = processor(images=test_img, return_tensors="pt")
        with torch.no_grad():
            outputs = model(**inputs)

        logits = outputs.logits
        pred = logits.argmax(dim=1)[0].detach().cpu().numpy()
        mask_h, mask_w = pred.shape

        # Resize mask to match image
        mask_img = Image.fromarray(pred.astype(np.uint8))
        mask_img = mask_img.resize(test_img.size, Image.NEAREST)
        pred_r = np.array(mask_img)

        unique, counts = np.unique(pred_r, return_counts=True)
        total = pred_r.size
        class_dist = {int(u): round(float(c)/total*100, 1) for u, c in zip(unique, counts)}

        garment_labels = [int(u) for u in unique if u in GARMENT_IDS]
        garment_pct = sum(class_dist.get(l, 0) for l in garment_labels)

        print(f"     [{label}] Raw pred size: {mask_w}x{mask_h}")
        print(f"     [{label}] Classes found:")
        for u, c in sorted(class_dist.items(), key=lambda x: -x[1])[:5]:
            marker = "[GARMENT]" if u in GARMENT_IDS else "[body]" if u != 0 else ""
            print(f"       {u}: {LABEL_NAMES.get(u,'?'):15s} = {c}% {marker}")
        print(f"     [{label}] Total garment coverage: {garment_pct}%")

        # Save garment-only output
        garment_mask = np.isin(pred_r, list(GARMENT_IDS)).astype(np.uint8) * 255
        arr = np.array(test_img)
        rgba = np.dstack([arr, garment_mask])
        cutout = Image.fromarray(rgba.astype(np.uint8), mode="RGBA")
        out_path = OUT_DIR / f"{gid}_{label}_garment.png"
        cutout.save(out_path)

        row[label] = {
            "garment_labels": [LABEL_NAMES[l] for l in garment_labels],
            "garment_pct": garment_pct,
            "class_distribution": {LABEL_NAMES.get(k, str(k)): v for k, v in class_dist.items()},
            "output": str(out_path)
        }

    results.append(row)
    print()

# Save
out_json = Path("scratch/schp_v2_results.json")
with open(out_json, "w", encoding="utf-8") as f:
    json.dump(results, f, indent=2, ensure_ascii=False)
print(f"Results saved to {out_json}")

# Summary
print("\n=== SUMMARY ===")
for r in results:
    print(f"[{r['id']}] {r['name']}")
    for variant in ["240x320_esrgan", "512x512_stretch"]:
        d = r.get(variant, {})
        pct = d.get("garment_pct", 0)
        labels = d.get("garment_labels", [])
        status = "GOOD" if pct > 10 else "PARTIAL" if pct > 2 else "FAILED"
        print(f"  {variant}: {status} ({pct}% garment) | labels={labels}")
