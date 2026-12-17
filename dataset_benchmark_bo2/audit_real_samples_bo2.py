"""Read-only audit: inspect actual field schemas from ZooClaw and H&M datasets."""
import sys
import io
sys.path.insert(0, 'd:/5emeesprit/PI/DressMe-AI')
sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding='utf-8')

from datasets import load_dataset
from huggingface_hub import hf_hub_download
import pyarrow.parquet as pq
import pandas as pd

print("=== ZooClaw: first 15 real records ===")
ds_zoo = load_dataset("srpone/zooclaw-fashion-eval", split="corpus", streaming=True)
for i, item in enumerate(ds_zoo):
    meta = {k: v for k, v in item.items() if k != "image"}
    img = item.get("image")
    w, h = img.size if img else (0, 0)
    print(f"Zoo[{i}] {meta} | {w}x{h}")
    if i >= 14:
        break

print("\n=== ZooClaw Query examples ===")
ds_zoo_q = load_dataset("srpone/zooclaw-fashion-eval", split="queries", streaming=True)
for i, item in enumerate(ds_zoo_q):
    print(f"ZooQuery[{i}]: {item}")
    if i >= 4:
        break

print("\n=== H&M Image-Caption: first 15 records ===")
ds_hm = load_dataset("tomytjandra/h-and-m-fashion-caption", split="train", streaming=True)
for i, item in enumerate(ds_hm):
    img = item.get("image")
    w, h = img.size if img else (0, 0)
    text = item.get("text", "")
    print(f"HM[{i}] [{w}x{h}] {text[:90]}")
    if i >= 14:
        break

print("\n=== H&M Articles: Schema and 5 sample rows ===")
art_file = hf_hub_download(
    repo_id="dinhlnd1610/HM-Personalized-Fashion-Recommendations",
    filename="articles/train-00000-of-00001.parquet",
    repo_type="dataset"
)
tbl = pq.read_table(art_file)
df = tbl.to_pandas()
print("Article columns:", df.columns.tolist())
print("Total articles:", len(df))
print("\nSample article rows:")
for i in range(5):
    row = df.iloc[i].to_dict()
    print(f"\n  Row {i}:")
    for k, v in row.items():
        print(f"    {k}: {v}")
