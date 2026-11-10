"""BO2 — Phase 5.2: Inspect Local H&M Shard 0 for Footwear Candidates."""
import os
import sys
import re
from collections import Counter
import pyarrow.parquet as pq
from dotenv import load_dotenv

sys.path.insert(0, os.path.abspath("."))
load_dotenv(".env.bo2")
load_dotenv(".env")

from ai.stylist_bo2.ingest_catalog_v3_bo2 import load_hm_metadata_lookup_bo2

shard_path = r"C:\Users\PC\.cache\huggingface\hub\datasets--tomytjandra--h-and-m-fashion-caption\snapshots\2083a7e30878af2993632b2fc3565ed4a2159534\data\train-00000-of-00016.parquet"

def inspect_shard_shoes():
    print(f"Reading H&M parquet table from {shard_path}...")
    tbl = pq.read_table(shard_path)
    df_captions = tbl.to_pandas()
    print(f"Total rows in shard 0: {len(df_captions)}")
    print(f"Columns: {df_captions.columns.tolist()}")

    print("\nBuilding H&M metadata lookup...")
    desc_lookup = load_hm_metadata_lookup_bo2()

    adult_shoes = []
    children_shoes = []
    unmatched_shoes = []

    shoe_kws = ["shoe", "shoes", "boot", "boots", "sneaker", "sneakers", "loafer", "loafers", 
                "heel", "heels", "pump", "pumps", "wedge", "wedges", "sandal", "sandals", 
                "flat", "flats", "mule", "mules", "ballerina", "ballerinas", "slipper", "slippers"]

    for idx, r in df_captions.iterrows():
        txt = str(r.get("text", "")).strip().lower()
        clean_txt = re.sub(r"[^a-z0-9 ]", "", txt)
        matched_art = desc_lookup.get(clean_txt)

        if matched_art:
            pg = str(matched_art.get("product_group_name", "") or "")
            if pg == "Shoes":
                idx_grp = str(matched_art.get("index_group_name", "") or "")
                aid = matched_art.get("article_id")
                pt = str(matched_art.get("product_type_name", "") or "")
                name = str(matched_art.get("prod_name", "") or pt)
                col = str(matched_art.get("colour_group_name", "") or "Black")
                img_data = r.get("image")
                
                shoe_info = {
                    "article_id": aid,
                    "prod_name": name,
                    "product_type": pt,
                    "index_group": idx_grp,
                    "colour": col,
                    "caption_row": idx,
                    "has_image": img_data is not None,
                }
                if idx_grp in ("Baby/Children", "Baby"):
                    children_shoes.append(shoe_info)
                else:
                    adult_shoes.append(shoe_info)
        else:
            words = [w.strip(",.()[]") for w in txt.split()]
            if any(k in words for k in shoe_kws):
                if not any(np in txt for np in ("bootcut", "flat front", "shoe care", "flat pouch")):
                    unmatched_shoes.append((idx, txt[:60]))

    print(f"\nResults in Shard 0 alone:")
    print(f"  Adult Shoes matched with official H&M metadata: {len(adult_shoes)}")
    print(f"  Children Shoes: {len(children_shoes)}")
    print(f"  Unmatched text matching shoe keywords: {len(unmatched_shoes)}")

    # Analyze adult shoes
    types = Counter(s['product_type'] for s in adult_shoes)
    print(f"\nAdult Shoes by Product Type ({len(adult_shoes)} total):")
    for t, cnt in types.most_common():
        print(f"    {t:20s}: {cnt}")

    demos = Counter(s['index_group'] for s in adult_shoes)
    print(f"\nAdult Shoes by Demographic:")
    for d, cnt in demos.items():
        print(f"    {d:20s}: {cnt}")

    colors = Counter(s['colour'] for s in adult_shoes)
    print(f"\nAdult Shoes by Color (Top 12):")
    for c, cnt in colors.most_common(12):
        print(f"    {c:20s}: {cnt}")

    print("\nSample Adult Shoes (First 25):")
    for i, s in enumerate(adult_shoes[:25]):
        print(f"  [{i+1:2d}] aid={s['article_id']} | {s['index_group']:12s} | {s['product_type']:16s} | {s['colour']:15s} | {s['prod_name']}")

if __name__ == "__main__":
    inspect_shard_shoes()

