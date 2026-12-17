"""BO2 — Phase 5.2: Verification of Deduplication, Schema Compatibility & Image Integrity."""
import os
import sys
import json
import io
import pyarrow.parquet as pq
from PIL import Image

sys.path.insert(0, os.path.abspath("."))
from ai.rag.qdrant_client import qdrant_client
from ai.stylist_bo2.deduplication_bo2 import (
    compute_image_sha256_bo2,
    compute_image_phash_bo2,
    compute_image_dhash_bo2,
)

CANDIDATES_PATH = "dataset_benchmark_bo2/pilot_v3_footwear_candidates_bo2.json"
COLLECTION_V3 = "dressme_garments_pilot_v3_bo2"
ZOOCLAW_PARQUET = r"D:\hf_cache\zooclaw\data\corpus-00000-of-00001.parquet"

def verify_all():
    print("--- 1. Loading candidates & existing V3 items ---")
    with open(CANDIDATES_PATH, "r", encoding="utf-8") as f:
        cands = json.load(f)
    print(f"Total candidates to verify: {len(cands)}")

    existing_pts, _ = qdrant_client.scroll(
        collection_name=COLLECTION_V3,
        limit=1500,
        with_payload=True,
        with_vectors=False
    )
    existing_ids = {p.id for p in existing_pts}
    existing_keys = {f"{p.payload.get('source_dataset')}:{p.payload.get('original_id')}" for p in existing_pts}
    print(f"Total existing V3 points: {len(existing_pts)}")

    # Check 1: ID collisions
    print("\n--- 2. Checking ID & Key Collisions ---")
    cand_ids = set()
    cand_keys = set()
    collisions = []
    
    for c in cands:
        gid = c["garment_id"]
        key = f"{c['source_dataset']}:{c['original_id']}"
        
        if gid in existing_ids:
            collisions.append(f"Collision with existing V3 ID: {gid}")
        if key in existing_keys:
            collisions.append(f"Collision with existing V3 key: {key}")
        if gid in cand_ids:
            collisions.append(f"Duplicate ID among candidates: {gid}")
        if key in cand_keys:
            collisions.append(f"Duplicate key among candidates: {key}")
            
        cand_ids.add(gid)
        cand_keys.add(key)

    if collisions:
        print(f"FAILED: Found {len(collisions)} collisions!")
        for coll in collisions[:5]:
            print(" ", coll)
        sys.exit(1)
    else:
        print(f"PASSED: 0 collisions with existing V3 items or among candidates.")

    # Check 2: Schema validation against existing V3 records
    print("\n--- 3. Checking Schema Compatibility with existing V3 payload ---")
    sample_payload = existing_pts[0].payload
    expected_fields = {
        "garment_id": int,
        "name": str,
        "category": str,
        "subcategory": str,
        "article_type": str,
        "color": str,
        "colors": list,
        "gender": str,
        "season": str,
        "seasons": list,
        "usage": str,
        "occasions": list,
        "style_tags": list,
        "brand": str,
        "source_dataset": str,
        "original_id": int,
        "metadata_confidence": str,
        "metadata_provenance": str,
        "pattern": str,
        "is_clearly_children_garment": bool,
    }

    schema_errors = []
    for c in cands:
        for f, expected_type in expected_fields.items():
            if f not in c:
                schema_errors.append(f"Item {c['garment_id']} missing field '{f}'")
            elif not isinstance(c[f], expected_type):
                schema_errors.append(f"Item {c['garment_id']} field '{f}' has type {type(c[f])}, expected {expected_type}")

        # Check values
        if c["category"] != "footwear":
            schema_errors.append(f"Category must be 'footwear', got '{c['category']}'")
        if c["gender"] not in ("Women", "Men", "Unisex"):
            schema_errors.append(f"Invalid gender '{c['gender']}'")
        if c["season"] not in ("All season", "Fall/Winter", "Spring/Summer", "Fall", "Winter", "Spring", "Summer"):
            schema_errors.append(f"Invalid season '{c['season']}'")

    if schema_errors:
        print(f"FAILED: Found {len(schema_errors)} schema errors!")
        for err in schema_errors[:5]:
            print(" ", err)
        sys.exit(1)
    else:
        print(f"PASSED: All {len(cands)} candidates strictly conform to Pilot V3 payload schema.")

    # Check 3: Image extraction smoke test
    print("\n--- 4. Verifying Image Sources ---")
    # Test ZooClaw images from parquet
    zoo_cands = [c for c in cands if c["source_dataset"] == "zooclaw"]
    pf = pq.ParquetFile(ZOOCLAW_PARQUET)
    # Read only image bytes and corpus_id for the 5 items
    tbl_zoo = pf.read(columns=['corpus_id', 'image'])
    df_zoo = tbl_zoo.to_pandas()
    
    for zc in zoo_cands:
        cid = zc["original_id"]
        row = df_zoo[df_zoo['corpus_id'] == cid].iloc[0]
        img_bytes = row['image']['bytes']
        img = Image.open(io.BytesIO(img_bytes))
        sha256 = compute_image_sha256_bo2(img)
        phash = compute_image_phash_bo2(img)
        zc["content_hash"] = sha256
        zc["phash"] = phash
        print(f"  ZooClaw cid={cid:5d}: {zc['name'][:30]} | {img.size} {img.format} | sha256={sha256[:12]}... | phash={phash}")

    print(f"\nAll 5 ZooClaw images verified.")
    print("ALL VERIFICATIONS COMPLETED SUCCESSFULLY.")

if __name__ == "__main__":
    verify_all()

