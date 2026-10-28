"""BiSeNet face parsing for CelebAMask-HQ with a safe fallback path."""

import logging
import os
from typing import Any

import cv2
import numpy as np
import torch
from PIL import Image
from torch import nn
from torch.nn import functional as F

logger = logging.getLogger(__name__)

CHECKPOINT_URL = (
    "https://huggingface.co/vivym/face-parsing-bisenet/resolve/main/"
    "79999_iter.pth"
)
NUM_CLASSES = 19
CLASS_NAMES = {
    0: "background", 1: "skin", 4: "left_eye", 5: "right_eye", 17: "hair"
}
_model: nn.Module | None = None
_attempted = False
_device = torch.device("cuda" if torch.cuda.is_available() else "cpu")
_last_debug: dict[str, Any] = {}


class _ConvBNReLU(nn.Module):
    def __init__(self, in_channels: int, out_channels: int, kernel: int = 3, stride: int = 1, padding: int = 1):
        super().__init__()
        self.conv = nn.Conv2d(in_channels, out_channels, kernel, stride, padding, bias=False)
        self.bn = nn.BatchNorm2d(out_channels)

    def forward(self, x: torch.Tensor) -> torch.Tensor:
        return F.relu(self.bn(self.conv(x)))


class _BasicBlock(nn.Module):
    def __init__(self, in_channels: int, out_channels: int, stride: int = 1):
        super().__init__()
        self.conv1 = nn.Conv2d(in_channels, out_channels, 3, stride, 1, bias=False)
        self.bn1 = nn.BatchNorm2d(out_channels)
        self.conv2 = nn.Conv2d(out_channels, out_channels, 3, 1, 1, bias=False)
        self.bn2 = nn.BatchNorm2d(out_channels)
        self.downsample = (
            nn.Sequential(
                nn.Conv2d(in_channels, out_channels, 1, stride, bias=False),
                nn.BatchNorm2d(out_channels),
            )
            if in_channels != out_channels or stride != 1
            else None
        )

    def forward(self, x: torch.Tensor) -> torch.Tensor:
        residual = F.relu(self.bn1(self.conv1(x)))
        residual = self.bn2(self.conv2(residual))
        shortcut = self.downsample(x) if self.downsample is not None else x
        return F.relu(shortcut + residual)


class _ResNet18(nn.Module):
    def __init__(self):
        super().__init__()
        self.conv1 = nn.Conv2d(3, 64, 7, 2, 3, bias=False)
        self.bn1 = nn.BatchNorm2d(64)
        self.maxpool = nn.MaxPool2d(3, 2, 1)
        self.layer1 = self._layer(64, 64, 2, 1)
        self.layer2 = self._layer(64, 128, 2, 2)
        self.layer3 = self._layer(128, 256, 2, 2)
        self.layer4 = self._layer(256, 512, 2, 2)

    @staticmethod
    def _layer(in_channels: int, out_channels: int, blocks: int, stride: int) -> nn.Sequential:
        layers = [_BasicBlock(in_channels, out_channels, stride)]
        layers.extend(_BasicBlock(out_channels, out_channels) for _ in range(blocks - 1))
        return nn.Sequential(*layers)

    def forward(self, x: torch.Tensor) -> tuple[torch.Tensor, torch.Tensor, torch.Tensor]:
        x = self.maxpool(F.relu(self.bn1(self.conv1(x))))
        x = self.layer1(x)
        feat8 = self.layer2(x)
        feat16 = self.layer3(feat8)
        feat32 = self.layer4(feat16)
        return feat8, feat16, feat32


class _AttentionRefinement(nn.Module):
    def __init__(self, in_channels: int):
        super().__init__()
        self.conv = _ConvBNReLU(in_channels, 128)
        self.conv_atten = nn.Conv2d(128, 128, 1, bias=False)
        self.bn_atten = nn.BatchNorm2d(128)
        self.sigmoid_atten = nn.Sigmoid()

    def forward(self, x: torch.Tensor) -> torch.Tensor:
        feat = self.conv(x)
        attention = self.sigmoid_atten(self.bn_atten(self.conv_atten(F.avg_pool2d(feat, feat.shape[2:]))))
        return feat * attention


