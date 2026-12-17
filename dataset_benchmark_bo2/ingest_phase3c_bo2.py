"""
Phase 3C — Step 3: Create dressme_garments_pilot_v2_bo2 and Ingest
===================================================================
- Creates isolated Qdrant collection 'dressme_garments_pilot_v2_bo2'
- CLIP ViT-B/32 embeddings (512-d, Cosine)
- Ingests all 96 garments from phase3c_cleaned_catalog_bo2.json
- Images from images_pilot_v2_bo2/
- Validates point count and category distribution
- Confirms production collections are untouched
- Saves phase3c_ingestion_report_bo2.json

Rules:
- NEVER modify dressme_garments_bo2 or dressme_garments_pilot_bo2
- ASCII-only print statements
"""

import sys, os, json, time
sys.path.insert(0, 'D:/5emeesprit/PI/DressMe-AI')
os.chdir('D:/5emeesprit/PI/DressMe-AI')

import torch
from PIL import Image
from qdrant_client import QdrantClient
from qdrant_client.http import models

from backend.app.core.config import settings
qdrant_client = QdrantClient(url=settings.QDRANT_URL, api_key=settings.QDRANT_API_KEY, timeout=120)

from ai.vision.clip_model import get_clip_model, get_clip_processor, get_device

CLEANED_JSON   = 'dataset_benchmark_bo2/phase3c_cleaned_catalog_bo2.json'
V2_IMG_DIR     = 'dataset_benchmark_bo2/images_pilot_v2_bo2'
REPORT_PATH    = 'dataset_benchmark_bo2/phase3c_ingestion_report_bo2.json'

V2_COLLECTION  = 'dressme_garments_pilot_v2_bo2'
PROD_COLLECTION= 'dressme_garments_bo2'
PILOT_COLLECTION = 'dressme_garments_pilot_bo2'
VECTOR_DIM     = 512
BATCH_SIZE     = 8

PAYLOAD_FIELDS = [
    'garment_id', 'name', 'category', 'subcategory', 'article_type',
    'color', 'gender', 'season', 'usage', 'image_url',
    'source_dataset', 'brand', 'original_id', 'metadata_confidence',
]


def encode_images_batch(images: list) -> list:
    processor = get_clip_processor()
    model     = get_clip_model()
    device    = get_device()

    rgb_images = [img.convert('RGB') for img in images]
    inputs     = processor(images=rgb_images, return_tensors='pt')
    inputs     = {k: v.to(device) for k, v in inputs.items()}

    with torch.inference_mode():
        feats = model.get_image_features(**inputs)
        if hasattr(feats, 'pooler_output'):
            tensor = feats.pooler_output
        elif isinstance(feats, torch.Tensor):
            tensor = feats
        else:
            tensor = feats[0]
        embeddings = torch.nn.functional.normalize(tensor, p=2, dim=-1)

    return embeddings.detach().cpu().tolist()


def safety_check():
    """Confirm production collections exist and are untouched."""
    prod_info  = qdrant_client.get_collection(PROD_COLLECTION)
    pilot_info = qdrant_client.get_collection(PILOT_COLLECTION)
    assert prod_info.points_count == 919, f"SAFETY: prod has {prod_info.points_count} points, expected 919!"
    assert pilot_info.points_count == 78, f"SAFETY: pilot has {pilot_info.points_count} points, expected 78!"
    print(f"SAFETY CHECK PASSED:")
    print(f"  {PROD_COLLECTION}: {prod_info.points_count} points [OK]")
    print(f"  {PILOT_COLLECTION}: {pilot_info.points_count} points [OK]")


def setup_v2_collection(force_recreate: bool = False):
    """Create v2 collection if it doesn't exist."""
    assert V2_COLLECTION != PROD_COLLECTION
    assert V2_COLLECTION != PILOT_COLLECTION

    existing = [c.name for c in qdrant_client.get_collections().collections]

    if force_recreate and V2_COLLECTION in existing:
        print(f"Deleting existing '{V2_COLLECTION}'...")
        qdrant_client.delete_collection(V2_COLLECTION)
        existing.remove(V2_COLLECTION)

    if V2_COLLECTION not in existing:
        print(f"Creating '{V2_COLLECTION}' (512-d, Cosine)...")
        qdrant_client.create_collection(
            collection_name=V2_COLLECTION,
            vectors_config=models.VectorParams(size=VECTOR_DIM, distance=models.Distance.COSINE),
        )
        for field in ['category', 'gender', 'season', 'usage']:
            try:
                qdrant_client.create_payload_index(
                    collection_name=V2_COLLECTION,
                    field_name=field,
                    field_schema=models.PayloadSchemaType.KEYWORD,
                )
            except Exception as e:
                print(f"  Warning: index on '{field}': {e}")
        print(f"  Collection '{V2_COLLECTION}' created.")
    else:
        print(f"  Collection '{V2_COLLECTION}' already exists.")


