import duckdb, os, time, io, json
from PIL import Image

OUT_DIR = "scratch/phase2e_images/original_hires"
os.makedirs(OUT_DIR, exist_ok=True)

# 11 garments in shard 0, 2 garments in shard 1
SHARD_MAPPING = {
    0: [44581, 2288, 7193, 14869, 3391, 2049, 21173, 39727, 2629, 50784, 19342],
    1: [57139, 20232]
}

con = duckdb.connect()
con.execute("INSTALL httpfs; LOAD httpfs;")

retrieved = {}
t_start = time.time()

for shard_idx, target_ids in SHARD_MAPPING.items():
    ids_sql = ",".join(str(i) for i in target_ids)
    shard_url = f"https://huggingface.co/datasets/benitomartin/fashion-product-images-small-900x1200/resolve/main/data/train-{shard_idx:05d}-of-00014.parquet"
    
    print(f"\n[Shard {shard_idx}] Querying {len(target_ids)} garments from train-{shard_idx:05d}...")
    t0 = time.time()
    
    query = f"""
    SELECT id, productDisplayName, gender, masterCategory, subCategory, articleType, baseColour, season, year, usage, image.bytes AS img_bytes
    FROM read_parquet('{shard_url}')
    WHERE id IN ({ids_sql})
    """
    
    rows = con.execute(query).fetchall()
    print(f"  Shard {shard_idx} retrieved {len(rows)} rows in {time.time()-t0:.2f}s")
    
    for row in rows:
        gid = row[0]
        name = row[1]
        gender = row[2]
        master_cat = row[3]
        sub_cat = row[4]
        article_type = row[5]
        base_colour = row[6]
        season = row[7]
        year = row[8]
        usage = row[9]
        img_bytes = row[10]
        
        img = Image.open(io.BytesIO(img_bytes))
        save_path = os.path.join(OUT_DIR, f"{gid}.jpg")
        img.save(save_path, "JPEG", quality=95)
        file_size = os.path.getsize(save_path)
        
        retrieved[str(gid)] = {
            "garment_id": gid,
            "productDisplayName": name,
            "gender": gender,
            "masterCategory": master_cat,
            "subCategory": sub_cat,
            "articleType": article_type,
            "baseColour": base_colour,
            "season": season,
            "year": year,
            "usage": usage,
            "hires_width": img.width,
            "hires_height": img.height,
            "hires_mode": img.mode,
            "hires_format": img.format,
            "hires_file_size_bytes": file_size,
            "hires_local_path": save_path.replace("\\", "/"),
            "source_parquet_shard": shard_idx
        }
        print(f"    Saved {gid}: '{name}' ({img.width}x{img.height}, {file_size/1024:.1f} KB)")

print(f"\nAll {len(retrieved)}/13 garments successfully retrieved and saved in {time.time()-t_start:.2f}s!")

# Save complete metadata
with open("scratch/phase2e_retrieval_metadata.json", "w", encoding="utf-8") as f:
    json.dump(retrieved, f, indent=2)
print("Metadata saved to scratch/phase2e_retrieval_metadata.json")
