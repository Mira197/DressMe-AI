"""Inspect schemas, sample items, and metadata for each candidate dataset."""
import io
import sys
from PIL import Image

# Force UTF-8 output
sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding='utf-8')

print("--- 1. Fashion-1K ---")
try:
    from huggingface_hub import hf_hub_download
    readme = hf_hub_download(repo_id="Humanbased-AI/Fashion-1K", filename="README.md", repo_type="dataset")
    with open(readme, "r", encoding="utf-8") as f:
        print(f.read()[:1500])
except Exception as e:
    print(f"Fashion-1K error: {e}")

print("\n--- 2. ZooClaw-Fashion ---")
try:
    readme = hf_hub_download(repo_id="srpone/zooclaw-fashion-eval", filename="README.md", repo_type="dataset")
    with open(readme, "r", encoding="utf-8") as f:
        print(f.read()[:1500])
except Exception as e:
    print(f"ZooClaw error: {e}")

print("\n--- 3. Fashion LookMatch ---")
try:
    readme = hf_hub_download(repo_id="orianrivlin/fashion-lookmatch-dataset", filename="README.md", repo_type="dataset")
    with open(readme, "r", encoding="utf-8") as f:
        print(f.read()[:1500])
except Exception as e:
    print(f"LookMatch error: {e}")

print("\n--- 4. Garments2Look ---")
try:
    readme = hf_hub_download(repo_id="ArtmeScienceLab/Garments2Look", filename="README.md", repo_type="dataset")
    with open(readme, "r", encoding="utf-8") as f:
        print(f.read()[:1500])
except Exception as e:
    print(f"Garments2Look error: {e}")
