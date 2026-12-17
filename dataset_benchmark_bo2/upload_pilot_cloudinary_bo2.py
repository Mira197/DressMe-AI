"""
BO2 Phase 3B Pilot — Step 4: Upload Pilot Images to Cloudinary
==============================================================
Uploads each pilot garment image to Cloudinary folder 'dressme_pilot_bo2/'.
Updates pilot_normalized_bo2.json with the resulting image_url values.

Rules:
- Skip upload if image already exists in Cloudinary (check by public_id)
- Upload to separate folder, never touching 'dressme_garments_bo2' folder
- Save updated metadata back to pilot_normalized_bo2.json
"""

import sys, os, json
sys.path.insert(0, 'd:/5emeesprit/PI/DressMe-AI')

import cloudinary
import cloudinary.uploader
import cloudinary.api
from dotenv import load_dotenv

NORMALIZED_PATH = 'dataset_benchmark_bo2/pilot_normalized_bo2.json'
PILOT_IMG_DIR   = 'dataset_benchmark_bo2/images_pilot_bo2'
CLOUDINARY_FOLDER = 'dressme_pilot_bo2'


def load_env():
    """Load Cloudinary credentials from .env.bo2 or .env."""
    loaded = False
    for env_file in ['.env.bo2', '.env']:
        if os.path.exists(env_file):
            load_dotenv(env_file, override=True)
            loaded = True
            print(f"Loaded env from {env_file}")
            break
    if not loaded:
        raise FileNotFoundError("No .env or .env.bo2 found")


def setup_cloudinary():
    """Configure Cloudinary from environment variables."""
    cloudinary.config(
        cloud_name=os.getenv('CLOUDINARY_CLOUD_NAME'),
        api_key=os.getenv('CLOUDINARY_API_KEY'),
        api_secret=os.getenv('CLOUDINARY_API_SECRET'),
        secure=True,
    )
    # Verify connection
    try:
        result = cloudinary.api.ping()
        print(f"Cloudinary connected: {result.get('status', 'ok')}")
    except Exception as e:
        raise RuntimeError(f"Cloudinary connection failed: {e}")


def get_existing_public_ids() -> set:
    """Fetch all existing public_ids in our pilot folder."""
    existing = set()
    try:
        result = cloudinary.api.resources(
            type='upload',
            prefix=CLOUDINARY_FOLDER + '/',
            max_results=500,
        )
        for res in result.get('resources', []):
            existing.add(res['public_id'])
        print(f"Found {len(existing)} existing assets in '{CLOUDINARY_FOLDER}/'")
    except Exception as e:
        print(f"Warning: Could not check existing assets: {e}")
    return existing


def upload_image(local_path: str, public_id: str) -> str:
    """Upload image and return secure_url."""
    result = cloudinary.uploader.upload(
        local_path,
        public_id=public_id,
        folder=CLOUDINARY_FOLDER,
        overwrite=False,
        resource_type='image',
        quality='auto:good',
        fetch_format='auto',
    )
    return result['secure_url']


def main():
    load_env()
    setup_cloudinary()

    print("\nLoading normalized metadata...")
    with open(NORMALIZED_PATH, encoding='utf-8') as f:
        records = json.load(f)

    existing_ids = get_existing_public_ids()

    uploaded, skipped, missing, failed = 0, 0, 0, 0
    for i, record in enumerate(records):
        fname = record.get('local_filename', '')
        if not fname:
            print(f"  No filename for {record.get('garment_id')} — skip")
            missing += 1
            continue

        local_path = os.path.join(PILOT_IMG_DIR, fname)
        if not os.path.exists(local_path):
            print(f"  Image not found locally: {local_path}")
            missing += 1
            continue

        # Derive public_id (without extension)
        name_no_ext = os.path.splitext(fname)[0]
        public_id   = f"{CLOUDINARY_FOLDER}/{name_no_ext}"

        # Check if already uploaded (URL already set)
        if record.get('image_url') and record['image_url'].startswith('https://'):
            skipped += 1
            continue

        if public_id in existing_ids:
            # Already in Cloudinary — reconstruct URL
            url = f"https://res.cloudinary.com/{os.getenv('CLOUDINARY_CLOUD_NAME')}/image/upload/{public_id}"
            record['image_url'] = url
            skipped += 1
            print(f"  [{i+1}/{len(records)}] Already exists: {public_id}")
            continue

        try:
            url = upload_image(local_path, name_no_ext)
            record['image_url'] = url
            uploaded += 1
            print(f"  [{i+1}/{len(records)}] Uploaded: {name_no_ext} → {url[:70]}...")
        except Exception as e:
            print(f"  [{i+1}/{len(records)}] UPLOAD FAILED {fname}: {e}")
            # Set placeholder so ingestion doesn't crash
            record['image_url'] = f"LOCAL:{local_path}"
            failed += 1

    # Save updated metadata
    with open(NORMALIZED_PATH, 'w', encoding='utf-8') as f:
        json.dump(records, f, indent=2, ensure_ascii=False)

    print(f"\n=== Cloudinary Upload Summary ===")
    print(f"  Uploaded: {uploaded}")
    print(f"  Skipped (already existed): {skipped}")
    print(f"  Missing local images: {missing}")
    print(f"  Failed: {failed}")
    print(f"\nUpdated {NORMALIZED_PATH}")

    # Show records without valid URL
    no_url = [r for r in records if not r.get('image_url', '').startswith('https://')]
    if no_url:
        print(f"\nWARNING: {len(no_url)} records without valid HTTPS image_url:")
        for r in no_url[:5]:
            print(f"  garment_id={r['garment_id']} url={r.get('image_url')}")


if __name__ == '__main__':
    main()

