import sys
import os
import urllib.request
import json
import time
from datetime import datetime

print("=== 1. Checking datasets-server endpoints for ashraq/fashion-product-images-small ===")

# Test /info
info_url = "https://datasets-server.huggingface.co/info?dataset=ashraq/fashion-product-images-small"
req = urllib.request.Request(info_url, headers={"User-Agent": "Mozilla/5.0"})
try:
    with urllib.request.urlopen(req, timeout=10) as resp:
        info_data = json.loads(resp.read().decode())
        dataset_info = info_data.get("dataset_info", {}).get("default", {})
        print("Dataset num rows:", dataset_info.get("splits", {}).get("train", {}).get("num_examples"))
        print("Features:", list(dataset_info.get("features", {}).keys()))
except Exception as e:
    print("Error /info:", e)

# Test /filter endpoint if supported
filter_url = "https://datasets-server.huggingface.co/filter?dataset=ashraq/fashion-product-images-small&config=default&split=train&where=id=11382"
req = urllib.request.Request(filter_url, headers={"User-Agent": "Mozilla/5.0"})
try:
    with urllib.request.urlopen(req, timeout=5) as resp:
        print("Filter endpoint status:", resp.status)
except urllib.error.HTTPError as e:
    print(f"Filter endpoint HTTPError: {e.code} ({e.reason})")
except Exception as e:
    print("Filter endpoint Error:", e)

# Test /rows endpoint with limit=5
rows_url = "https://datasets-server.huggingface.co/rows?dataset=ashraq/fashion-product-images-small&config=default&split=train&offset=0&limit=5"
req = urllib.request.Request(rows_url, headers={"User-Agent": "Mozilla/5.0"})
start = time.time()
try:
    with urllib.request.urlopen(req, timeout=10) as resp:
        dur = time.time() - start
        rows_data = json.loads(resp.read().decode())
        print(f"\n/rows API Latency: {dur:.2f}s")
        rows = rows_data.get("rows", [])
        print(f"Retrieved {len(rows)} rows. Sample row IDs:")
        for r in rows:
            row_id = r["row"]["id"]
            img_info = r["row"]["image"]
            src = img_info.get("src", "")
            print(f"  Row idx={r['row_idx']}, item id={row_id}")
            if "Expires=" in src:
                exp_timestamp = int(src.split("Expires=")[1].split("&")[0])
                exp_date = datetime.fromtimestamp(exp_timestamp)
                now = datetime.now()
                remaining = (exp_date - now).total_seconds() / 3600
                print(f"    Image signed URL expires at: {exp_date} (in {remaining:.1f} hours)")
except Exception as e:
    print("Error /rows:", e)
