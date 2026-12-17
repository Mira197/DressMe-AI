"""
BO2 Phase 3B Pilot — Step 5: Create Qdrant Pilot Collection & Ingest
====================================================================
Creates the isolated pilot Qdrant collection 'dressme_garments_pilot_bo2'
and ingests all normalized garments with their CLIP embeddings.

Rules:
- NEVER touch or delete 'dressme_garments_bo2'
- Creates PILOT_COLLECTION = 'dressme_garments_pilot_bo2'
- 512-d Cosine vectors, same payload indexes as production
- Encodes images with CLIP ViT-B/32 in batches of 16
- Validates point count and category distribution after ingestion
"""

import sys, os, json
sys.path.insert(0, 'd:/5emeesprit/PI/DressMe-AI')

import torch
from PIL import Image
from qdrant_client.http import models

from ai.rag.qdrant_client import qdrant_client
from ai.vision.clip_model import get_clip_model, get_clip_processor, get_device

NORMALIZED_PATH  = 'dataset_benchmark_bo2/pilot_normalized_bo2.json'
PILOT_IMG_DIR    = 'dataset_benchmark_bo2/images_pilot_bo2'

PILOT_COLLECTION = 'dressme_garments_pilot_bo2'
PROD_COLLECTION  = 'dressme_garments_bo2'   # DO NOT TOUCH
VECTOR_DIM       = 512
BATCH_SIZE       = 16

PAYLOAD_FIELDS = [
    'garment_id', 'name', 'category', 'subcategory', 'article_type',
    'color', 'gender', 'season', 'usage', 'image_url',
    'source_dataset', 'brand', 'original_id', 'metadata_confidence',
]


def encode_images_batch(images: list) -> list:
    """Generate normalized 512-d CLIP embeddings for a batch of PIL images."""
    processor = get_clip_processor()
    model     = get_clip_model()
    device    = get_device()

    rgb_images = [img.convert('RGB') for img in images]
    inputs = processor(images=rgb_images, return_tensors='pt')
    inputs = {k: v.to(device) for k, v in inputs.items()}

    with torch.inference_mode():
        image_features = model.get_image_features(**inputs)
        if hasattr(image_features, 'pooler_output'):
            tensor = image_features.pooler_output
        elif isinstance(image_features, torch.Tensor):
            tensor = image_features
        else:
            tensor = image_features[0]
        embeddings = torch.nn.functional.normalize(tensor, p=2, dim=-1)

    return embeddings.detach().cpu().tolist()


def setup_pilot_collection(force_recreate: bool = False):
    """Create the pilot collection if it does not exist."""
    # Safety check — never touch production
    assert PILOT_COLLECTION != PROD_COLLECTION, "SAFETY: pilot collection name must differ from production!"

    existing = [c.name for c in qdrant_client.get_collections().collections]

    if force_recreate and PILOT_COLLECTION in existing:
        print(f"Deleting existing pilot collection '{PILOT_COLLECTION}'...")
        qdrant_client.delete_collection(PILOT_COLLECTION)
        existing.remove(PILOT_COLLECTION)

    if PILOT_COLLECTION not in existing:
        print(f"Creating Qdrant collection '{PILOT_COLLECTION}' (512-d, Cosine)...")
        qdrant_client.create_collection(
            collection_name=PILOT_COLLECTION,
            vectors_config=models.VectorParams(
                size=VECTOR_DIM,
                distance=models.Distance.COSINE,
            ),
        )
        # Same payload indexes as production
        for field in ['category', 'gender', 'season', 'usage']:
            try:
                qdrant_client.create_payload_index(
                    collection_name=PILOT_COLLECTION,
                    field_name=field,
                    field_schema=models.PayloadSchemaType.KEYWORD,
                )
            except Exception as e:
                print(f"  Warning: index on '{field}' failed: {e}")
        print(f"  Collection '{PILOT_COLLECTION}' created.")
    else:
        print(f"  Collection '{PILOT_COLLECTION}' already exists.")

    # Confirm production untouched
    prod_info = qdrant_client.get_collection(PROD_COLLECTION)
    print(f"  Production '{PROD_COLLECTION}': {prod_info.points_count} points - UNTOUCHED [OK]")


