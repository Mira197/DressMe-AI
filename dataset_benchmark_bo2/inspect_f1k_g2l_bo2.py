"""Inspect Fashion-1K and Garments2Look datasets."""
import io
import sys
from huggingface_hub import HfApi, hf_hub_download
from PIL import Image

sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding='utf-8')

api = HfApi()

print("=== 1. Fashion-1K inspection ===")
try:
    files_f1k = api.list_repo_files(repo_id="Humanbased-AI/Fashion-1K", repo_type="dataset")
    img_files = [f for f in files_f1k if f.startswith("images/") and f.endswith(".jpg")]
    print(f"Fashion-1K total jpg images: {len(img_files)}")
    print(f"First 10 images: {img_files[:10]}")
    
    # Download 1 sample to inspect resolution and metadata
    s_path = hf_hub_download(repo_id="Humanbased-AI/Fashion-1K", filename=img_files[0], repo_type="dataset")
    img = Image.open(s_path)
    print(f"Sample image {img_files[0]}: size={img.size}, format={img.format}, mode={img.mode}")
except Exception as e:
    print("Fashion-1K error:", e)

print("\n=== 2. Garments2Look inspection ===")
try:
    files_g2l = api.list_repo_files(repo_id="ArtmeScienceLab/Garments2Look", repo_type="dataset")
    print(f"Garments2Look total files: {len(files_g2l)}")
    for f in files_g2l[:25]:
        print(f"  {f}")
        
    # Check if there is a metadata/annotation file or look at README / Garments2Look.py
    py_script = hf_hub_download(repo_id="ArtmeScienceLab/Garments2Look", filename="Garments2Look.py", repo_type="dataset")
    with open(py_script, "r", encoding="utf-8") as f:
        print("\nGarments2Look.py snippet (first 1000 chars):")
        print(f.read()[:1000])
except Exception as e:
    print("Garments2Look error:", e)
