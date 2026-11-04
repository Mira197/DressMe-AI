"""BO2 — Balanced Dataset Ingestion Pipeline for DressMe-AI.

Streams garments from `ashraq/fashion-product-images-small`, generates 512-d CLIP
embeddings using the shared CLIP model, and indexes points into the dedicated
Qdrant collection `dressme_garments_bo2`.
"""

import logging
from typing import Dict, List, Optional, Tuple
from PIL import Image
import torch
from datasets import load_dataset
from qdrant_client.http import models

from ai.rag.qdrant_client import qdrant_client
from ai.vision.clip_model import get_clip_model, get_clip_processor, get_device

logging.basicConfig(level=logging.INFO, format="%(asctime)s [%(levelname)s] %(message)s")
logger = logging.getLogger("ingestion_bo2")

COLLECTION_NAME = "dressme_garments_bo2"
VECTOR_DIMENSION = 512

# Balanced target quotas across fashion categories
CATEGORY_TARGETS: Dict[str, int] = {
    "tops": 120,
    "bottoms": 110,
    "footwear": 110,
    "outerwear": 80,
    "accessories": 80,
}

OUTERWEAR_ARTICLES = {
    "jackets", "blazers", "sweaters", "cardigans", "sweatshirts",
    "coats", "shrug", "waistcoat", "vest", "nehru jackets"
}
TOP_ARTICLES = {
    "shirts", "tshirts", "tops", "tunics", "kurtas", "camisoles", "dupattas"
}
BOTTOM_ARTICLES = {
    "jeans", "trousers", "shorts", "skirts", "track pants", "leggings",
    "capris", "chinos", "jeggings"
}
FOOTWEAR_ARTICLES = {
    "casual shoes", "formal shoes", "sports shoes", "flats", "heels",
    "sandals", "boots", "flip flops", "slippers"
}
ACCESSORY_ARTICLES = {
    "handbags", "bags", "backpacks", "clutches", "belts", "watches",
    "jewellery", "ties", "scarves", "sunglasses", "wallets"
}


def classify_category_bo2(item: dict) -> Optional[str]:
    """Map dataset item attributes into one of the canonical BO2 categories."""
    master = str(item.get("masterCategory") or "").strip().lower()
    sub = str(item.get("subCategory") or "").strip().lower()
    article = str(item.get("articleType") or "").strip().lower()

    # Outerwear check (subset of Topwear or Apparel)
    if article in OUTERWEAR_ARTICLES:
        return "outerwear"

    # Tops check
    if sub == "topwear" or article in TOP_ARTICLES:
        return "tops"

    # Bottoms check
    if sub == "bottomwear" or article in BOTTOM_ARTICLES:
        return "bottoms"

    # Footwear check
    if master == "footwear" or sub in {"shoes", "flip flops", "sandal"} or article in FOOTWEAR_ARTICLES:
        return "footwear"

    # Accessories check (exclude innerwear, socks, personal care)
    if master == "accessories" or sub in {"bags", "belts", "watches", "jewellery", "ties", "scarves"}:
        if article in ACCESSORY_ARTICLES or sub in {"bags", "belts", "watches", "scarves"}:
            return "accessories"

    return None


def encode_images_batch_bo2(images: List[Image.Image]) -> List[List[float]]:
    """Generate normalized 512-d CLIP embeddings for a batch of PIL images."""
    processor = get_clip_processor()
    model = get_clip_model()
    device = get_device()

    rgb_images = [img.convert("RGB") for img in images]
    inputs = processor(images=rgb_images, return_tensors="pt")
    inputs = {name: tensor.to(device) for name, tensor in inputs.items()}

    with torch.inference_mode():
        image_features = model.get_image_features(**inputs)
        if hasattr(image_features, "pooler_output"):
            tensor = image_features.pooler_output
        elif isinstance(image_features, torch.Tensor):
            tensor = image_features
        else:
            tensor = image_features[0]
        embeddings = torch.nn.functional.normalize(tensor, p=2, dim=-1)

    return embeddings.detach().cpu().tolist()


def setup_collection_bo2(force_recreate: bool = False) -> None:
    """Ensure the dedicated BO2 collection exists in Qdrant with proper indexes."""
    existing_collections = [c.name for c in qdrant_client.get_collections().collections]

    if force_recreate and COLLECTION_NAME in existing_collections:
        logger.info(f"Deleting existing collection '{COLLECTION_NAME}' for fresh re-index...")
        qdrant_client.delete_collection(COLLECTION_NAME)
        existing_collections.remove(COLLECTION_NAME)

    if COLLECTION_NAME not in existing_collections:
        logger.info(f"Creating Qdrant collection '{COLLECTION_NAME}' (512-d, Cosine)...")
        qdrant_client.create_collection(
            collection_name=COLLECTION_NAME,
            vectors_config=models.VectorParams(
                size=VECTOR_DIMENSION,
                distance=models.Distance.COSINE
            ),
        )

        # Create payload indexes for fast filtered retrieval
        for field in ["category", "gender", "season", "usage"]:
            try:
                qdrant_client.create_payload_index(
                    collection_name=COLLECTION_NAME,
                    field_name=field,
                    field_schema=models.PayloadSchemaType.KEYWORD
                )
            except Exception as e:
                logger.warning(f"Could not create index on {field}: {e}")

        logger.info(f"Collection '{COLLECTION_NAME}' created successfully.")
    else:
        logger.info(f"Collection '{COLLECTION_NAME}' already exists.")


