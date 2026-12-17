"""BO2 — Phase 5.2: In-depth Footwear Analysis of ZooClaw & Lightweight H&M Check."""
import os
import sys
import re
import json
from collections import Counter
import pyarrow.parquet as pq
import pandas as pd
from dotenv import load_dotenv

sys.path.insert(0, os.path.abspath("."))
load_dotenv(".env.bo2")
load_dotenv(".env")

from ai.rag.qdrant_client import qdrant_client
from ai.stylist_bo2.metadata_validator_bo2 import is_children_garment_bo2

ZOOCLAW_PARQUET = r"D:\hf_cache\zooclaw\data\corpus-00000-of-00001.parquet"
COLLECTION_V3 = "dressme_garments_pilot_v3_bo2"

SHOE_KEYWORDS = [
    "shoe", "shoes", "boot", "boots", "sneaker", "sneakers", "loafer", "loafers",
    "heel", "heels", "pump", "pumps", "wedge", "wedges", "sandal", "sandals",
    "flat", "flats", "mule", "mules", "clog", "clogs", "oxford", "oxfords",
    "derby", "espadrille", "espadrilles", "slide", "slides", "bootie", "booties",
    "ballerina", "ballerinas", "slipper", "slippers"
]

FALSE_POSITIVE_TERMS = [
    "bootcut", "boot cut", "flat front", "flat sheet", "flat clutch", "flat pack",
    "flat pouch", "shoe care", "slide belt", "slide buckle", "slide ring",
    "hair slide", "curling boot", "garter"
]

def load_v3_existing_ids():
    """Load existing V3 original_ids and stable garment_ids for deduplication."""
    records, _ = qdrant_client.scroll(
        collection_name=COLLECTION_V3,
        limit=1500,
        with_payload=True,
        with_vectors=False
    )
    v3_ids = set()
    v3_orig_ids = {}
    for r in records:
        v3_ids.add(r.id)
        src = r.payload.get("source_dataset")
        orig = r.payload.get("original_id")
        if src and orig is not None:
            v3_orig_ids[f"{src}:{orig}"] = r.id
    return v3_ids, v3_orig_ids

