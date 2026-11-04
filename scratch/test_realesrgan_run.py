"""
Test RealESRGAN x2 on sample image
"""
import sys, os
sys.path.insert(0, os.path.abspath("scratch"))
import torch
from PIL import Image
from huggingface_hub import hf_hub_download
from rrdbnet_arch import RRDBNet

model_path = hf_hub_download(repo_id='ai-forever/Real-ESRGAN', filename='RealESRGAN_x2.pth')
weights = torch.load(model_path, map_location='cpu')
if 'params_ema' in weights:
    weights = weights['params_ema']
elif 'params' in weights:
    weights = weights['params']

model = RRDBNet(num_in_ch=3, num_out_ch=3, num_feat=64, num_block=23, num_grow_ch=32, scale=2)
model.load_state_dict(weights, strict=True)
model.eval()
print("RealESRGAN x2 loaded successfully!")

# Test on 60x80 image
img = Image.open('scratch/pilot_images/original/2288.jpg').convert('RGB')
import numpy as np
import time

start = time.time()
lr_img = np.array(img)
lr_tensor = torch.from_numpy(lr_img.transpose(2, 0, 1)).float() / 255.0
lr_tensor = lr_tensor.unsqueeze(0)

with torch.no_grad():
    sr_tensor = model(lr_tensor)

sr_img = (sr_tensor.squeeze().clamp(0, 1).numpy().transpose(1, 2, 0) * 255.0).astype(np.uint8)
sr_pil = Image.fromarray(sr_img)
elapsed = time.time() - start

print(f"Upscaling finished in {elapsed:.3f}s! Size: {img.size} -> {sr_pil.size}")
sr_pil.save("scratch/test_sr_out.png")
print("Saved scratch/test_sr_out.png")
