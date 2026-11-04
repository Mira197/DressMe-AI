import json
import requests
from io import BytesIO
from PIL import Image

with open('dataset_benchmark_bo2/pilot_v3_audit_manifest_bo2.json', encoding='utf-8') as f:
    manifest = json.load(f)

smoke_candidates = [900000374, 900000401, 900000527, 900000749, 108775015, 116379047]
items = [g for g in manifest if g['garment_id'] in smoke_candidates]

print(f"Testing packshot downloads for {len(items)} smoke-test garments...")
for item in items:
    url = item['image_url']
    resp = requests.get(url, timeout=10)
    resp.raise_for_status()
    img = Image.open(BytesIO(resp.content)).convert('RGB')
    print(f"  [OK] ID {item['garment_id']} ({item['source_dataset']}): {item['name'][:35]} | Format: {img.format or 'RGB'} | Size: {img.size}")

print("\nAll smoke-test Cloudinary URLs verified successfully!")

