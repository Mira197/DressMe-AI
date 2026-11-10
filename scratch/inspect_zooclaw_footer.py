"""BO2 — Phase 5.2: Inspect ZooClaw corpus parquet metadata via fsspec."""
import fsspec
import pyarrow.parquet as pq

url = "https://huggingface.co/datasets/srpone/zooclaw-fashion-eval/resolve/main/data/corpus-00000-of-00001.parquet"
print(f"Opening remote parquet footer: {url}...")
with fsspec.open(url, "rb") as f:
    pf = pq.ParquetFile(f)
    print(f"Schema: {pf.schema_arrow}")
    print(f"Number of row groups: {pf.num_row_groups}")
    print(f"Total rows: {pf.metadata.num_rows}")
    print(f"Serialized size: {pf.metadata.serialized_size}")

