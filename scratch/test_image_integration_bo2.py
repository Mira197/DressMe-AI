"""
BO2 Image Integration Test
Verifies the full chain: Cloudinary -> Qdrant -> Backend API

Run after batch upload is complete:
  python scratch/test_image_integration_bo2.py
"""
import os, sys, ssl, json, urllib.request
sys.path.insert(0, os.path.abspath("."))
import certifi
from pathlib import Path
from dotenv import dotenv_values

bo2_env = dotenv_values(".env.bo2")
CLOUD_NAME = bo2_env.get("CLOUDINARY_CLOUD_NAME")

import cloudinary, cloudinary.api
cloudinary.config(
    cloud_name=bo2_env.get("CLOUDINARY_CLOUD_NAME"),
    api_key=bo2_env.get("CLOUDINARY_API_KEY"),
    api_secret=bo2_env.get("CLOUDINARY_API_SECRET"),
    secure=True,
)

from ai.rag.qdrant_client import qdrant_client
ssl_ctx = ssl.create_default_context(cafile=certifi.where())

print("=" * 55)
print("TEST 1 — Cloudinary upload count")
print("=" * 55)
total_cld = 0
nc = None
while True:
    kw = {"type": "upload", "prefix": "dressme_garments/", "max_results": 500}
    if nc: kw["next_cursor"] = nc
    r = cloudinary.api.resources(**kw)
    total_cld += len(r.get("resources", []))
    nc = r.get("next_cursor")
    if not nc: break
print(f"  Cloudinary garments uploaded: {total_cld}/919")

print()
print("=" * 55)
print("TEST 2 — Qdrant image_url coverage")
print("=" * 55)
with_url, without_url = 0, 0
sample_urls, missing_sample = [], []
offset = None
while True:
    recs, offset = qdrant_client.scroll(
        "dressme_garments_bo2", limit=250, offset=offset,
        with_payload=True, with_vectors=False
    )
    for rec in recs:
        url = (rec.payload or {}).get("image_url")
        if url:
            with_url += 1
            if len(sample_urls) < 5:
                sample_urls.append((rec.id, url))
        else:
            without_url += 1
            if len(missing_sample) < 3:
                missing_sample.append(rec.id)
    if offset is None:
        break
print(f"  With image_url: {with_url}")
print(f"  Missing: {without_url}")
if missing_sample:
    print(f"  Sample missing IDs: {missing_sample}")

print()
print("=" * 55)
print("TEST 3 — 5 sample Cloudinary URL reachability")
print("=" * 55)
for gid, url in sample_urls:
    try:
        req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0"})
        with urllib.request.urlopen(req, timeout=10, context=ssl_ctx) as resp:
            ct = resp.headers.get("Content-Type", "")
            print(f"  [{gid}] {resp.status} {ct[:20]}  {url[-50:]}")
    except Exception as e:
        print(f"  [{gid}] FAIL: {e}")

print()
print("=" * 55)
print("TEST 4 — Backend API /api/bo2/recommendations")
print("=" * 55)
try:
    api_url = "http://127.0.0.1:8000/api/bo2/recommendations?occasion=University&season=Fall"
    req = urllib.request.Request(api_url, headers={"Accept": "application/json"})
    with urllib.request.urlopen(req, timeout=30) as resp:
        data = json.loads(resp.read())
    outfits = data.get("top_3_outfits", [])
    print(f"  Outfits returned: {len(outfits)}")
    for outfit in outfits[:1]:
        garments = outfit.get("garments", [])
        print(f"  Outfit: {outfit.get('title')}  ({len(garments)} garments)")
        for g in garments:
            url = g.get("image_url")
            status_str = "OK" if url else "MISSING"
            print(f"    [{status_str}] {g.get('name','?')} | {url or 'None'}")
except Exception as e:
    print(f"  API call failed: {e}")

print()
print("=" * 55)
print("SUMMARY")
print("=" * 55)
print(f"  Cloudinary: {total_cld}/919 uploaded")
print(f"  Qdrant:     {with_url}/919 have image_url")
print(f"  Missing:    {without_url}")
