import duckdb
import time

TARGET_IDS = [7193, 44581, 57139, 2629, 50784, 3391, 14869, 2049, 21173, 20232, 19342, 2288, 39727]
ids_str = ",".join(str(i) for i in TARGET_IDS)

print(f"Connecting duckdb and querying {len(TARGET_IDS)} target IDs...")
t0 = time.time()

con = duckdb.connect()
con.execute("INSTALL httpfs; LOAD httpfs;")
con.execute("SET allow_asterisks_in_http_paths = true;")

urls = [f"https://huggingface.co/datasets/benitomartin/fashion-product-images-small-900x1200/resolve/main/data/train-{i:05d}-of-00014.parquet" for i in range(14)]
urls_sql = "[" + ", ".join(f"'{u}'" for u in urls) + "]"

import pandas as pd
pd.set_option('display.max_columns', None)
pd.set_option('display.max_rows', None)
pd.set_option('display.max_colwidth', None)
pd.set_option('display.width', 1000)

query = f"""
SELECT id, productDisplayName, filename
FROM read_parquet({urls_sql}, filename=true)
WHERE id IN ({ids_str})
"""

df = con.execute(query).fetchdf()
print(f"Query completed in {time.time()-t0:.2f}s!")
print(f"Found {len(df)}/{len(TARGET_IDS)} items:")
print(df)
df.to_json("scratch/target_duckdb_matches.json", orient="records", indent=2)
print("Saved to scratch/target_duckdb_matches.json")
