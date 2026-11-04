"""
Phase 2D — Task 2/3: Garment-Only Segmentation using SCHP (Self-Correction Human Parsing)
Uses: pirocheto/schp-atr-18 via HuggingFace Transformers
ATR Dataset: 18-class label set for fashion/clothing segmentation

ATR label map:
  0: Background
  1: Hat
  2: Hair
  3: Sunglasses
  4: Upper-clothes   <-- TARGET
  5: Skirt           <-- TARGET
  6: Pants           <-- TARGET
  7: Dress           <-- TARGET
  8: Belt            <-- TARGET
  9: Left shoe       <-- TARGET
 10: Right shoe      <-- TARGET
 11: Face (skin)
 12: Left leg
 13: Right leg
 14: Left arm
 15: Right arm
 16: Bag             <-- TARGET
 17: Scarf           <-- TARGET

Garment labels = {4, 5, 6, 7, 8, 9, 10, 16, 17}
Non-garment labels = {0, 1, 2, 3, 11, 12, 13, 14, 15}
"""
import os, sys, time, json
import numpy as np
from pathlib import Path
from PIL import Image, ImageDraw

# Garment-related class IDs in ATR dataset
GARMENT_IDS = {4, 5, 6, 7, 8, 9, 10, 16, 17}
LABEL_NAMES = {
    0: "Background", 1: "Hat", 2: "Hair", 3: "Sunglasses",
    4: "Upper-clothes", 5: "Skirt", 6: "Pants", 7: "Dress",
    8: "Belt", 9: "Left shoe", 10: "Right shoe", 11: "Face",
    12: "Left leg", 13: "Right leg", 14: "Left arm", 15: "Right arm",
    16: "Bag", 17: "Scarf"
}

# Test images — human model cases from Phase 2C pilot
TEST_CASES = [
    {"id": 21173, "name": "s.Oliver Women Grey Shirt",         "category": "Topwear"},
    {"id": 20232, "name": "Wrangler Women Felt Blue Sweater",  "category": "Topwear"},
    {"id": 19342, "name": "UCB Women Solid Black Jacket",      "category": "Topwear"},
    {"id": 2049,  "name": "ADIDAS Men White T-shirt",          "category": "Topwear"},  # white-on-white
]

INPUT_DIR  = Path("scratch/pilot_images/original")
OUT_DIR    = Path("scratch/pilot_images/schp_segmented")
OUT_DIR.mkdir(parents=True, exist_ok=True)

results = []

print("Loading SCHP-ATR model from HuggingFace...")
print("Model: pirocheto/schp-atr-18 (SCHP trained on ATR 18-class fashion dataset)")
t_load = time.time()

try:
    from transformers import AutoImageProcessor, AutoModelForSemanticSegmentation
    import torch

    model_id = "pirocheto/schp-atr-18"
    processor = AutoImageProcessor.from_pretrained(model_id, trust_remote_code=True)
    model = AutoModelForSemanticSegmentation.from_pretrained(model_id, trust_remote_code=True)
    model.eval()
    load_time = round(time.time() - t_load, 2)
    print(f"Model loaded in {load_time}s")

except Exception as e:
    print(f"ERROR loading SCHP model: {e}")
    print("Attempting fallback: SegFormer-b5-finetuned-ade-640-640 (general segmentation) ...")
    try:
        from transformers import SegformerImageProcessor, SegformerForSemanticSegmentation
        import torch
        processor = SegformerImageProcessor.from_pretrained("nvidia/segformer-b2-finetuned-ade-512-512")
        model = SegformerForSemanticSegmentation.from_pretrained("nvidia/segformer-b2-finetuned-ade-512-512")
        model.eval()
        print("Fallback SegFormer loaded.")
        FALLBACK = True
    except Exception as e2:
        print(f"Fallback also failed: {e2}")
        sys.exit(1)
    FALLBACK = True
else:
    FALLBACK = False


print(f"\nRunning garment segmentation on {len(TEST_CASES)} images...\n")

