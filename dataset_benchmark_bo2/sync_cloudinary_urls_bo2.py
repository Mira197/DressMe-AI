"""
Sync Cloudinary secure_urls into pilot_normalized_bo2.json
==========================================================
Connects to Cloudinary, queries dressme_pilot_bo2/ assets,
and sets the exact secure_url for all 78 pilot garments.
"""
import sys, os, json
from dotenv import load_dotenv
import cloudinary, cloudinary.api

load_dotenv('.env.bo2', override=True)
load_dotenv('.env', override=False)

cloudinary.config(
    cloud_name=os.getenv('CLOUDINARY_CLOUD_NAME'),
    api_key=os.getenv('CLOUDINARY_API_KEY'),
    api_secret=os.getenv('CLOUDINARY_API_SECRET'),
    secure=True
)

res = cloudinary.api.resources(type='upload', prefix='dressme_pilot_bo2/', max_results=500)
resources = res.get('resources', [])
url_map = {r['public_id']: r['secure_url'] for r in resources}
print(f"Loaded {len(url_map)} assets from Cloudinary.")

with open('dataset_benchmark_bo2/pilot_normalized_bo2.json', 'r', encoding='utf-8') as f:
    records = json.load(f)

matched = 0
for r in records:
    fname = r.get('local_filename', '')
    name_no_ext = os.path.splitext(fname)[0]
    pub_id = f"dressme_pilot_bo2/{name_no_ext}"
    if pub_id in url_map:
        r['image_url'] = url_map[pub_id]
        matched += 1
    else:
        print(f"Warning: not found in Cloudinary: {pub_id}")

with open('dataset_benchmark_bo2/pilot_normalized_bo2.json', 'w', encoding='utf-8') as f:
    json.dump(records, f, indent=2, ensure_ascii=False)

print(f"Updated {matched}/{len(records)} records with verified HTTPS Cloudinary URLs.")

