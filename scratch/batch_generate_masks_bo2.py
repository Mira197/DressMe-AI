import torch
from PIL import Image, ImageFilter
import numpy as np
import cv2
from pathlib import Path
from transformers import AutoImageProcessor, AutoModelForSemanticSegmentation

model_id = "pirocheto/schp-atr-18"
processor = AutoImageProcessor.from_pretrained(model_id, trust_remote_code=True)
model = AutoModelForSemanticSegmentation.from_pretrained(model_id, trust_remote_code=True)
model.eval()

def make_upper_mask(person_path: Path, out_path: Path, y_neck: int = 175):
    img = Image.open(person_path).convert("RGB")
    w, h = img.size
    inputs = processor(images=img, return_tensors="pt")
    with torch.no_grad():
        outputs = model(**inputs)
    logits = outputs.logits
    pred = logits.argmax(dim=1)[0].cpu().numpy()
    pred_img = Image.fromarray(pred.astype(np.uint8)).resize((w, h), Image.NEAREST)
    labels = np.array(pred_img)

    upper_cloth = (labels == 4).astype(np.uint8)
    cloth_kernel = cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (25, 25))
    upper_cloth_dilated = cv2.dilate(upper_cloth, cloth_kernel, iterations=1)

    arms = ((labels == 14) | (labels == 15)).astype(np.uint8)
    arm_cutoff = int(h * 0.60)
    upper_arms = arms.copy()
    upper_arms[arm_cutoff:, :] = 0
    arm_kernel = cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (21, 21))
    upper_arms_dilated = cv2.dilate(upper_arms, arm_kernel, iterations=1)

    mask = (upper_cloth_dilated | upper_arms_dilated).astype(np.uint8)

    chest_region = mask.copy()
    chest_region[arm_cutoff:, :] = 0
    contours, _ = cv2.findContours(chest_region, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE)
    for c in contours:
        if cv2.contourArea(c) > 1000:
            hull = cv2.convexHull(c)
            cv2.fillPoly(mask, [hull], 1)

    bg = (labels == 0).astype(np.uint8)
    bg_safe = cv2.erode(bg, cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (11, 11)), iterations=1)
    mask[bg_safe == 1] = 0

    face_hair = ((labels == 11) | (labels == 2)).astype(np.uint8)
    face_hair_protected = face_hair.copy()
    face_hair_protected[y_neck:, :] = 0
    mask[face_hair_protected == 1] = 0

    pants = (labels == 6).astype(np.uint8)
    mask[pants == 1] = 0

    mask_pil = Image.fromarray((mask * 255).astype(np.uint8), mode='L')
    out_path.parent.mkdir(parents=True, exist_ok=True)
    mask_pil.save(out_path)
    print(f"Mask for {person_path.name}: {np.sum(mask)} px ({np.sum(mask)/(w*h)*100:.1f}%) -> {out_path}")

out_dir = Path("virtual_tryon_bo2/_staging_bo2")
make_upper_mask(Path("scratch/vto_pilot_assets/targets/female_model_8.png"), out_dir / "mask_female_model_8_upper_bo2.png", y_neck=175)
make_upper_mask(Path("scratch/vto_pilot_assets/targets/male_model_5.png"), out_dir / "mask_male_model_5_upper_bo2.png", y_neck=185)
print("Agnostic masks generated successfully.")