def get_existing_point_ids_bo2() -> set:
    """Retrieve already indexed point IDs to prevent duplicate ingestion."""
    existing_ids = set()
    try:
        limit = 1000
        offset = None
        while True:
            records, next_offset = qdrant_client.scroll(
                collection_name=COLLECTION_NAME,
                limit=limit,
                offset=offset,
                with_payload=False,
                with_vectors=False,
            )
            for r in records:
                existing_ids.add(r.id)
            if next_offset is None or not records:
                break
            offset = next_offset
    except Exception as e:
        logger.warning(f"Could not check existing point IDs: {e}")
    return existing_ids


def run_ingestion_bo2(
    target_quotas: Optional[Dict[str, int]] = None,
    batch_size: int = 16,
    force_recreate: bool = False,
    max_scan: int = 5000
) -> Dict[str, int]:
    """Run balanced dataset ingestion from HF streaming to Qdrant."""
    quotas = target_quotas or CATEGORY_TARGETS
    total_target = sum(quotas.values())
    setup_collection_bo2(force_recreate=force_recreate)

    existing_ids = get_existing_point_ids_bo2()
    logger.info(f"Existing points in '{COLLECTION_NAME}': {len(existing_ids)}")

    if not force_recreate and len(existing_ids) >= total_target:
        logger.info(f"Collection already contains {len(existing_ids)} points (target {total_target}). Ingestion skipped.")
        # Return category distribution from collection
        return get_collection_category_distribution_bo2()

    logger.info("Connecting to Hugging Face dataset 'ashraq/fashion-product-images-small' (streaming)...")
    dataset = load_dataset("ashraq/fashion-product-images-small", split="train", streaming=True)

    category_counts: Dict[str, int] = {cat: 0 for cat in quotas}
    pending_items: List[dict] = []
    pending_images: List[Image.Image] = []
    scanned = 0
    errors = 0

    def flush_batch() -> None:
        nonlocal pending_items, pending_images, errors
        if not pending_items:
            return
        try:
            embeddings = encode_images_batch_bo2(pending_images)
            points = []
            for item_meta, vector in zip(pending_items, embeddings):
                points.append(
                    models.PointStruct(
                        id=int(item_meta["garment_id"]),
                        vector=vector,
                        payload=item_meta
                    )
                )
            qdrant_client.upsert(
                collection_name=COLLECTION_NAME,
                points=points,
                wait=True
            )
        except Exception as err:
            logger.error(f"Error indexing batch of {len(pending_items)}: {err}")
            errors += len(pending_items)
        finally:
            pending_items = []
            pending_images = []

    for item in dataset:
        scanned += 1
        if scanned > max_scan:
            break

        # Check if all quotas satisfied
        if all(category_counts[cat] >= quotas[cat] for cat in quotas):
            logger.info("All category targets reached!")
            break

        item_id = item.get("id")
        if item_id is None:
            continue
        item_id = int(item_id)

        # Idempotency check
        if item_id in existing_ids:
            continue

        category = classify_category_bo2(item)
        if category is None or category_counts[category] >= quotas[category]:
            continue

        raw_image = item.get("image")
        if raw_image is None or not isinstance(raw_image, Image.Image):
            continue

        try:
            # Verify and sanitize image
            clean_image = raw_image.convert("RGB")
        except Exception as img_err:
            logger.warning(f"Failed to process image for item {item_id}: {img_err}")
            continue

        metadata = {
            "garment_id": item_id,
            "name": str(item.get("productDisplayName") or f"{category.capitalize()} item").strip(),
            "category": category,
            "subcategory": str(item.get("subCategory") or ""),
            "article_type": str(item.get("articleType") or ""),
            "color": str(item.get("baseColour") or "Unknown"),
            "season": str(item.get("season") or "All season"),
            "usage": str(item.get("usage") or "Casual"),
            "gender": str(item.get("gender") or "Unisex"),
            "year": float(item.get("year") or 0.0),
        }

        pending_items.append(metadata)
        pending_images.append(clean_image)
        category_counts[category] += 1
        existing_ids.add(item_id)

        if len(pending_items) >= batch_size:
            flush_batch()
            total_current = sum(category_counts.values())
            if total_current % 64 == 0 or total_current == total_target:
                logger.info(f"Progress: {total_current}/{total_target} indexed. Category breakdown: {category_counts}")

    # Flush remaining items
    flush_batch()

    logger.info(f"Ingestion completed. Total scanned: {scanned}. Errors: {errors}")
    logger.info(f"Final Category distribution: {category_counts}")
    return category_counts


def get_collection_category_distribution_bo2() -> Dict[str, int]:
    """Inspect and report the category distribution of garments stored in Qdrant."""
    distribution: Dict[str, int] = {}
    try:
        offset = None
        while True:
            records, next_offset = qdrant_client.scroll(
                collection_name=COLLECTION_NAME,
                limit=1000,
                offset=offset,
                with_payload=["category"],
                with_vectors=False
            )
            for r in records:
                cat = r.payload.get("category", "unknown") if r.payload else "unknown"
                distribution[cat] = distribution.get(cat, 0) + 1
            if next_offset is None or not records:
                break
            offset = next_offset
    except Exception as e:
        logger.error(f"Failed to read category distribution: {e}")
    return distribution


if __name__ == "__main__":
    run_ingestion_bo2()
