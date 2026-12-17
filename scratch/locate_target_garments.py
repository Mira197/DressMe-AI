import pyarrow.parquet as pq
from huggingface_hub import HfFileSystem
import json, time

TARGET_IDS = [7193, 44581, 57139, 2629, 50784, 3391, 14869, 2049, 21173, 20232, 19342, 2288, 39727]
target_set = set(TARGET_IDS)

fs = HfFileSystem()
files = sorted(fs.glob("datasets/benitomartin/fashion-product-images-small-900x1200/data/*.parquet"))

print(f"Finding exact location of {len(TARGET_IDS)} target garments across {len(files)} parquet files...")
t0 = time.time()
locations = {}

for pf in files:
    filename = pf.split("/")[-1]
    with fs.open(pf, "rb") as f:
        pfile = pq.ParquetFile(f)
        for rg_idx in range(pfile.metadata.num_row_groups):
            # Read only 'id' and 'productDisplayName' columns for this row group
            rg_table = pfile.read_row_group(rg_idx, columns=["id", "productDisplayName"])
            id_list = rg_table["id"].to_pylist()
            name_list = rg_table["productDisplayName"].to_pylist()
            
            for row_in_rg, (gid, name) in enumerate(zip(id_list, name_list)):
                if gid in target_set:
                    locations[gid] = {
                        "file": pf,
                        "filename": filename,
                        "row_group": rg_idx,
                        "row_in_rg": row_in_rg,
                        "name": name,
                    }
                    print(f"  [FOUND] ID {gid}: '{name}' in {filename} (RG {rg_idx}, Row {row_in_rg})")

print(f"\nCompleted in {time.time()-t0:.1f}s.")
print(f"Located {len(locations)}/{len(TARGET_IDS)} target garments:")
with open("scratch/target_hires_locations.json", "w") as out:
    json.dump(locations, out, indent=2)
print("Saved locations to scratch/target_hires_locations.json")
