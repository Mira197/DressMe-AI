"""Inspect the genuine ZooClaw footwear items and extract images."""
import pyarrow.parquet as pq
import io
from PIL import Image

p = r"D:\hf_cache\zooclaw\data\corpus-00000-of-00001.parquet"
tbl = pq.read_table(p)
df = tbl.to_pandas()

zoo_candidates = [2906, 3440, 10686, 10965]

print("ZooClaw genuine shoe candidates:")
for cid in zoo_candidates:
    row = df[df['corpus_id'] == cid].iloc[0]
    img_struct = row['image']
    img_bytes = img_struct['bytes'] if isinstance(img_struct, dict) else row.get('bytes')
    title = row['title']
    cat = row['category']
    brand = row['brand']
    demo = row['demographic']
    
    if img_bytes:
        img = Image.open(io.BytesIO(img_bytes))
        print(f"  cid={cid}: {title} | brand={brand} | cat={cat} | demo={demo} | img_size={img.size}")
    else:
        print(f"  cid={cid}: {title} | NO BYTES")

