import duckdb, time, os, io
from PIL import Image

con = duckdb.connect()
con.execute("INSTALL httpfs; LOAD httpfs;")

url_0 = "https://huggingface.co/datasets/benitomartin/fashion-product-images-small-900x1200/resolve/main/data/train-00000-of-00014.parquet"

query = f"""
SELECT id, productDisplayName, image.bytes AS img_bytes
FROM read_parquet('{url_0}')
WHERE id IN (2288, 2049)
"""

print("Testing direct extraction from train-00000...")
t0 = time.time()
rows = con.execute(query).fetchall()
print(f"Extraction completed in {time.time()-t0:.2f}s!")

for gid, name, img_bytes in rows:
    img = Image.open(io.BytesIO(img_bytes))
    print(f"  ID {gid}: '{name}' | size={img.size} | mode={img.mode} | bytes={len(img_bytes)}")
