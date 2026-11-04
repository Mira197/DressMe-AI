import pyarrow.parquet as pq
import sys

TARGET_IDS = {7193, 44581, 57139, 2629, 50784, 3391, 14869, 2049, 21173, 20232, 19342, 2288, 39727}

try:
    from huggingface_hub import HfFileSystem
    fs = HfFileSystem()
    print("HfFileSystem initialized successfully")
    
    # List files in the dataset
    parquet_files = fs.glob("datasets/benitomartin/fashion-product-images-small-900x1200/data/*.parquet")
    print(f"Found {len(parquet_files)} parquet files")
    
    # Read only 'id' column across parquet files to map IDs to files
    matches = {}
    for pf in sorted(parquet_files):
        print(f"Scanning {pf} for target IDs...")
        # Open file via fs and read ONLY 'id' column
        with fs.open(pf, "rb") as f:
            table = pq.read_table(f, columns=["id"])
            ids = table["id"].to_pylist()
            found = set(ids).intersection(TARGET_IDS)
            if found:
                print(f"  -> Found IDs in {pf}: {found}")
                for gid in found:
                    idx = ids.index(gid)
                    matches[gid] = {"file": pf, "row_idx": idx}
                    
    print(f"\nTotal matches found: {len(matches)}/{len(TARGET_IDS)}")
    print(matches)

except Exception as e:
    print(f"Error: {e}")
    import traceback
    traceback.print_exc()
