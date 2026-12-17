"""BO2 — Phase 5.2: Audit Existing Footwear in Pilot V3 (dressme_garments_pilot_v3_bo2)."""
import os
import sys
sys.path.insert(0, os.path.abspath("."))
from collections import Counter
from dotenv import load_dotenv

load_dotenv(".env.bo2")
load_dotenv(".env")

from ai.rag.qdrant_client import qdrant_client

COLLECTION_V3 = "dressme_garments_pilot_v3_bo2"

def audit_v3_footwear():
    print(f"--- Scrolling all points from {COLLECTION_V3} ---")
    points, _ = qdrant_client.scroll(
        collection_name=COLLECTION_V3,
        limit=1500,
        with_payload=True,
        with_vectors=True
    )
    print(f"Total points retrieved: {len(points)}")

    # 1. Check existing footwear items
    footwear_items = []
    # 2. Check for potentially misclassified footwear items in other categories
    shoe_keywords = [
        "shoe", "shoes", "boot", "boots", "sneaker", "sneakers", "trainer", "trainers",
        "loafer", "loafers", "heel", "heels", "pump", "pumps", "wedge", "wedges",
        "sandal", "sandals", "flat", "flats", "mule", "mules", "clog", "clogs",
        "slipper", "slippers", "espadrille", "derby", "oxford"
    ]

    misclassified_candidates = []

    for pt in points:
        payload = pt.payload or {}
        cat = str(payload.get("category", "")).lower()
        subcat = str(payload.get("subcategory", "")).lower()
        atype = str(payload.get("article_type", "")).lower()
        name = str(payload.get("name", "")).lower()

        if cat == "footwear":
            footwear_items.append((pt.id, payload, len(pt.vector) if pt.vector else 0))
        else:
            # Check if any shoe keyword is in subcategory, article_type, or name
            combined_text = f"{subcat} {atype} {name}"
            # Avoid false positives like "bootcut" in jeans
            cleaned_words = [w.strip(",.()[]") for w in combined_text.split()]
            for kw in shoe_keywords:
                if kw in cleaned_words:
                    misclassified_candidates.append((pt.id, cat, atype, payload.get("name"), kw))
                    break

    print(f"\n1. Footwear Category Count: {len(footwear_items)}")
    for fid, p, v_len in footwear_items:
        print(f"  - ID: {fid}")
        print(f"    Name: {p.get('name')}")
        print(f"    Category: {p.get('category')} | Subcategory: {p.get('subcategory')} | Article Type: {p.get('article_type')}")
        print(f"    Gender: {p.get('gender')} | Color: {p.get('color')} | Colors: {p.get('colors')}")
        print(f"    Season: {p.get('season')} | Seasons: {p.get('seasons')}")
        print(f"    Occasions: {p.get('occasions')} | Usage: {p.get('usage')} | Style Tags: {p.get('style_tags')}")
        print(f"    Source: {p.get('source_dataset')} | Original ID: {p.get('original_id')}")
        print(f"    Image URL: {p.get('image_url')}")
        print(f"    Vector Dim: {v_len}D")

    print(f"\n2. Potential Misclassified Footwear in Other Categories ({len(misclassified_candidates)}):")
    for mid, cat, atype, mname, kw in misclassified_candidates[:20]:
        print(f"  - ID: {mid} | Current Cat: {cat} | Article Type: {atype} | Matched KW: '{kw}' | Name: {mname}")

    # Inspect full category distribution
    cats = Counter(pt.payload.get("category") for pt in points)
    print(f"\n3. Overall Category Distribution: {dict(cats)}")

if __name__ == "__main__":
    audit_v3_footwear()
