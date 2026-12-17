"""
BO2 Cloudinary Batch Ingestion Script
======================================
Streams all garment images from `ashraq/fashion-product-images-small` (HuggingFace),
uploads them to Cloudinary under deterministic public IDs  (dressme_garments/{garment_id}),
and writes the resulting `image_url` back into each Qdrant point's payload.

Idempotency:
  - Fetches all existing Cloudinary public IDs under the `dressme_garments/` folder.
  - Skips garments whose public ID already exists on Cloudinary.
  - Uses `overwrite=False` as an extra guard during upload.
  - Only updates Qdrant if the image_url changed or was missing.

Usage:
  python scratch/ingest_cloudinary_bo2.py [--dry-run] [--limit N]

Flags:
  --dry-run   Simulate without uploading or modifying Qdrant.
  --limit N   Only process the first N garments (for partial testing).
"""

import argparse
import io
import logging
import os
import sys
import time

sys.path.insert(0, os.path.abspath("."))

from pathlib import Path
from dotenv import dotenv_values

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(message)s",
    datefmt="%H:%M:%S",
)
log = logging.getLogger("ingest_cloudinary")

# ── Load credentials ──────────────────────────────────────────────────────────
env_path = Path(".env.bo2")
bo2_env = dotenv_values(env_path) if env_path.is_file() else {}

CLOUD_NAME = bo2_env.get("CLOUDINARY_CLOUD_NAME")
API_KEY = bo2_env.get("CLOUDINARY_API_KEY")
API_SECRET = bo2_env.get("CLOUDINARY_API_SECRET")
COLLECTION = "dressme_garments_bo2"
CLOUDINARY_FOLDER = "dressme_garments"

if not all([CLOUD_NAME, API_KEY, API_SECRET]):
    log.error("Missing Cloudinary credentials in .env.bo2")
    sys.exit(1)

import cloudinary
import cloudinary.api
import cloudinary.uploader
from datasets import load_dataset
from ai.rag.qdrant_client import qdrant_client


cloudinary.config(
    cloud_name=CLOUD_NAME,
    api_key=API_KEY,
    api_secret=API_SECRET,
    secure=True,
)


# ── Helpers ───────────────────────────────────────────────────────────────────

def fetch_already_uploaded() -> set:
    """Return set of integer garment_ids already uploaded to Cloudinary."""
    uploaded_ids: set = set()
    next_cursor = None
    log.info("Fetching existing Cloudinary assets under '%s/'...", CLOUDINARY_FOLDER)
    while True:
        kwargs = {
            "type": "upload",
            "prefix": f"{CLOUDINARY_FOLDER}/",
            "max_results": 500,
        }
        if next_cursor:
            kwargs["next_cursor"] = next_cursor
        result = cloudinary.api.resources(**kwargs)
        for asset in result.get("resources", []):
            public_id = asset.get("public_id", "")
            # public_id format: "dressme_garments/11382"
            suffix = public_id.replace(f"{CLOUDINARY_FOLDER}/", "")
            if suffix.isdigit():
                uploaded_ids.add(int(suffix))
        next_cursor = result.get("next_cursor")
        if not next_cursor:
            break
    log.info("Found %d garments already on Cloudinary.", len(uploaded_ids))
    return uploaded_ids


def fetch_all_qdrant_ids() -> list:
    """Return all garment_ids from the Qdrant collection."""
    ids = []
    offset = None
    while True:
        records, offset = qdrant_client.scroll(
            collection_name=COLLECTION,
            scroll_filter=None,
            limit=250,
            offset=offset,
            with_payload=False,
            with_vectors=False,
        )
        ids.extend([r.id for r in records])
        if offset is None:
            break
    log.info("Total garments in Qdrant: %d", len(ids))
    return ids


def update_qdrant_image_url(garment_id: int, image_url: str) -> None:
    """Set the image_url field on a Qdrant point payload."""
    qdrant_client.set_payload(
        collection_name=COLLECTION,
        payload={"image_url": image_url},
        points=[garment_id],
    )


def build_cloudinary_url(garment_id: int) -> str:
    """Reconstruct the deterministic Cloudinary HTTPS URL for a garment ID."""
    return (
        f"https://res.cloudinary.com/{CLOUD_NAME}/image/upload/"
        f"{CLOUDINARY_FOLDER}/{garment_id}.jpg"
    )


# ── Main ──────────────────────────────────────────────────────────────────────

