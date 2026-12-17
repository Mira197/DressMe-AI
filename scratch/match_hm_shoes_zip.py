"""Cross-reference 99,561 H&M images with H&M articles metadata for Shoes."""
import zipfile
import fsspec
import pyarrow.parquet as pq
import pandas as pd
from collections import Counter

url = "https://huggingface.co/datasets/stephenhoang/hm-fashion-images-demo/resolve/main/hm_images_50k_optimized.zip"
print(f"Reading zip file list from {url}...")
with fsspec.open(url, "rb") as f:
    zf = zipfile.ZipFile(f)
    names = zf.namelist()

print(f"Total images in H&M zip: {len(names)}")
# Extract article_id as int
zip_article_ids = set()
name_map = {}
for n in names:
    base = n.split(".")[0].lstrip("0")
    if base.isdigit():
        aid = int(base)
        zip_article_ids.add(aid)
        name_map[aid] = n

print(f"Parsed {len(zip_article_ids)} unique article IDs.")

# Load H&M articles metadata
hm_art_path = r"C:\Users\PC\.cache\huggingface\hub\datasets--dinhlnd1610--HM-Personalized-Fashion-Recommendations\snapshots\c335faf3386d3c760997c37ba4cc1b0d90265c1f\articles\train-00000-of-00001.parquet"
df_art = pq.read_table(hm_art_path).to_pandas()

# Filter for Shoes
shoes_df = df_art[df_art['product_group_name'] == 'Shoes']
print(f"Total Shoes in official H&M catalog: {len(shoes_df)}")

# Intersect with available images
available_shoes = shoes_df[shoes_df['article_id'].isin(zip_article_ids)]
print(f"\n==========================================")
print(f"TOTAL AUTHENTIC H&M SHOES WITH IMAGES: {len(available_shoes)}")
print(f"==========================================")

# Exclude Children / Baby
adult_shoes = available_shoes[~available_shoes['index_group_name'].isin(['Baby/Children', 'Baby'])]
print(f"ADULT H&M SHOES WITH IMAGES: {len(adult_shoes)}")

print("\nAdult Shoes by Demographic / Gender:")
print(adult_shoes['index_group_name'].value_counts())

print("\nAdult Shoes by Product Type:")
print(adult_shoes['product_type_name'].value_counts())

print("\nAdult Shoes by Color (Top 12):")
print(adult_shoes['colour_group_name'].value_counts().head(12))

print("\nSample 25 Women's Adult Shoes with accessible images:")
ladies_shoes = adult_shoes[adult_shoes['index_group_name'] == 'Ladieswear']
for i, (_, r) in enumerate(ladies_shoes.head(25).iterrows()):
    aid = r['article_id']
    pt = r['product_type_name']
    col = r['colour_group_name']
    name = r['prod_name']
    fname = name_map[aid]
    print(f"  [{i+1:2d}] aid={aid:9d} | file={fname} | {pt:16s} | {col:15s} | {name}")

