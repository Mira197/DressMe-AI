"""BO2 — Phase 5.2: Stream and catalog footwear candidates from ZooClaw and H&M."""
import os
import sys
import re
import json
import glob
from collections import Counter
import pyarrow.parquet as pq
from datasets import load_dataset
from dotenv import load_dotenv

sys.path.insert(0, os.path.abspath("."))
load_dotenv(".env.bo2")
load_dotenv(".env")

from ai.stylist_bo2.ingest_catalog_v3_bo2 import load_hm_metadata_lookup_bo2

def discover_zooclaw_shoes(max_scan=15000):
    print(f"\n==========================================")
    print(f"Scanning ZooClaw corpus (up to {max_scan} items)...")
    print(f"==========================================")
    
    ds_zoo = load_dataset("srpone/zooclaw-fashion-eval", split="corpus", streaming=True)
    
    shoe_kws = ["shoe", "shoes", "boot", "boots", "sneaker", "sneakers", "loafer", "loafers", 
                "heel", "heels", "pump", "pumps", "wedge", "wedges", "sandal", "sandals", 
                "flat", "flats", "mule", "mules", "clog", "clogs", "oxford", "derby"]
    
    shoes_found = []
    
    for i, item in enumerate(ds_zoo):
        if i >= max_scan:
            break
            
        cid = item.get("corpus_id")
        cat_raw = str(item.get("category") or "").strip().lower()
        title = str(item.get("title") or "").strip()
        brand = str(item.get("brand") or "").strip()
        demographic = str(item.get("demographic") or "").strip().lower()
        img = item.get("image")
        
        title_l = title.lower()
        words = [w.strip(",.()[]") for w in title_l.split()]
        
        is_shoe = False
        match_reason = ""
        
        if cat_raw in ("shoes", "footwear", "sneakers", "boots"):
            is_shoe = True
            match_reason = f"cat={cat_raw}"
        elif any(k in words for k in shoe_kws):
            # Exclude known false positives
            if not any(np in title_l for np in ("bootcut", "flat front", "flat sheet", "flat clutch", "flat pack", "shoe care")):
                is_shoe = True
                match_reason = "title_kw"
                
        if is_shoe:
            has_img = img is not None
            img_size = img.size if has_img else None
            shoes_found.append({
                "corpus_id": cid,
                "title": title,
                "category_raw": cat_raw,
                "demographic": demographic,
                "brand": brand,
                "match_reason": match_reason,
                "has_image": has_img,
                "image_size": img_size
            })
            
    print(f"Scanned {i+1} ZooClaw items.")
    print(f"Found {len(shoes_found)} footwear items!")
    
    # Demographics
    demos = Counter(s['demographic'] for s in shoes_found)
    print(f"Demographics: {dict(demos)}")
    
    # Brands
    brands = Counter(s['brand'] for s in shoes_found)
    print(f"Top Brands: {brands.most_common(10)}")
    
    for s in shoes_found[:15]:
        print(f"  ID: {s['corpus_id']} | Demo: {s['demographic']} | Brand: {s['brand']} | Title: {s['title'][:40]} | Img: {s['has_image']} {s['image_size']}")
        
    return shoes_found

def discover_hm_shoes(max_scan=15000):
    print(f"\n==========================================")
    print(f"Scanning tomytjandra/h-and-m-fashion-caption (up to {max_scan} items)...")
    print(f"==========================================")
    
    desc_lookup = load_hm_metadata_lookup_bo2()
    ds_hm = load_dataset("tomytjandra/h-and-m-fashion-caption", split="train", streaming=True)
    
    shoe_kws = ["shoe", "shoes", "boot", "boots", "sneaker", "sneakers", "loafer", "loafers", 
                "heel", "heels", "pump", "pumps", "wedge", "wedges", "sandal", "sandals", 
                "flat", "flats", "mule", "mules", "ballerina", "ballerinas", "slipper", "slippers", "espadrille"]
    
    shoes_found = []
    
    for i, item in enumerate(ds_hm):
        if i >= max_scan:
            break
            
        txt = str(item.get("text", "")).strip().lower()
        clean_txt = re.sub(r"[^a-z0-9 ]", "", txt)
        matched_art = desc_lookup.get(clean_txt)
        
        is_shoe = False
        matched_meta = None
        
        if matched_art:
            pg = str(matched_art.get("product_group_name", "") or "")
            if pg == "Shoes":
                is_shoe = True
                matched_meta = matched_art
        else:
            # Check text
            words = [w.strip(",.()[]") for w in txt.split()]
            if any(k in words for k in shoe_kws):
                if not any(np in txt for np in ("bootcut", "flat front", "shoe care", "flat pouch")):
                    is_shoe = True
                    
        if is_shoe:
            img = item.get("image")
            has_img = img is not None
            img_size = img.size if has_img else None
            
            shoes_found.append({
                "index": i,
                "text": txt[:80],
                "matched_article": bool(matched_art),
                "article_id": matched_art.get("article_id") if matched_art else None,
                "prod_name": matched_art.get("prod_name") if matched_art else None,
                "product_type_name": matched_art.get("product_type_name") if matched_art else None,
                "index_group_name": matched_art.get("index_group_name") if matched_art else None,
                "colour_group_name": matched_art.get("colour_group_name") if matched_art else None,
                "has_image": has_img,
                "image_size": img_size
            })
            
    print(f"Scanned {i+1} H&M caption items.")
    print(f"Found {len(shoes_found)} footwear items! (With metadata match: {sum(1 for s in shoes_found if s['matched_article'])})")
    
    types = Counter(s['product_type_name'] for s in shoes_found if s['product_type_name'])
    print(f"Product Types: {dict(types)}")
    
    genders = Counter(s['index_group_name'] for s in shoes_found if s['index_group_name'])
    print(f"Index Groups (Demographics): {dict(genders)}")
    
    colors = Counter(s['colour_group_name'] for s in shoes_found if s['colour_group_name'])
    print(f"Colors: {dict(colors)}")
    
    for s in shoes_found[:15]:
        print(f"  Idx: {s['index']} | ArtID: {s['article_id']} | Type: {s['product_type_name']} | Grp: {s['index_group_name']} | Col: {s['colour_group_name']} | Name: {s['prod_name']} | Img: {s['has_image']} {s['image_size']}")
        
    return shoes_found

if __name__ == "__main__":
    zoo_shoes = discover_zooclaw_shoes(max_scan=15000)
    hm_shoes = discover_hm_shoes(max_scan=15000)

