"""
Test pure PyTorch RRDBNet implementation for Real-ESRGAN x2 inference.
No legacy basicsr compilation needed.
"""
import torch
import torch.nn as nn
import torch.nn.functional as F
import numpy as np
from PIL import Image
from huggingface_hub import hf_hub_download

class ResidualDenseBlock_5C(nn.Module):
    def __init__(self, nf=64, gc=32, bias=True):
        super(ResidualDenseBlock_5C, self).__init__()
        self.conv1 = nn.Conv2d(nf, gc, 3, 1, 1, bias=bias)
        self.conv2 = nn.Conv2d(nf + gc, gc, 3, 1, 1, bias=bias)
        self.conv3 = nn.Conv2d(nf + 2 * gc, gc, 3, 1, 1, bias=bias)
        self.conv4 = nn.Conv2d(nf + 3 * gc, gc, 3, 1, 1, bias=bias)
        self.conv5 = nn.Conv2d(nf + 4 * gc, nf, 3, 1, 1, bias=bias)
        self.lrelu = nn.LeakyReLU(negative_slope=0.2, inplace=True)

    def forward(self, x):
        x1 = self.lrelu(self.conv1(x))
        x2 = self.lrelu(self.conv2(torch.cat((x, x1), 1)))
        x3 = self.lrelu(self.conv3(torch.cat((x, x1, x2), 1)))
        x4 = self.lrelu(self.conv4(torch.cat((x, x1, x2, x3), 1)))
        x5 = self.conv5(torch.cat((x, x1, x2, x3, x4), 1))
        return x5 * 0.2 + x

class RRDB(nn.Module):
    def __init__(self, nf, gc=32):
        super(RRDB, self).__init__()
        self.rdb1 = ResidualDenseBlock_5C(nf, gc)
        self.rdb2 = ResidualDenseBlock_5C(nf, gc)
        self.rdb3 = ResidualDenseBlock_5C(nf, gc)

    def forward(self, x):
        out = self.rdb1(x)
        out = self.rdb2(out)
        out = self.rdb3(out)
        return out * 0.2 + x

class RRDBNet(nn.Module):
    def __init__(self, in_nc=3, out_nc=3, nf=64, nb=23, gc=32, scale=2):
        super(RRDBNet, self).__init__()
        self.scale = scale
        self.conv_first = nn.Conv2d(in_nc, nf, 3, 1, 1, bias=True)
        self.body = nn.Sequential(*[RRDB(nf, gc) for _ in range(nb)])
        self.conv_body = nn.Conv2d(nf, nf, 3, 1, 1, bias=True)
        # upsample
        self.conv_up1 = nn.Conv2d(nf, nf, 3, 1, 1, bias=True)
        if scale == 4:
            self.conv_up2 = nn.Conv2d(nf, nf, 3, 1, 1, bias=True)
        self.conv_hr = nn.Conv2d(nf, nf, 3, 1, 1, bias=True)
        self.conv_last = nn.Conv2d(nf, out_nc, 3, 1, 1, bias=True)
        self.lrelu = nn.LeakyReLU(negative_slope=0.2, inplace=True)

    def forward(self, x):
        fea = self.conv_first(x)
        trunk = self.conv_body(self.body(fea))
        fea = fea + trunk
        fea = self.lrelu(self.conv_up1(F.interpolate(fea, scale_factor=2, mode='nearest')))
        if self.scale == 4:
            fea = self.lrelu(self.conv_up2(F.interpolate(fea, scale_factor=2, mode='nearest')))
        out = self.conv_last(self.lrelu(self.conv_hr(fea)))
        return out

print("Loading RealESRGAN_x2 model...")
model_path = hf_hub_download(repo_id='ai-forever/Real-ESRGAN', filename='RealESRGAN_x2.pth')
weights = torch.load(model_path, map_location='cpu')
# Filter params if wrapped
if 'params_ema' in weights:
    weights = weights['params_ema']
elif 'params' in weights:
    weights = weights['params']

model = RRDBNet(in_nc=3, out_nc=3, nf=64, nb=23, gc=32, scale=2)
model.load_state_dict(weights, strict=True)
model.eval()
print("Model loaded successfully!")

# Test on 60x80 sample image
img = Image.open('scratch/pilot_images/original/2288.jpg').convert('RGB')
t_img = torch.from_numpy(np.array(img).transpose(2, 0, 1)).float() / 255.0
t_img = t_img.unsqueeze(0)

import time
start = time.time()
with torch.no_grad():
    out = model(t_img)
elapsed = time.time() - start
out_np = (out.squeeze().clamp(0, 1).numpy().transpose(1, 2, 0) * 255.0).astype(np.uint8)
out_img = Image.fromarray(out_np)
print(f"Inference completed in {elapsed:.2f}s! Output size: {out_img.size}")
out_img.save("scratch/test_sr_out.png")
print("Saved scratch/test_sr_out.png")
