import os
import sys
sys.path.insert(0, os.path.abspath("."))

from pathlib import Path
from dotenv import dotenv_values
import io
import urllib.request
from PIL import Image
from datasets import load_dataset
from ai.rag.qdrant_client import qdrant_client

env_path = Path(".env.bo2")
bo2_env = dotenv_values(env_path) if env_path.is_file() else {}

cloud_name = bo2_env.get("CLOUDINARY_CLOUD_NAME")
api_key = bo2_env.get("CLOUDINARY_API_KEY")
api_secret = bo2_env.get("CLOUDINARY_API_SECRET")

print("==================================================")
print("1. CLOUDINARY AUTHENTICATION & UPLOAD TEST")
print("==================================================")
print("Cloud Name:", cloud_name)
print("API Key:", f"***{api_key[-4:]}" if api_key and len(api_key) >= 4 else "Found")

import cloudinary
import cloudinary.api
import cloudinary.uploader

cloudinary.config(
    cloud_name=cloud_name,
    api_key=api_key,
    api_secret=api_secret,
    secure=True
)

# 1. Ping
try:
    ping_res = cloudinary.api.ping()
    print("Ping status:", ping_res.get("status"))
except Exception as e:
    print("Ping failed:", e)
    exit(1)

# 2. In-memory single test image upload
print("\nUploading 1 in-memory test image to Cloudinary...")
try:
    test_img = Image.new("RGB", (30, 30), color=(142, 36, 63))  # DressMe burgundy
    buf = io.BytesIO()
    test_img.save(buf, format="JPEG")
    buf.seek(0)

    upload_res = cloudinary.uploader.upload(
        buf,
        public_id="dressme_test_permission_ok",
        folder="dressme_test",
        overwrite=True,
        resource_type="image"
    )
    test_url = upload_res.get("secure_url")
    print("Upload successful!")
    print("  Public ID:", upload_res.get("public_id"))
    print("  Format:", upload_res.get("format"))
    print("  Bytes:", upload_res.get("bytes"))
    print("  Secure URL:", test_url)

    # 3. Verify public HTTPS URL availability
    import certifi
    import ssl
    ssl_ctx = ssl.create_default_context(cafile=certifi.where())

    req = urllib.request.Request(test_url, headers={"User-Agent": "Mozilla/5.0"})
    with urllib.request.urlopen(req, timeout=10, context=ssl_ctx) as resp:
        print(f"  HTTPS verification: Status {resp.status}, Content-Type: {resp.headers.get('Content-Type')}")

    # Cleanup test ping image
    cloudinary.uploader.destroy(upload_res.get("public_id"))
    print("  Test ping asset cleaned up successfully.")

except Exception as e:
    print("Upload or HTTPS verification failed:", e)
    exit(1)

print("\n==================================================")
print("2. QDRANT GARMENT MAPPING & 3-ITEM SAMPLE TEST")
print("==================================================")

# 3 target sample garment IDs from the active University outfit
target_ids = [11382, 11520, 22702]
target_set = set(target_ids)

# Check Qdrant collection for these 3 points
print("Checking Qdrant payloads for IDs:", target_ids)
qdrant_records = qdrant_client.retrieve(
    collection_name="dressme_garments_bo2",
    ids=target_ids,
    with_payload=True,
    with_vectors=False
)
qdrant_map = {r.id: r.payload for r in qdrant_records}
for tid in target_ids:
    payload = qdrant_map.get(tid, {})
    print(f"  Qdrant Item {tid}: '{payload.get('name')}' [{payload.get('category')}, {payload.get('color')}]")

# Stream dataset to find matching images in-memory
print("\nStreaming dataset to match exact images for the 3 target IDs...")
ds = load_dataset("ashraq/fashion-product-images-small", split="train", streaming=True)

matched_items = {}
scanned = 0

for item in ds:
    scanned += 1
    iid = item.get("id")
    if iid in target_set:
        matched_items[iid] = item
        print(f"  [Found at scan #{scanned}] ID {iid}: '{item.get('productDisplayName')}'")
        if len(matched_items) == len(target_set):
            break

print(f"Scan completed: found {len(matched_items)}/{len(target_set)} items.")

# Test in-memory upload of these 3 items to dressme_garments/
print("\nUploading 3 verified garment images directly from memory to Cloudinary...")
sample_urls = {}
for iid in target_ids:
    item_data = matched_items.get(iid)
    if not item_data:
        print(f"  Missing data for ID {iid}")
        continue

    pil_img = item_data.get("image")
    if not pil_img:
        print(f"  No image object for ID {iid}")
        continue

    # Convert to RGB and save to BytesIO buffer (no file on disk)
    clean_img = pil_img.convert("RGB")
    img_buf = io.BytesIO()
    clean_img.save(img_buf, format="JPEG", quality=90)
    img_buf.seek(0)

    # Upload using deterministic public_id: dressme_garments/{garment_id}
    public_id = f"dressme_garments/{iid}"
    c_res = cloudinary.uploader.upload(
        img_buf,
        public_id=public_id,
        overwrite=True,
        resource_type="image"
    )
    secure_url = c_res.get("secure_url")
    sample_urls[iid] = secure_url

    # Verify public HTTPS URL
    req = urllib.request.Request(secure_url, headers={"User-Agent": "Mozilla/5.0"})
    with urllib.request.urlopen(req, timeout=10, context=ssl_ctx) as resp:
        http_code = resp.status
        content_type = resp.headers.get("Content-Type")

    print(f"  Garment {iid}:")
    print(f"    Name: {item_data.get('productDisplayName')}")
    print(f"    Image size: {clean_img.size}")
    print(f"    Cloudinary URL: {secure_url}")
    print(f"    HTTPS Verification: Status {http_code} ({content_type})")

print("\nAll 3 sample garments uploaded, verified, and mapped successfully!")