class _ContextPath(nn.Module):
    def __init__(self):
        super().__init__()
        self.resnet = _ResNet18()
        self.arm16 = _AttentionRefinement(256)
        self.arm32 = _AttentionRefinement(512)
        self.conv_head32 = _ConvBNReLU(128, 128)
        self.conv_head16 = _ConvBNReLU(128, 128)
        self.conv_avg = _ConvBNReLU(512, 128, 1, 1, 0)

    def forward(self, x: torch.Tensor) -> tuple[torch.Tensor, torch.Tensor, torch.Tensor]:
        feat8, feat16, feat32 = self.resnet(x)
        avg = self.conv_avg(F.avg_pool2d(feat32, feat32.shape[2:]))
        feat32_up = self.conv_head32(F.interpolate(self.arm32(feat32) + avg, feat16.shape[2:], mode="nearest"))
        feat16_up = self.conv_head16(F.interpolate(self.arm16(feat16) + feat32_up, feat8.shape[2:], mode="nearest"))
        return feat8, feat16_up, feat32_up


class _OutputHead(nn.Module):
    def __init__(self, in_channels: int, mid_channels: int):
        super().__init__()
        self.conv = _ConvBNReLU(in_channels, mid_channels)
        self.conv_out = nn.Conv2d(mid_channels, NUM_CLASSES, 1, bias=False)

    def forward(self, x: torch.Tensor) -> torch.Tensor:
        return self.conv_out(self.conv(x))


class _FeatureFusion(nn.Module):
    def __init__(self):
        super().__init__()
        self.convblk = _ConvBNReLU(256, 256, 1, 1, 0)
        self.conv1 = nn.Conv2d(256, 64, 1, bias=False)
        self.conv2 = nn.Conv2d(64, 256, 1, bias=False)
        self.relu = nn.ReLU(inplace=True)
        self.sigmoid = nn.Sigmoid()

    def forward(self, spatial: torch.Tensor, context: torch.Tensor) -> torch.Tensor:
        feat = self.convblk(torch.cat([spatial, context], dim=1))
        attention = self.sigmoid(self.conv2(self.relu(self.conv1(F.avg_pool2d(feat, feat.shape[2:])))))
        return feat * attention + feat


class _BiSeNet(nn.Module):
    def __init__(self):
        super().__init__()
        self.cp = _ContextPath()
        self.ffm = _FeatureFusion()
        self.conv_out = _OutputHead(256, 256)
        self.conv_out16 = _OutputHead(128, 64)
        self.conv_out32 = _OutputHead(128, 64)

    def forward(self, x: torch.Tensor) -> torch.Tensor:
        height, width = x.shape[2:]
        feat8, cp8, cp16 = self.cp(x)
        fused = self.ffm(feat8, cp8)
        return F.interpolate(self.conv_out(fused), (height, width), mode="bilinear", align_corners=True)


def _get_model() -> nn.Module | None:
    global _model, _attempted
    if _attempted:
        return _model
    _attempted = True
    logger.info("[BO3][BiSeNet] device=%s", _device)
    try:
        model = _BiSeNet()
        checkpoint_path = os.getenv("BO3_BISENET_MODEL_PATH")
        if checkpoint_path:
            checkpoint = torch.load(checkpoint_path, map_location=_device)
            logger.info("[BO3][BiSeNet] checkpoint path=%s", checkpoint_path)
        else:
            checkpoint = torch.hub.load_state_dict_from_url(
                CHECKPOINT_URL, map_location=_device, progress=True
            )
            logger.info("[BO3][BiSeNet] checkpoint path=%s", CHECKPOINT_URL)
        state = checkpoint.get("state_dict", checkpoint) if isinstance(checkpoint, dict) else checkpoint
        state = {key.removeprefix("module."): value for key, value in state.items()}
        model.load_state_dict(state, strict=True)
        model.to(_device).eval()
        _model = model
        _last_debug["model_loaded"] = True
        _last_debug["checkpoint"] = checkpoint_path or CHECKPOINT_URL
        logger.info("[BO3][BiSeNet] model loaded")
        logger.info("[BO3][BiSeNet] checkpoint loaded")
    except (OSError, RuntimeError, KeyError, ValueError) as error:
        logger.warning("[BO3][BiSeNet] checkpoint/inference unavailable: %s", error)
        _last_debug["model_loaded"] = False
        _model = None
    return _model