def analyze_zooclaw():
    print(f"=== 1. ANALYZING ZOOCLAW CORPUS ({ZOOCLAW_PARQUET}) ===")
    pf = pq.ParquetFile(ZOOCLAW_PARQUET)
    # Read only metadata columns for speed and zero memory bloat
    tbl = pf.read(columns=['corpus_id', 'title', 'category', 'brand', 'demographic'])
    df = tbl.to_pandas()
    print(f"Total rows in ZooClaw corpus: {len(df)}")
    print(f"Raw categories in ZooClaw:\n{df['category'].value_counts()}\n")
    print(f"Demographics in ZooClaw:\n{df['demographic'].value_counts()}\n")

    v3_ids, v3_orig_ids = load_v3_existing_ids()
    print(f"Loaded {len(v3_ids)} existing V3 items for deduplication checking.")

    candidates = []

    for idx, row in df.iterrows():
        cid = int(row['corpus_id'])
        title = str(row['title'] or "").strip()
        cat = str(row['category'] or "").strip().lower()
        brand = str(row['brand'] or "").strip()
        demo = str(row['demographic'] or "").strip().lower()

        title_lower = title.lower()
        words = [w.strip(",.()[]\"'") for w in title_lower.split()]

        # Check if shoe
        is_shoe = False
        detection_reason = ""
        if cat in ('shoes', 'footwear', 'sneakers', 'boots'):
            is_shoe = True
            detection_reason = f"cat:{cat}"
        elif any(kw in words for kw in SHOE_KEYWORDS):
            if not any(fp in title_lower for fp in FALSE_POSITIVE_TERMS):
                is_shoe = True
                detection_reason = "title_kw"

        if not is_shoe:
            continue

        # Check if already in V3
        is_in_v3 = f"zooclaw:{cid}" in v3_orig_ids or (900_000_000 + cid) in v3_ids

        # Check children status
        is_child, child_reasons = is_children_garment_bo2(title, brand)
        if demo in ('kids', 'teen', 'toddler', 'baby'):
            is_child = True
            child_reasons = child_reasons or ["demographic_kids_or_teen"]

        # Gender mapping
        if "women" in demo or "ladies" in demo or "girl" in demo or "female" in demo:
            gender = "Women"
        elif "men" in demo or "male" in demo:
            gender = "Men"
        else:
            # Check title for gender clues
            if any(w in words for w in ("women", "womens", "women's", "ladies", "lady", "girl")):
                gender = "Women"
            elif any(w in words for w in ("men", "mens", "men's", "boy", "gentlemen")):
                gender = "Men"
            else:
                gender = "Unisex"

        # Determine article_type
        article_type = "shoes"
        for kw in ("sneakers", "sneaker", "boots", "boot", "loafers", "loafer", "heels", "heel",
                   "pumps", "pump", "wedges", "wedge", "sandals", "sandal", "mules", "mule",
                   "flats", "flat", "clogs", "clog", "oxfords", "oxford", "derby", "espadrilles",
                   "espadrille", "slides", "slide", "slippers", "slipper", "bootie", "booties"):
            if kw in words or kw in title_lower:
                # Normalize plural to singular canonical
                singular_map = {
                    "sneakers": "sneakers", "sneaker": "sneakers",
                    "boots": "boots", "boot": "boots",
                    "booties": "boots", "bootie": "boots",
                    "loafers": "loafers", "loafer": "loafers",
                    "heels": "heels", "heel": "heels",
                    "pumps": "pumps", "pump": "pumps",
                    "wedges": "wedge", "wedge": "wedge",
                    "sandals": "sandals", "sandal": "sandals",
                    "mules": "mules", "mule": "mules",
                    "flats": "flats", "flat": "flats",
                    "oxfords": "oxfords", "oxford": "oxfords",
                    "derby": "oxfords",
                    "clogs": "clogs", "clog": "clogs",
                    "espadrilles": "espadrilles", "espadrille": "espadrilles",
                    "slides": "sandals", "slide": "sandals",
                    "slippers": "slippers", "slipper": "slippers"
                }
                article_type = singular_map.get(kw, kw)
                break

        candidates.append({
            "corpus_id": cid,
            "title": title,
            "raw_category": cat,
            "brand": brand,
            "raw_demographic": demo,
            "gender": gender,
            "article_type": article_type,
            "is_in_v3": is_in_v3,
            "is_child": is_child,
            "child_reasons": child_reasons,
            "detection_reason": detection_reason
        })

    cand_df = pd.DataFrame(candidates)
    print(f"TOTAL FOOTWEAR MATCHES IN ZOOCLAW: {len(cand_df)}")
    print(f"Already in V3: {cand_df['is_in_v3'].sum()}")
    print(f"Children items: {cand_df['is_child'].sum()}")

    # Valid fresh adult shoes
    valid_adult = cand_df[(~cand_df['is_in_v3']) & (~cand_df['is_child'])]
    print(f"\nVALID FRESH ADULT FOOTWEAR CANDIDATES: {len(valid_adult)}")
    print("\nBy Gender:")
    print(valid_adult['gender'].value_counts())
    print("\nBy Article Type:")
    print(valid_adult['article_type'].value_counts())
    print("\nTop Brands:")
    print(valid_adult['brand'].value_counts().head(12))

    print("\nSample Valid Women's Footwear Candidates (First 20):")
    women_sample = valid_adult[valid_adult['gender'] == 'Women']
    for idx, (_, r) in enumerate(women_sample.head(20).iterrows()):
        print(f"  [{idx+1:2d}] cid={r['corpus_id']:5d} | {r['article_type']:12s} | {r['brand']:15s} | {r['title']}")

    print("\nSample Valid Unisex / Men's Candidates (First 10):")
    other_sample = valid_adult[valid_adult['gender'] != 'Women']
    for idx, (_, r) in enumerate(other_sample.head(10).iterrows()):
        print(f"  [{idx+1:2d}] cid={r['corpus_id']:5d} | {r['gender']:6s} | {r['article_type']:12s} | {r['brand']:15s} | {r['title']}")

    return valid_adult

if __name__ == "__main__":
    analyze_zooclaw()

