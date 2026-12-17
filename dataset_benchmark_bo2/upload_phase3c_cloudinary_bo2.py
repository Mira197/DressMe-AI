"""
Phase 3C — Step 2: Upload new ashraq images to Cloudinary
=========================================================
- New ashraq images (footwear/accessories) -> folder 'dressme_pilot_v2_bo2/'
- For the 69 existing garments: reuse their existing Cloudinary URLs from pilot_normalized_bo2.json
  or reconstruct from 'dressme_pilot_bo2/' folder
- After upload, sync all URLs into phase3c_cleaned_catalog_bo2.json

Rules:
- ASCII-only print statements
- load_dotenv('.env.bo2', override=True) then load_dotenv('.env', override=False)
- Never touch dressme_pilot_bo2/ assets
"""

import sys, os, json
sys.path.insert(0, 'D:/5emeesprit/PI/DressMe-AI')
os.chdir('D:/5emeesprit/PI/DressMe-AI')

from dotenv import load_dotenv
load_dotenv('.env.bo2', override=True)
load_dotenv('.env', override=False)

import cloudinary
import cloudinary.uploader
import cloudinary.api

CLEANED_JSON    = 'dataset_benchmark_bo2/phase3c_cleaned_catalog_bo2.json'
PILOT_V2_DIR    = 'dataset_benchmark_bo2/images_pilot_v2_bo2'
PILOT_V1_JSON   = 'dataset_benchmark_bo2/pilot_normalized_bo2.json'
V1_FOLDER       = 'dressme_pilot_bo2'
V2_FOLDER       = 'dressme_pilot_v2_bo2'

cloudinary.config(
    cloud_name=os.getenv('CLOUDINARY_CLOUD_NAME'),
    api_key=os.getenv('CLOUDINARY_API_KEY'),
    api_secret=os.getenv('CLOUDINARY_API_SECRET'),
    secure=True,
)

# Test connection
try:
    result = cloudinary.api.ping()
    print(f"Cloudinary connected: {result.get('status','ok')}")
except Exception as e:
    print(f"ERROR: Cloudinary ping failed: {e}")
    sys.exit(1)

# Load pilot v1 URLs (for the 69 existing garments)
with open(PILOT_V1_JSON, encoding='utf-8') as f:
    v1_records = json.load(f)

v1_url_map = {}
for r in v1_records:
    if r.get('image_url', '').startswith('https://'):
        v1_url_map[int(r['garment_id'])] = r['image_url']
print(f"Found {len(v1_url_map)} existing Cloudinary URLs from v1 pilot")

# Load cleaned catalog
with open(CLEANED_JSON, encoding='utf-8') as f:
    records = json.load(f)
print(f"Loaded {len(records)} records from cleaned catalog")

# Get existing v2 assets
def get_existing_v2_ids():
    existing = set()
    try:
        result = cloudinary.api.resources(
            type='upload',
            prefix=V2_FOLDER + '/',
            max_results=500,
        )
        for res in result.get('resources', []):
            existing.add(res['public_id'])
        print(f"Found {len(existing)} existing assets in '{V2_FOLDER}/'")
    except Exception as e:
        print(f"Warning: Could not check existing v2 assets: {e}")
    return existing

existing_v2 = get_existing_v2_ids()

uploaded, skipped, reused_v1, missing, failed = 0, 0, 0, 0, 0

for i, record in enumerate(records):
    gid = int(record['garment_id'])
    src = record.get('source_dataset', '')

    # If it's an existing garment (from v1 pilot), reuse the v1 URL
    if src in ('zooclaw', 'hm') and gid in v1_url_map:
        record['image_url'] = v1_url_map[gid]
        reused_v1 += 1
        continue

    # New ashraq item -> upload to v2 folder
    fname = record.get('local_filename', '')
    if not fname:
        print(f"  No filename for {gid} - skip")
        missing += 1
        continue

    local_path = os.path.join(PILOT_V2_DIR, fname)
    if not os.path.exists(local_path):
        print(f"  Image not found: {local_path}")
        missing += 1
        continue

    name_no_ext = os.path.splitext(fname)[0]
    public_id   = f"{V2_FOLDER}/{name_no_ext}"

    if record.get('image_url', '').startswith('https://'):
        skipped += 1
        continue

    if public_id in existing_v2:
        cloud_name = os.getenv('CLOUDINARY_CLOUD_NAME', '')
        url = f"https://res.cloudinary.com/{cloud_name}/image/upload/{public_id}"
        record['image_url'] = url
        skipped += 1
        print(f"  [{i+1}/{len(records)}] Already exists: {name_no_ext}")
        continue

    try:
        result = cloudinary.uploader.upload(
            local_path,
            public_id=name_no_ext,
            folder=V2_FOLDER,
            overwrite=False,
            resource_type='image',
            quality='auto:good',
            fetch_format='auto',
        )
        record['image_url'] = result['secure_url']
        uploaded += 1
        print(f"  [{i+1}/{len(records)}] Uploaded: {name_no_ext} -> OK")
    except Exception as e:
        print(f"  [{i+1}/{len(records)}] UPLOAD FAILED {fname}: {e}")
        record['image_url'] = f"LOCAL:{local_path}"
        failed += 1

# Save updated catalog
with open(CLEANED_JSON, 'w', encoding='utf-8') as f:
    json.dump(records, f, indent=2, ensure_ascii=False)

print(f"\n=== Cloudinary Upload Summary ===")
print(f"  Uploaded new ashraq: {uploaded}")
print(f"  Skipped (already existed): {skipped}")
print(f"  Reused v1 Cloudinary URLs: {reused_v1}")
print(f"  Missing images: {missing}")
print(f"  Failed: {failed}")

no_url = [r for r in records if not r.get('image_url', '').startswith('https://')]
print(f"\nRecords without valid HTTPS URL: {len(no_url)}")
for r in no_url[:5]:
    print(f"  garment_id={r['garment_id']} url={r.get('image_url','(none)')}")

print("\n[OK] Phase 3C Step 2 complete.")