for case in TEST_CASES:
    gid  = case["id"]
    name = case["name"]
    img_path = INPUT_DIR / f"{gid}.jpg"

    if not img_path.exists():
        print(f"  SKIP {gid}: image not found at {img_path}")
        continue

    image = Image.open(img_path).convert("RGB")
    orig_w, orig_h = image.size
    print(f"  [{gid}] {name} — original size: {orig_w}×{orig_h}")

    # Upscale first for better segmentation quality (small images segment poorly)
    upscale_factor = max(1, 512 // max(orig_w, orig_h))
    if upscale_factor > 1:
        display_w = orig_w * upscale_factor
        display_h = orig_h * upscale_factor
        image_for_seg = image.resize((display_w, display_h), Image.LANCZOS)
        print(f"     Upscaled to {display_w}×{display_h} for segmentation")
    else:
        image_for_seg = image

    t0 = time.time()
    inputs = processor(images=image_for_seg, return_tensors="pt")
    with torch.no_grad():
        outputs = model(**inputs)

    # Get the predicted segmentation mask
    logits = outputs.logits  # (1, num_labels, H, W)
    pred_mask = logits.argmax(dim=1)[0].detach().cpu().numpy()  # (H, W)

    # Resize mask back to upscaled image size
    from PIL import Image as PILImage
    mask_img = PILImage.fromarray(pred_mask.astype(np.uint8))
    mask_img = mask_img.resize(image_for_seg.size, PILImage.NEAREST)
    pred_mask_resized = np.array(mask_img)

    elapsed = round(time.time() - t0, 2)

    # Identify which labels were found
    unique_labels = np.unique(pred_mask_resized).tolist()
    found_garment_labels = [l for l in unique_labels if l in GARMENT_IDS]
    found_body_labels    = [l for l in unique_labels if l not in GARMENT_IDS and l != 0]

    print(f"     Inference: {elapsed}s")
    print(f"     Garment labels found: {[LABEL_NAMES[l] for l in found_garment_labels]}")
    print(f"     Body/non-garment labels: {[LABEL_NAMES[l] for l in found_body_labels]}")

    # ---- Build garment-only mask ----
    garment_mask = np.isin(pred_mask_resized, list(GARMENT_IDS)).astype(np.uint8) * 255

    # Create RGBA cutout — garment pixels opaque, everything else transparent
    img_array = np.array(image_for_seg)
    rgba = np.dstack([img_array, garment_mask])
    garment_only = PILImage.fromarray(rgba.astype(np.uint8), mode="RGBA")

    # ---- Diagnostic visualization ----
    # Create color-coded segmentation overlay
    palette = [
        (220,220,220),  # 0 Background
        (128,64,64),    # 1 Hat
        (128,0,192),    # 2 Hair
        (192,128,64),   # 3 Sunglasses
        (64,128,255),   # 4 Upper-clothes
        (192,0,128),    # 5 Skirt
        (64,64,128),    # 6 Pants
        (192,128,192),  # 7 Dress
        (64,0,64),      # 8 Belt
        (0,128,64),     # 9 Left shoe
        (0,64,0),       # 10 Right shoe
        (255,128,64),   # 11 Face
        (0,192,64),     # 12 Left leg
        (0,128,192),    # 13 Right leg
        (192,64,0),     # 14 Left arm
        (255,192,0),    # 15 Right arm
        (128,128,0),    # 16 Bag
        (0,192,192),    # 17 Scarf
    ]
    color_seg = np.zeros((pred_mask_resized.shape[0], pred_mask_resized.shape[1], 3), dtype=np.uint8)
    for label_id, color in enumerate(palette):
        if label_id < len(palette):
            color_seg[pred_mask_resized == label_id] = color
    seg_vis = PILImage.fromarray(color_seg)

    # Composite: blend segmentation overlay on original
    orig_resized = image_for_seg.convert("RGBA")
    seg_rgba = seg_vis.convert("RGBA")
    blend = PILImage.blend(orig_resized, seg_rgba, alpha=0.45)

    # Save outputs
    garment_only_path = OUT_DIR / f"{gid}_garment_only.png"
    seg_vis_path      = OUT_DIR / f"{gid}_seg_overlay.png"
    garment_only.save(garment_only_path)
    blend.save(seg_vis_path)

    # Coverage metrics
    total_px    = pred_mask_resized.size
    garment_px  = int(garment_mask.sum() / 255)
    body_px     = sum(int((pred_mask_resized == l).sum()) for l in found_body_labels)
    garment_pct = round(garment_px / total_px * 100, 1)
    body_pct    = round(body_px / total_px * 100, 1)

    print(f"     Garment coverage: {garment_pct}% of image")
    print(f"     Body/non-garment coverage: {body_pct}% of image")
    print(f"     Saved: {garment_only_path.name}, {seg_vis_path.name}")

    results.append({
        "garment_id": gid,
        "name": name,
        "category": case["category"],
        "original_size": f"{orig_w}x{orig_h}",
        "seg_input_size": f"{image_for_seg.size[0]}x{image_for_seg.size[1]}",
        "inference_time_sec": elapsed,
        "model_used": "pirocheto/schp-atr-18 (SCHP-ATR)",
        "garment_labels_found": [LABEL_NAMES[l] for l in found_garment_labels],
        "body_labels_found": [LABEL_NAMES[l] for l in found_body_labels],
        "garment_coverage_pct": garment_pct,
        "body_coverage_pct": body_pct,
        "outputs": {
            "garment_only_png": str(garment_only_path),
            "seg_overlay_png":  str(seg_vis_path),
        }
    })
    print()

# Summary
print("=" * 60)
print("SCHP SEGMENTATION RESULTS SUMMARY")
print("=" * 60)
for r in results:
    status = "✅ Garment isolated" if r["garment_coverage_pct"] > 5 else "⚠️ Low coverage"
    print(f"{status} [{r['garment_id']}] {r['name']}")
    print(f"  Garment labels: {r['garment_labels_found']}")
    print(f"  Body labels:    {r['body_labels_found']}")
    print(f"  Coverage: garment={r['garment_coverage_pct']}% body={r['body_coverage_pct']}%")
    print(f"  Latency: {r['inference_time_sec']}s")
    print()

# Save results
out_json = Path("scratch/schp_segmentation_results.json")
with open(out_json, "w", encoding="utf-8") as f:
    json.dump(results, f, indent=2, ensure_ascii=False)
print(f"Results saved to {out_json}")