def main(dry_run: bool = False, limit: int | None = None) -> None:
    log.info("=== BO2 Cloudinary Batch Ingestion ===")
    log.info("Dry-run: %s | Limit: %s", dry_run, limit or "none")

    qdrant_ids = set(fetch_all_qdrant_ids())
    already_uploaded = fetch_already_uploaded()

    # IDs still needing upload
    pending_ids = qdrant_ids - already_uploaded
    if limit:
        pending_ids = set(list(sorted(pending_ids))[:limit])

    log.info(
        "%d total | %d already uploaded | %d pending upload",
        len(qdrant_ids),
        len(already_uploaded),
        len(pending_ids),
    )

    if not pending_ids:
        log.info("All garments already uploaded. Verifying Qdrant image_url fields...")
        _verify_and_patch_qdrant_urls(qdrant_ids, dry_run)
        log.info("Done.")
        return

    # ── Stream dataset and upload pending items ────────────────────────────
    log.info("Streaming HuggingFace dataset to match %d pending items...", len(pending_ids))
    ds = load_dataset("ashraq/fashion-product-images-small", split="train", streaming=True)

    found = {}
    scanned = 0
    t0 = time.monotonic()

    for item in ds:
        scanned += 1
        item_id = item.get("id")
        if item_id not in pending_ids:
            continue

        pil_img = item.get("image")
        name = item.get("productDisplayName", f"garment_{item_id}")
        if pil_img is None:
            log.warning("  [%d] No image data in dataset -- skipping", item_id)
            found[item_id] = None
        else:
            found[item_id] = (pil_img, name)

        if len(found) == len(pending_ids):
            log.info("  All %d pending items found after scanning %d records.", len(pending_ids), scanned)
            break

        # Progress log every 1000 items
        if scanned % 1000 == 0:
            elapsed = time.monotonic() - t0
            log.info(
                "  Scanned %d records | Found %d/%d | %.1fs elapsed",
                scanned, len(found), len(pending_ids), elapsed,
            )

    log.info("Dataset scan complete: %d/%d matched in %d records.", len(found), len(pending_ids), scanned)

    # ── Upload matched garments ────────────────────────────────────────────
    uploaded_count = 0
    failed_ids = []

    for garment_id, data in found.items():
        if data is None:
            log.warning("  [%d] Skipped -- no image in dataset.", garment_id)
            failed_ids.append(garment_id)
            continue

        pil_img, name = data
        public_id = f"{CLOUDINARY_FOLDER}/{garment_id}"
        cloudinary_url = build_cloudinary_url(garment_id)

        if dry_run:
            log.info("  [DRY-RUN] Would upload garment %d (%s) -> %s", garment_id, name, cloudinary_url)
            continue

        try:
            clean_img = pil_img.convert("RGB")
            buf = io.BytesIO()
            clean_img.save(buf, format="JPEG", quality=90)
            buf.seek(0)

            cloudinary.uploader.upload(
                buf,
                public_id=public_id,
                overwrite=False,       # skip if already exists (extra guard)
                resource_type="image",
            )
            update_qdrant_image_url(garment_id, cloudinary_url)
            uploaded_count += 1

            if uploaded_count % 50 == 0:
                log.info("  Progress: %d/%d uploaded.", uploaded_count, len(pending_ids))

        except Exception as exc:
            log.error("  [%d] Upload failed: %s", garment_id, exc)
            failed_ids.append(garment_id)

    # ── Also patch Qdrant image_url for already-uploaded items ────────────
    if not dry_run:
        log.info("Patching Qdrant image_url for %d already-uploaded garments...", len(already_uploaded))
        _verify_and_patch_qdrant_urls(already_uploaded, dry_run=False)

    # ── Summary ───────────────────────────────────────────────────────────
    total_elapsed = time.monotonic() - t0
    log.info("")
    log.info("=== Ingestion Complete ===")
    log.info("  Newly uploaded : %d", uploaded_count)
    log.info("  Already existed: %d", len(already_uploaded))
    log.info("  Failed/missing : %d %s", len(failed_ids), failed_ids if failed_ids else "")
    log.info("  Total elapsed  : %.1f seconds", total_elapsed)


def _verify_and_patch_qdrant_urls(garment_ids: set, dry_run: bool) -> None:
    """Ensure every Qdrant point in garment_ids has a correct image_url payload."""
    ids_list = list(garment_ids)
    patched = 0
    for i in range(0, len(ids_list), 250):
        batch = ids_list[i : i + 250]
        records = qdrant_client.retrieve(
            collection_name=COLLECTION,
            ids=batch,
            with_payload=True,
            with_vectors=False,
        )
        for rec in records:
            expected_url = build_cloudinary_url(rec.id)
            current_url = (rec.payload or {}).get("image_url")
            if current_url != expected_url:
                if dry_run:
                    log.info("  [DRY-RUN] Would patch Qdrant %d image_url", rec.id)
                else:
                    update_qdrant_image_url(rec.id, expected_url)
                    patched += 1
    if not dry_run:
        log.info("  Patched %d Qdrant payloads.", patched)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="BO2 Cloudinary Batch Ingestion")
    parser.add_argument("--dry-run", action="store_true", help="Simulate without uploading.")
    parser.add_argument("--limit", type=int, default=None, help="Limit number of garments to upload.")
    args = parser.parse_args()
    main(dry_run=args.dry_run, limit=args.limit)
