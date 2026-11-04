"""Inspect parquet columns and samples without downloading the full datasets."""
import io
import sys
import pyarrow.parquet as pq
from huggingface_hub import hf_hub_download
import pandas as pd

sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding='utf-8')

print("=== 1. Inspecting ZooClaw Parquet ===")
try:
    zooclaw_file = hf_hub_download(repo_id="srpone/zooclaw-fashion-eval", filename="data/corpus-00000-of-00001.parquet", repo_type="dataset")
    zooclaw_meta = pq.read_metadata(zooclaw_file)
    print("ZooClaw num rows:", zooclaw_meta.num_rows)
    print("ZooClaw schema:", zooclaw_meta.schema)
    zooclaw_table = pq.read_table(zooclaw_file)
    df_zoo = zooclaw_table.to_pandas().head(5)
    print("ZooClaw columns:", df_zoo.columns.tolist())
    print("ZooClaw sample 1 row (keys and types):")
    for col in df_zoo.columns:
        val = df_zoo.iloc[0][col]
        val_str = str(val)[:100] if not isinstance(val, (bytes, bytearray)) else f"<bytes {len(val)}>"
        print(f"  {col}: {val_str}")
except Exception as e:
    print("ZooClaw inspect error:", e)

print("\n=== 2. Inspecting LookMatch Parquet ===")
try:
    lm_file = hf_hub_download(repo_id="orianrivlin/fashion-lookmatch-dataset", filename="data/train-00000-of-00003.parquet", repo_type="dataset")
    lm_meta = pq.read_metadata(lm_file)
    print("LookMatch num rows in shard 0:", lm_meta.num_rows)
    print("LookMatch schema:", lm_meta.schema)
    lm_table = pq.read_table(lm_file)
    df_lm = lm_table.to_pandas().head(5)
    print("LookMatch columns:", df_lm.columns.tolist())
    for col in df_lm.columns:
        val = df_lm.iloc[0][col]
        val_str = str(val)[:100] if not isinstance(val, (bytes, bytearray, dict)) else f"<{type(val).__name__}>"
        print(f"  {col}: {val_str}")
except Exception as e:
    print("LookMatch inspect error:", e)

print("\n=== 3. Inspecting H&M Articles & Images Parquet ===")
try:
    hm_art_file = hf_hub_download(repo_id="dinhlnd1610/HM-Personalized-Fashion-Recommendations", filename="articles/train-00000-of-00001.parquet", repo_type="dataset")
    hm_meta = pq.read_metadata(hm_art_file)
    print("HM Articles num rows:", hm_meta.num_rows)
    hm_table = pq.read_table(hm_art_file)
    df_hm_art = hm_table.to_pandas().head(5)
    print("HM Articles columns:", df_hm_art.columns.tolist())
    print("HM Articles row 0:", df_hm_art.iloc[0].to_dict())
    
    # Check H&M image dataset
    hm_img_file = hf_hub_download(repo_id="tomytjandra/h-and-m-fashion-caption", filename="data/train-00000-of-00016.parquet", repo_type="dataset")
    hm_img_meta = pq.read_metadata(hm_img_file)
    print("HM Images shard 0 rows:", hm_img_meta.num_rows)
    hm_img_table = pq.read_table(hm_img_file)
    df_hm_img = hm_img_table.to_pandas().head(2)
    print("HM Images columns:", df_hm_img.columns.tolist())
    print("HM Images row 0 text:", df_hm_img.iloc[0]['text'])
except Exception as e:
    print("HM inspect error:", e)