def ingest_garments(records: list, batch_size: int = BATCH_SIZE) -> dict:
    """Encode and upsert garments to the pilot collection."""
    skipped_no_img = 0
    ingested = 0
    errors = 0
    category_counts = {}

    batch_records = []
    batch_images  = []

    def flush_batch():
        nonlocal ingested, errors
        if not batch_records:
            return
        try:
            embeddings = encode_images_batch(batch_images)
            points = []
            for rec, emb in zip(batch_records, embeddings):
                payload = {field: rec.get(field) for field in PAYLOAD_FIELDS}
                points.append(models.PointStruct(
                    id=int(rec['garment_id']),
                    vector=emb,
                    payload=payload,
                ))
            qdrant_client.upsert(collection_name=PILOT_COLLECTION, points=points)
            ingested += len(points)
        except Exception as e:
            print(f"  Batch error: {e}")
            errors += len(batch_records)
        batch_records.clear()
        batch_images.clear()

    for i, rec in enumerate(records):
        local_path = os.path.join(PILOT_IMG_DIR, rec.get('local_filename', ''))
        if not os.path.exists(local_path):
            print(f"  SKIP (no image): {rec.get('garment_id')} — {rec.get('local_filename')}")
            skipped_no_img += 1
            continue

        try:
            img = Image.open(local_path).convert('RGB')
        except Exception as e:
            print(f"  SKIP (bad image): {rec.get('garment_id')} — {e}")
            skipped_no_img += 1
            continue

        batch_records.append(rec)
        batch_images.append(img)
        cat = rec.get('category', 'unknown')
        category_counts[cat] = category_counts.get(cat, 0) + 1

        if len(batch_records) >= batch_size:
            flush_batch()
            print(f"  Ingested {ingested} / {len(records) - skipped_no_img} garments...")

    flush_batch()  # final batch

    return {
        'ingested': ingested,
        'skipped_no_image': skipped_no_img,
        'errors': errors,
        'category_distribution': category_counts,
    }


def verify_collection():
    """Scroll the pilot collection and verify point count and distribution."""
    records, _ = qdrant_client.scroll(
        collection_name=PILOT_COLLECTION,
        limit=200,
        with_payload=True,
        with_vectors=False,
    )
    cat_dist = {}
    src_dist = {}
    for r in records:
        cat = r.payload.get('category', 'unknown')
        src = r.payload.get('source_dataset', 'unknown')
        cat_dist[cat] = cat_dist.get(cat, 0) + 1
        src_dist[src] = src_dist.get(src, 0) + 1

    info = qdrant_client.get_collection(PILOT_COLLECTION)
    return {
        'total_points': info.points_count,
        'scrolled_count': len(records),
        'category_distribution': cat_dist,
        'source_distribution': src_dist,
    }


def main():
    print("Loading normalized metadata...")
    with open(NORMALIZED_PATH, encoding='utf-8') as f:
        records = json.load(f)
    print(f"  {len(records)} garments to ingest")

    # Filter records missing image_url with HTTPS (warn but continue)
    no_url = [r for r in records if not r.get('image_url', '').startswith('https://')]
    if no_url:
        print(f"  WARNING: {len(no_url)} records without HTTPS image_url (will still ingest with LOCAL path)")

    print("\nSetting up pilot Qdrant collection...")
    setup_pilot_collection(force_recreate=False)

    print("\nIngesting garments with CLIP embeddings...")
    result = ingest_garments(records, BATCH_SIZE)

    print(f"\n=== Ingestion Results ===")
    print(f"  Ingested: {result['ingested']}")
    print(f"  Skipped (no image): {result['skipped_no_image']}")
    print(f"  Errors: {result['errors']}")
    print(f"  Category distribution: {result['category_distribution']}")

    print("\nVerifying pilot collection...")
    verify = verify_collection()
    print(f"  Total points in Qdrant: {verify['total_points']}")
    print(f"  Category distribution: {verify['category_distribution']}")
    print(f"  Source distribution: {verify['source_distribution']}")

    # Safety: confirm production untouched
    prod_info = qdrant_client.get_collection(PROD_COLLECTION)
    print(f"\n  [OK] Production '{PROD_COLLECTION}': {prod_info.points_count} points - UNTOUCHED")

    # Save ingestion report
    report = {
        'pilot_collection': PILOT_COLLECTION,
        'ingestion': result,
        'verification': verify,
    }
    with open('dataset_benchmark_bo2/ingestion_report_bo2.json', 'w') as f:
        json.dump(report, f, indent=2)
    print("\nIngestion report saved to dataset_benchmark_bo2/ingestion_report_bo2.json")


if __name__ == '__main__':
    main()

