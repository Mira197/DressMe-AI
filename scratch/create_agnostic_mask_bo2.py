import torch
from PIL import Image, ImageFilter
import numpy as np
import cv2
from pathlib import Path
from transformers import AutoImageProcessor, AutoModelForSemanticSegmentation

img_path = Path("scratch/vto_pilot_assets/targets/female_model_8.png")
img = Image.open(img_path).convert("RGB")
w, h = img.size

model_id = "pirocheto/schp-atr-18"
processor = AutoImageProcessor.from_pretrained(model_id, trust_remote_code=True)
model = AutoModelForSemanticSegmentation.from_pretrained(model_id, trust_remote_code=True)
model.eval()

inputs = processor(images=img, return_tensors="pt")
with torch.no_grad():
    outputs = model(**inputs)

logits = outputs.logits
pred = logits.argmax(dim=1)[0].cpu().numpy()
pred_img = Image.fromarray(pred.astype(np.uint8)).resize((w, h), Image.NEAREST)
labels = np.array(pred_img)

# ATR classes:
# 0: Background, 2: Hair, 4: Upper-clothes, 6: Pants, 11: Face, 14: Left-arm, 15: Right-arm

# 1. Garment area: Upper-clothes (dilated by 21px)
upper_cloth = (labels == 4).astype(np.uint8)
cloth_kernel = cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (25, 25))
upper_cloth_dilated = cv2.dilate(upper_cloth, cloth_kernel, iterations=1)

# 2. Arms: Left-arm (14) and Right-arm (15) for upper sleeves
arms = ((labels == 14) | (labels == 15)).astype(np.uint8)
arm_cutoff = int(h * 0.58)  # above wrists
upper_arms = arms.copy()
upper_arms[arm_cutoff:, :] = 0

arm_kernel = cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (21, 21))
upper_arms_dilated = cv2.dilate(upper_arms, arm_kernel, iterations=1)

# Base mask: Upper-clothes + upper arms
mask = (upper_cloth_dilated | upper_arms_dilated).astype(np.uint8)

# Fill chest/torso cavity (between arms and tank top)
chest_region = mask.copy()
chest_region[arm_cutoff:, :] = 0
contours, _ = cv2.findContours(chest_region, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE)
for c in contours:
    if cv2.contourArea(c) > 1000:
        hull = cv2.convexHull(c)
        cv2.fillPoly(mask, [hull], 1)

# Protect background: keep at least 5px margin from clean background
bg = (labels == 0).astype(np.uint8)
bg_safe = cv2.erode(bg, cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (11, 11)), iterations=1)
mask[bg_safe == 1] = 0

# Protect face/head:
# ONLY protect face and hair above y = 175 (the neck/collarbone line).
# Below y = 175 is the chest / neckline area where any new garment collar must go.
face_hair = ((labels == 11) | (labels == 2)).astype(np.uint8)
face_hair_protected = face_hair.copy()
face_hair_protected[175:, :] = 0
mask[face_hair_protected == 1] = 0

# Protect pants (6) and shoes
pants = (labels == 6).astype(np.uint8)
mask[pants == 1] = 0

# Soften mask slightly with CatVTON Gaussian blur for inpainting boundary
mask_pil = Image.fromarray((mask * 255).astype(np.uint8), mode='L')

out_mask_path = Path("virtual_tryon_bo2/_staging_bo2/mask_female_model_8_upper_bo2.png")
out_mask_path.parent.mkdir(parents=True, exist_ok=True)
mask_pil.save(out_mask_path)
mask_pil.save("scratch/test_female_model_8_agnostic_mask_bo2.png")

# Preview
img_np = np.array(img)
masked_person = img_np.copy()
masked_person[mask == 1] = [128, 128, 128]
Image.fromarray(masked_person).save("scratch/test_female_model_8_masked_preview_bo2.png")

print(f"Refined mask created: total masked pixels = {np.sum(mask)} ({np.sum(mask)/(w*h)*100:.1f}%)")
print(f"Saved to: {out_mask_path}")