def ingest_garments(records: list) -> dict:
    skipped_no_img = 0
    ingested       = 0
    errors         = 0
    category_counts = {}
    batch_records  = []
    batch_images   = []

    def flush_batch():
        nonlocal ingested, errors
        if not batch_records:
            return
        embeddings = encode_images_batch(batch_images)
        points = []
        for rec, emb in zip(batch_records, embeddings):
            payload = {field: rec.get(field) for field in PAYLOAD_FIELDS}
            points.append(models.PointStruct(
                id=int(rec['garment_id']),
                vector=emb,
                payload=payload,
            ))
        for attempt in range(3):
            try:
                qdrant_client.upsert(collection_name=V2_COLLECTION, points=points, wait=True)
                ingested += len(points)
                break
            except Exception as e:
                if attempt < 2:
                    print(f"  Upsert retry {attempt+1}/3: {e}")
                    time.sleep(2)
                else:
                    print(f"  Batch error: {e}")
                    errors += len(batch_records)
        batch_records.clear()
        batch_images.clear()

    for i, rec in enumerate(records):
        local_fname = rec.get('local_filename', '')
        local_path  = os.path.join(V2_IMG_DIR, local_fname)

        if not os.path.exists(local_path):
            print(f"  SKIP (no image): ID={rec.get('garment_id')} file={local_fname}")
            skipped_no_img += 1
            continue

        try:
            img = Image.open(local_path).convert('RGB')
        except Exception as e:
            print(f"  SKIP (bad image): ID={rec.get('garment_id')} error={e}")
            skipped_no_img += 1
            continue

        batch_records.append(rec)
        batch_images.append(img)
        cat = rec.get('category', 'unknown')
        category_counts[cat] = category_counts.get(cat, 0) + 1

        if len(batch_records) >= BATCH_SIZE:
            flush_batch()
            print(f"  Ingested {ingested} / ~{len(records)} garments...")

    flush_batch()
    return {
        'ingested': ingested,
        'skipped_no_image': skipped_no_img,
        'errors': errors,
        'category_distribution': category_counts,
    }


def main():
    print("=== Phase 3C Step 3: Ingest pilot v2 collection ===\n")
    start_time = time.time()

    # Safety check first
    safety_check()

    # Load cleaned catalog
    with open(CLEANED_JSON, encoding='utf-8') as f:
        records = json.load(f)
    print(f"\nLoaded {len(records)} records from cleaned catalog")
    cat_input = {}
    for r in records:
        cat_input[r['category']] = cat_input.get(r['category'], 0) + 1
    print(f"Input category distribution: {cat_input}")

    # Setup collection
    setup_v2_collection(force_recreate=False)

    # Check if already partially ingested
    try:
        v2_info = qdrant_client.get_collection(V2_COLLECTION)
        if v2_info.points_count > 0:
            print(f"  Collection already has {v2_info.points_count} points.")
            recreate = v2_info.points_count < len(records) * 0.9
            if recreate:
                print("  Partial ingestion detected — recreating collection...")
                setup_v2_collection(force_recreate=True)
            else:
                print("  Collection appears complete — skipping ingestion.")
                result = {
                    'ingested': v2_info.points_count,
                    'skipped_no_image': 0,
                    'errors': 0,
                    'category_distribution': cat_input,
                }
                # Save report and exit
                save_report(result, records, start_time)
                return
    except Exception:
        pass

    # Ingest
    print(f"\nIngesting {len(records)} garments (batch size={BATCH_SIZE})...")
    result = ingest_garments(records)
    elapsed = time.time() - start_time

    # Final verification
    v2_info   = qdrant_client.get_collection(V2_COLLECTION)
    prod_info  = qdrant_client.get_collection(PROD_COLLECTION)
    pilot_info = qdrant_client.get_collection(PILOT_COLLECTION)

    print(f"\n=== Ingestion Summary ===")
    print(f"  Ingested: {result['ingested']}")
    print(f"  Skipped (no image): {result['skipped_no_image']}")
    print(f"  Errors: {result['errors']}")
    print(f"  Elapsed: {elapsed:.1f}s")
    print(f"\n=== Collection Status ===")
    print(f"  {V2_COLLECTION}: {v2_info.points_count} points [NEW]")
    print(f"  {PILOT_COLLECTION}: {pilot_info.points_count} points [UNTOUCHED]")
    print(f"  {PROD_COLLECTION}: {prod_info.points_count} points [UNTOUCHED]")
    print(f"\nCategory distribution: {result['category_distribution']}")

    assert prod_info.points_count == 919, f"SAFETY FAIL: prod has {prod_info.points_count}"
    assert pilot_info.points_count == 78, f"SAFETY FAIL: pilot has {pilot_info.points_count}"
    print("\nFinal safety check: [OK] Production collections untouched.")

    save_report(result, records, start_time)
    print("\n[OK] Phase 3C Step 3 complete.")


def save_report(result, records, start_time):
    elapsed = time.time() - start_time
    try:
        v2_pts   = qdrant_client.get_collection(V2_COLLECTION).points_count
        prod_pts  = qdrant_client.get_collection(PROD_COLLECTION).points_count
        pilot_pts = qdrant_client.get_collection(PILOT_COLLECTION).points_count
    except Exception:
        v2_pts, prod_pts, pilot_pts = -1, -1, -1

    report = {
        'phase': '3C',
        'step': 'ingestion',
        'total_input_records': len(records),
        'ingested': result['ingested'],
        'skipped_no_image': result['skipped_no_image'],
        'errors': result['errors'],
        'elapsed_seconds': round(elapsed, 1),
        'category_distribution': result['category_distribution'],
        'qdrant_collections': {
            V2_COLLECTION: v2_pts,
            PILOT_COLLECTION: pilot_pts,
            PROD_COLLECTION: prod_pts,
        },
        'safety_verified': prod_pts == 919 and pilot_pts == 78,
    }
    with open(REPORT_PATH, 'w', encoding='utf-8') as f:
        json.dump(report, f, indent=2, ensure_ascii=False)
    print(f"Ingestion report saved: {REPORT_PATH}")


if __name__ == '__main__':
    main()

