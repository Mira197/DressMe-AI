"""BO2 — Phase 5.2: Check Footwear availability in ZooClaw corpus and H&M caption dataset."""
import os
import sys
from collections import Counter
from datasets import load_dataset
from dotenv import load_dotenv

load_dotenv(".env.bo2")
load_dotenv(".env")

def check_zooclaw_shoes():
    print("--- Checking ZooClaw corpus for shoes ---")
    try:
        ds_zoo = load_dataset("srpone/zooclaw-fashion-eval", split="corpus")
        print(f"Total ZooClaw corpus items: {len(ds_zoo)}")
        
        # Check categories
        cats = Counter(ds_zoo['category'])
        print(f"ZooClaw categories: {dict(cats)}")

        # Search for shoes by category and by title
        shoe_kws = ["shoe", "boots", "boot", "sneaker", "sneakers", "loafer", "loafers", "heel", "heels", "pump", "pumps", "wedge", "wedges", "sandal", "sandals", "flat", "flats", "mule", "mules"]
        
        shoes_by_cat = []
        shoes_by_title = []
        
        for idx, row in enumerate(ds_zoo):
            cat = str(row.get("category", "")).lower()
            title = str(row.get("title", "")).lower()
            t_words = [w.strip(",.()[]") for w in title.split()]
            
            if cat in ("shoes", "footwear", "sneakers", "boots"):
                shoes_by_cat.append((idx, row.get("corpus_id"), row.get("title"), row.get("category"), row.get("demographic"), row.get("brand")))
            elif any(k in t_words for k in shoe_kws):
                # Avoid non-shoes like "bootcut jeans" or "flat sheet"
                if not any(non_s in title for non_s in ("bootcut", "flat front", "flat sheet", "flat clutch", "flat pack")):
                    shoes_by_title.append((idx, row.get("corpus_id"), row.get("title"), row.get("category"), row.get("demographic"), row.get("brand")))
        
        print(f"\nZooClaw shoes found by category: {len(shoes_by_cat)}")
        for s in shoes_by_cat[:10]:
            print(f"  {s}")
            
        print(f"\nZooClaw shoes found by title keywords: {len(shoes_by_title)}")
        for s in shoes_by_title[:10]:
            print(f"  {s}")
            
    except Exception as e:
        print(f"Error checking ZooClaw: {e}")

def check_hm_caption_shoes():
    print("\n--- Checking tomytjandra/h-and-m-fashion-caption for shoes ---")
    try:
        # Load dataset
        ds_hm = load_dataset("tomytjandra/h-and-m-fashion-caption", split="train")
        print(f"Total H&M fashion-caption items: {len(ds_hm)}")
        
        shoe_kws = ["shoe", "shoes", "boots", "boot", "sneakers", "sneaker", "sandals", "sandal", "pumps", "pump", "heels", "heel", "loafers", "loafer", "ballerinas", "ballerina", "wedges", "wedge", "slippers", "slipper", "flats", "mules"]
        
        shoes_found = []
        for idx, row in enumerate(ds_hm):
            txt = str(row.get("text", "")).lower()
            words = [w.strip(",.()[]") for w in txt.split()]
            if any(k in words for k in shoe_kws):
                if not any(non_s in txt for non_s in ("bootcut", "flat front", "shoe care", "flat pouch")):
                    shoes_found.append((idx, txt[:70], row.get("image") is not None))
                    
        print(f"H&M caption items matching shoe keywords: {len(shoes_found)}")
        has_imgs = sum(1 for _, _, has_img in shoes_found if has_img)
        print(f"Items with valid PIL Image: {has_imgs}")
        for s in shoes_found[:15]:
            print(f"  [{s[0]}] {s[1]} | Image: {s[2]}")
            
    except Exception as e:
        print(f"Error checking H&M fashion-caption: {e}")

if __name__ == "__main__":
    check_zooclaw_shoes()
    check_hm_caption_shoes()

