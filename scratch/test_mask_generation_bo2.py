import torch
from PIL import Image
import numpy as np
from pathlib import Path
from transformers import AutoImageProcessor, AutoModelForSemanticSegmentation

img_path = Path("scratch/vto_pilot_assets/targets/female_model_8.png")
assert img_path.exists(), f"Image not found: {img_path}"

img = Image.open(img_path).convert("RGB")
w, h = img.size
print(f"Loaded female_model_8.png: {w}x{h}")

print("Loading pirocheto/schp-atr-18...")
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

unique = np.unique(labels)
print("Unique labels found in female_model_8.png:", unique)
# ATR mapping: 0 Background, 1 Hat, 2 Hair, 3 Sunglasses, 4 Upper-clothes, 5 Skirt, 6 Pants, 7 Dress, 8 Belt, 11 Face, 14 Left-arm, 15 Right-arm
label_names = {0: 'Background', 1: 'Hat', 2: 'Hair', 3: 'Sunglasses', 4: 'Upper-clothes', 5: 'Skirt', 6: 'Pants', 7: 'Dress', 8: 'Belt', 9: 'Left-shoe', 10: 'Right-shoe', 11: 'Face', 12: 'Left-leg', 13: 'Right-leg', 14: 'Left-arm', 15: 'Right-arm', 16: 'Bag', 17: 'Scarf'}
for l in unique:
    cnt = np.sum(labels == l)
    print(f"  Class {l} ({label_names.get(l, 'Unknown')}): {cnt} px ({cnt/(w*h)*100:.1f}%)")
