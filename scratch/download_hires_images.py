import duckdb, os, time, io
from PIL import Image

TARGET_IDS = [7193, 44581, 57139, 2629, 50784, 3391, 14869, 2049, 21173, 20232, 19342, 2288, 39727]
ids_str = ",".join(str(i) for i in TARGET_IDS)

out_dir = "scratch/phase2e_images/original_hires"
os.makedirs(out_dir, exist_ok=True)

con = duckdb.connect()
con.execute("INSTALL httpfs; LOAD httpfs;")
con.execute("SET allow_asterisks_in_http_paths = true;")

urls = [f"https://huggingface.co/datasets/benitomartin/fashion-product-images-small-900x1200/resolve/main/data/train-{i:05d}-of-00014.parquet" for i in range(14)]
urls_sql = "[" + ", ".join(f"'{u}'" for u in urls) + "]"

query = f"""
SELECT id, productDisplayName, image.bytes AS img_bytes
FROM read_parquet({urls_sql}, filename=true)
WHERE id IN ({ids_str})
"""

print(f"Retrieving high-res image bytes for {len(TARGET_IDS)} garments...")
t0 = time.time()
res = con.execute(query).fetchall()
print(f"Query completed in {time.time()-t0:.2f}s! Retrieved {len(res)} rows.")

retrieved = {}
for gid, name, img_bytes in res:
    img = Image.open(io.BytesIO(img_bytes))
    save_path = os.path.join(out_dir, f"{gid}.jpg")
    img.save(save_path, "JPEG", quality=95)
    file_size = os.path.getsize(save_path)
    retrieved[gid] = {
        "name": name,
        "width": img.width,
        "height": img.height,
        "mode": img.mode,
        "format": img.format,
        "file_size": file_size,
        "local_path": save_path
    }
    print(f"  [SAVED] {gid} | {name} | {img.width}x{img.height} | {file_size/1024:.1f} KB")

print("\nAll 13 garments saved successfully!")
