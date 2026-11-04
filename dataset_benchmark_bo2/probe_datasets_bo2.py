"""Probe and inspect the 5 candidate datasets and current BO2 baseline."""
import json
from huggingface_hub import HfApi, dataset_info

api = HfApi()

hf_dataset_ids = [
    "ArtmeScienceLab/Garments2Look",
    "Humanbased-AI/Fashion-1K",
    "srpone/zooclaw-fashion-eval",
    "orianrivlin/fashion-lookmatch-dataset",
    "dinhlnd1610/HM-Personalized-Fashion-Recommendations",
    "stephenhoang/hm-fashion-images-demo",
    "tomytjandra/h-and-m-fashion-caption"
]

results = {}

for ds_id in hf_dataset_ids:
    print(f"\n=================== Checking {ds_id} ===================")
    try:
        info = dataset_info(ds_id)
        files = api.list_repo_files(repo_id=ds_id, repo_type="dataset")
        print(f"Files count: {len(files)}")
        print(f"First 15 files: {files[:15]}")
        card_data = getattr(info, "card_data", None)
        tags = getattr(info, "tags", [])
        description = getattr(info, "description", "")
        print(f"Tags: {tags}")
        results[ds_id] = {
            "status": "accessible",
            "files_count": len(files),
            "sample_files": files[:15],
            "tags": tags,
            "private": getattr(info, "private", False),
            "gated": getattr(info, "gated", False),
        }
    except Exception as e:
        print(f"Error accessing {ds_id}: {e}")
        results[ds_id] = {"status": "error", "error": str(e)}

with open("dataset_benchmark_bo2/probe_results_bo2.json", "w", encoding="utf-8") as f:
    json.dump(results, f, indent=2)

print("\nDone probing HF repos.")