def get_debug_info() -> dict[str, Any]:
    return dict(_last_debug)


def validate_mask(mask: np.ndarray, name: str) -> int:
    pixels = int(np.count_nonzero(mask))
    logger.info("[BO3][BiSeNet] %s pixels=%d", name, pixels)
    return pixels


def parse_face(image: Image.Image | np.ndarray) -> dict[str, np.ndarray] | None:
    """Run BiSeNet and return CelebAMask-HQ semantic masks."""
    global _last_debug
    model = _get_model()
    if model is None:
        return None
    if isinstance(image, Image.Image):
        rgb = np.asarray(image.convert("RGB"))
    elif isinstance(image, np.ndarray):
        rgb = cv2.cvtColor(image, cv2.COLOR_BGR2RGB)
    else:
        raise TypeError("image must be a PIL image or color numpy array")
    if rgb.ndim != 3 or rgb.shape[2] != 3:
        raise ValueError("image must be an RGB color image")
    original_height, original_width = rgb.shape[:2]
    resized = cv2.resize(rgb, (512, 512), interpolation=cv2.INTER_LINEAR)
    tensor = torch.from_numpy(resized).permute(2, 0, 1).float().div(255.0)
    mean = torch.tensor([0.485, 0.456, 0.406]).view(3, 1, 1)
    std = torch.tensor([0.229, 0.224, 0.225]).view(3, 1, 1)
    tensor = ((tensor - mean) / std).unsqueeze(0).to(_device, dtype=torch.float32)
    _last_debug.update({"device": str(_device), "input_shape": tuple(tensor.shape), "input_dtype": str(tensor.dtype), "input_min": float(tensor.min()), "input_max": float(tensor.max())})
    try:
        with torch.inference_mode():
            logits = model(tensor)
        if isinstance(logits, (tuple, list)):
            logits = logits[0]
        if not isinstance(logits, torch.Tensor) or logits.ndim != 4 or logits.shape[1] != NUM_CLASSES:
            logger.warning("[BO3][BiSeNet] invalid logits shape: %s", getattr(logits, "shape", None))
            return None
        parsing = torch.argmax(logits, dim=1)[0].cpu().numpy().astype(np.uint8)
        parsing = cv2.resize(parsing, (original_width, original_height), interpolation=cv2.INTER_NEAREST)
        unique, counts = np.unique(parsing, return_counts=True)
        _last_debug.update({"logits_shape": tuple(logits.shape), "logits_dtype": str(logits.dtype), "classes": dict(zip(unique.tolist(), counts.tolist()))})
        masks = {
            "parsing_map": parsing,
            "skin_mask": parsing == 1,
            "hair_mask": parsing == 17,
            "left_eye_mask": parsing == 4,
            "right_eye_mask": parsing == 5,
            "background_mask": parsing == 0,
        }
        for name, mask in masks.items():
            validate_mask(mask, name)
        if validate_mask(masks["hair_mask"], "hair") == 0:
            logger.warning("[BO3][BiSeNet] hair mask empty")
            return None
        return masks
    except (RuntimeError, ValueError) as error:
        logger.warning("[BO3][BiSeNet] inference failed: %s", error)
        return None
