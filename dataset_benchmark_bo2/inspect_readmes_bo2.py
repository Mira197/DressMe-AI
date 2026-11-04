"""Inspect README and data schemas for candidate datasets."""
import json
import urllib.request
from huggingface_hub import hf_hub_download
import pyarrow.parquet as pq

repos = {
    "Garments2Look": "ArtmeScienceLab/Garments2Look",
    "Fashion-1K": "Humanbased-AI/Fashion-1K",
    "ZooClaw": "srpone/zooclaw-fashion-eval",
    "LookMatch": "orianrivlin/fashion-lookmatch-dataset",
    "HM_Articles": "dinhlnd1610/HM-Personalized-Fashion-Recommendations",
    "HM_Images": "tomytjandra/h-and-m-fashion-caption"
}

readmes = {}
for name, repo_id in repos.items():
    try:
        readme_path = hf_hub_download(repo_id=repo_id, filename="README.md", repo_type="dataset")
        with open(readme_path, "r", encoding="utf-8", errors="ignore") as f:
            content = f.read()
            readmes[name] = content[:2500]  # First 2500 chars
            print(f"=== {name} README (first 500 chars) ===")
            print(content[:500])
            print("="*40)
    except Exception as e:
        print(f"Could not download README for {name}: {e}")

with open("dataset_benchmark_bo2/readmes_summary_bo2.json", "w", encoding="utf-8") as f:
    json.dump(readmes, f, indent=2)
