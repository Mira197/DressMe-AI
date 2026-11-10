"""BO2 — Phase 5.2: Stream H&M Footwear from tomytjandra/h-and-m-fashion-caption."""
import os
import sys
import re
from collections import Counter
from datasets import load_dataset
from dotenv import load_dotenv

sys.path.insert(0, os.path.abspath("."))
load_dotenv(".env.bo2")
load_dotenv(".env")

from ai.stylist_bo2.ingest_catalog_v3_bo2 import load_hm_metadata_lookup_bo2

def search_hm_footwear(limit_to_find=80, max_scan=5000):
    print("1. Building H&M metadata lookup from local parquet...")
    desc_lookup = load_hm_metadata_lookup_bo2()
    
    print("\n2. Streaming tomytjandra/h-and-m-fashion-caption...")
    ds_hm = load_dataset("tomytjandra/h-and-m-fashion-caption", split="train", streaming=True)
    
    found_shoes = []
    scanned = 0
    
    for i, item in enumerate(ds_hm):
        scanned += 1
        txt = str(item.get("text", "")).strip().lower()
        clean_txt = re.sub(r"[^a-z0-9 ]", "", txt)
        matched_art = desc_lookup.get(clean_txt)
        
        if not matched_art:
            continue
            
        pg = str(matched_art.get("product_group_name", "") or "")
        if pg != "Shoes":
            continue
            
        idx_grp = str(matched_art.get("index_group_name", "") or "")
        if idx_grp in ("Baby/Children", "Baby"):
            continue
            
        aid = matched_art.get("article_id")
        pt = str(matched_art.get("product_type_name", "") or "")
        name = str(matched_art.get("prod_name", "") or pt)
        col = str(matched_art.get("colour_group_name", "") or "Black")
        img = item.get("image")
        
        found_shoes.append({
            "article_id": aid,
            "name": name,
            "product_type": pt,
            "index_group": idx_grp,
            "color": col,
            "has_image": img is not None,
            "image_size": img.size if img else None,
            "caption_index": i
        })
        
        print(f"[{len(found_shoes)}] row {i}: aid={aid} | {idx_grp} | {pt} | {col} | {name} | img={img.size if img else None}")
        
        if len(found_shoes) >= limit_to_find or i >= max_scan:
            break
            
    print(f"\nScanned {scanned} rows, found {len(found_shoes)} valid H&M adult shoes!")
    types = Counter(s['product_type'] for s in found_shoes)
    print(f"Types: {dict(types)}")
    genders = Counter(s['index_group'] for s in found_shoes)
    print(f"Demographics: {dict(genders)}")
    colors = Counter(s['color'] for s in found_shoes)
    print(f"Colors: {dict(colors)}")
    return found_shoes

if __name__ == "__main__":
    search_hm_footwear(limit_to_find=80, max_scan=5000)

