import urllib.request, struct, json
import pyarrow.parquet as pq
from huggingface_hub import HfFileSystem

TARGET_IDS = [7193, 44581, 57139, 2629, 50784, 3391, 14869, 2049, 21173, 20232, 19342, 2288, 39727]

fs = HfFileSystem()
files = sorted(fs.glob("datasets/benitomartin/fashion-product-images-small-900x1200/data/*.parquet"))

print(f"Checking parquet footers for {len(files)} files...")
for pf in files:
    with fs.open(pf, "rb") as f:
        meta = pq.ParquetFile(f).metadata
        num_rows = meta.num_rows
        # Check row group statistics for 'id'
        rg_stats = []
        for rg_idx in range(meta.num_row_groups):
            rg = meta.row_group(rg_idx)
            # Find column 'id'
            for col_idx in range(rg.num_columns):
                col = rg.column(col_idx)
                if col.path_in_schema == "id":
                    if col.statistics and col.statistics.has_min_max:
                        rg_stats.append((col.statistics.min, col.statistics.max))
        print(f"{pf.split('/')[-1]}: {num_rows} rows, ID ranges: {rg_stats}")
