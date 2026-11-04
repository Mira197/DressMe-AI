"""Test streaming and examine metadata for all HF datasets."""
import io
import sys
from datasets import load_dataset
from PIL import Image

sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding='utf-8')

print("=== 1. Test LookMatch ===")
try:
    ds_lm = load_dataset("orianrivlin/fashion-lookmatch-dataset", split="train", streaming=True)
    for i, item in enumerate(ds_lm):
        meta = {k: v for k, v in item.items() if k != "image"}
        img = item.get("image")
        size = img.size if hasattr(img, "size") else None
        print(f"LookMatch Item {i}: size={size}, meta={meta}")
        if i >= 2:
            break
except Exception as e:
    print("LookMatch error:", e)

print("\n=== 2. Test ZooClaw ===")
try:
    ds_zoo = load_dataset("srpone/zooclaw-fashion-eval", split="corpus", streaming=True)
    for i, item in enumerate(ds_zoo):
        meta = {k: v for k, v in item.items() if k != "image"}
        img = item.get("image")
        size = img.size if hasattr(img, "size") else None
        print(f"ZooClaw Item {i}: size={size}, meta={meta}")
        if i >= 2:
            break
except Exception as e:
    print("ZooClaw error:", e)

print("\n=== 3. Test H&M (tomytjandra/h-and-m-fashion-caption) ===")
try:
    ds_hm = load_dataset("tomytjandra/h-and-m-fashion-caption", split="train", streaming=True)
    for i, item in enumerate(ds_hm):
        meta = {k: v for k, v in item.items() if k != "image"}
        img = item.get("image")
        size = img.size if hasattr(img, "size") else None
        print(f"HM Item {i}: size={size}, meta={meta}")
        if i >= 2:
            break
except Exception as e:
    print("HM error:", e)
