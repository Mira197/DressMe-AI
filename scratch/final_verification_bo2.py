"""
Final Verification Script for DressMe BO2 Cloudinary & Qdrant Integration
Performs read-only validation:
1. Validates all points in Qdrant collection 'dressme_garments_bo2' (919 total):
   - checks image_url presence and format
   - verifies point ID == payload['garment_id'] == ID in image_url filename
2. Cloudinary asset inventory check
3. Network reachability & HTTP status check for sample thumbnails
4. Backend API endpoint check (/api/bo2/recommendations)
"""
import sys, os, ssl, json, random, urllib.request
sys.path.insert(0, os.path.abspath("."))
import certifi
from dotenv import dotenv_values

bo2_env = dotenv_values(".env.bo2")
CLOUD_NAME = bo2_env.get("CLOUDINARY_CLOUD_NAME")
API_KEY = bo2_env.get("CLOUDINARY_API_KEY")
API_SECRET = bo2_env.get("CLOUDINARY_API_SECRET")

import cloudinary, cloudinary.api
cloudinary.config(
    cloud_name=CLOUD_NAME,
    api_key=API_KEY,
    api_secret=API_SECRET,
    secure=True,
)

from ai.rag.qdrant_client import qdrant_client
ssl_ctx = ssl.create_default_context(cafile=certifi.where())

results = {
    "qdrant_total_scrolled": 0,
    "qdrant_with_valid_url": 0,
    "qdrant_missing_url": 0,
    "qdrant_mismatched_ids": [],
    "cloudinary_total_assets": 0,
    "sample_http_checks": [],
    "backend_api_verified": False,
    "api_garments_checked": 0,
    "api_garments_with_url": 0,
    "errors": []
}

print("=" * 60)
print("1. QDRANT GARMENTS AUDIT (ALL POINTS)")
print("=" * 60)

offset = None
all_points = []
while True:
    records, offset = qdrant_client.scroll(
        "dressme_garments_bo2",
        limit=250,
        offset=offset,
        with_payload=True,
        with_vectors=False,
    )
    for rec in records:
        all_points.append(rec)
    if offset is None:
        break

results["qdrant_total_scrolled"] = len(all_points)

expected_url_prefix = f"https://res.cloudinary.com/{CLOUD_NAME}/image/upload/dressme_garments/"

for rec in all_points:
    payload = rec.payload or {}
    url = payload.get("image_url")
    gid_payload = payload.get("garment_id")
    point_id = rec.id

    if not url:
        results["qdrant_missing_url"] += 1
        results["errors"].append(f"Point {point_id} is missing image_url")
        continue

    # Validate URL structure and ID match
    # Expected: https://res.cloudinary.com/<cloud>/image/upload/dressme_garments/<gid>.jpg
    filename = url.split("/")[-1]
    url_id = filename.replace(".jpg", "")

    id_matches = (str(point_id) == str(gid_payload) == str(url_id))
    valid_prefix = url.startswith(expected_url_prefix)

    if not valid_prefix or not id_matches:
        results["qdrant_mismatched_ids"].append({
            "point_id": point_id,
            "payload_gid": gid_payload,
            "url_id": url_id,
            "url": url,
            "valid_prefix": valid_prefix
        })
    else:
        results["qdrant_with_valid_url"] += 1

print(f"Total Qdrant points found:     {results['qdrant_total_scrolled']}/919")
print(f"Points with valid image_url:    {results['qdrant_with_valid_url']}/919")
print(f"Missing image_url count:       {results['qdrant_missing_url']}")
print(f"Mismatched ID count:           {len(results['qdrant_mismatched_ids'])}")

print("\n" + "=" * 60)
print("2. CLOUDINARY ASSET COUNT")
print("=" * 60)
try:
    total_cld = 0
    nc = None
    while True:
        kw = {"type": "upload", "prefix": "dressme_garments/", "max_results": 500}
        if nc: kw["next_cursor"] = nc
        r = cloudinary.api.resources(**kw)
        total_cld += len(r.get("resources", []))
        nc = r.get("next_cursor")
        if not nc: break
    results["cloudinary_total_assets"] = total_cld
    print(f"Total Cloudinary assets in dressme_garments/: {total_cld}/919")
except Exception as e:
    results["errors"].append(f"Cloudinary API error: {e}")
    print(f"Cloudinary API error: {e}")

print("\n" + "=" * 60)
print("3. SAMPLE THUMBNAIL REACHABILITY & CONTENT-TYPE")
print("=" * 60)
sample_points = random.sample(all_points, min(10, len(all_points)))
for rec in sample_points:
    url = (rec.payload or {}).get("image_url")
    gid = rec.id
    try:
        req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0"})
        with urllib.request.urlopen(req, timeout=10, context=ssl_ctx) as resp:
            ct = resp.headers.get("Content-Type", "")
            cl = resp.headers.get("Content-Length", "unknown")
            status = resp.status
            results["sample_http_checks"].append({
                "id": gid,
                "status": status,
                "content_type": ct,
                "size_bytes": cl,
                "url": url
            })
            print(f"  Garment #{gid:5d} -> HTTP {status} | {ct} | {cl} bytes")
    except Exception as e:
        results["sample_http_checks"].append({"id": gid, "error": str(e)})
        results["errors"].append(f"HTTP check failed for garment {gid}: {e}")
        print(f"  Garment #{gid:5d} -> FAILED: {e}")

print("\n" + "=" * 60)
print("4. BACKEND API ENDPOINT VERIFICATION")
print("=" * 60)
try:
    api_url = "http://127.0.0.1:8000/api/bo2/recommendations?occasion=Work&season=Spring"
    req = urllib.request.Request(api_url, headers={"Accept": "application/json"})
    with urllib.request.urlopen(req, timeout=30) as resp:
        data = json.loads(resp.read())
    
    outfits = data.get("top_3_outfits", [])
    print(f"API returned {len(outfits)} outfits for occasion=Work, season=Spring")
    results["backend_api_verified"] = len(outfits) > 0
    
    for i, o in enumerate(outfits, 1):
        garments = o.get("garments", [])
        print(f"  Outfit {i}: '{o.get('title')}' ({len(garments)} garments)")
        for g in garments:
            results["api_garments_checked"] += 1
            g_url = g.get("image_url")
            g_name = g.get("name", "Unknown")
            if g_url and "https://res.cloudinary.com/" in g_url and g_url.endswith(".jpg"):
                results["api_garments_with_url"] += 1
                img_id = g_url.split("/")[-1].replace(".jpg", "")
                print(f"    [OK] {g_name[:35]:35s} | ID:{img_id:6s} | {g_url}")
            else:
                results["errors"].append(f"API garment '{g_name}' has invalid or missing url: {g_url}")
                print(f"    [FAIL] {g_name[:35]:35s} | url={g_url}")
except Exception as e:
    results["errors"].append(f"Backend API check failed: {e}")
    print(f"Backend API check error: {e}")

print("\n" + "=" * 60)
print("FINAL VERIFICATION SUMMARY")
print("=" * 60)
all_ok = (
    results["qdrant_total_scrolled"] == 919 and
    results["qdrant_with_valid_url"] == 919 and
    results["qdrant_missing_url"] == 0 and
    len(results["qdrant_mismatched_ids"]) == 0 and
    results["cloudinary_total_assets"] == 919 and
    len(results["errors"]) == 0
)

print(f"All 919 Qdrant items have valid URL:     {'YES [PASS]' if results['qdrant_with_valid_url'] == 919 else 'NO [FAIL]'}")
print(f"All thumbnails match garment IDs:         {'YES [PASS]' if len(results['qdrant_mismatched_ids']) == 0 else 'NO [FAIL]'}")
print(f"Cloudinary assets count (919 expected):    {results['cloudinary_total_assets']}/919 {'[PASS]' if results['cloudinary_total_assets'] == 919 else '[FAIL]'}")
print(f"Sample thumbnail HTTP 200 OK:             {len([c for c in results['sample_http_checks'] if c.get('status') == 200])}/10")
print(f"Backend API exposes valid image_urls:     {'YES [PASS]' if results['api_garments_checked'] > 0 and results['api_garments_checked'] == results['api_garments_with_url'] else 'NO [FAIL]'}")
print(f"Remaining errors:                         {len(results['errors'])}")

if all_ok:
    print("\n>>> OVERALL RESULT: ALL CHECKS PASSED PERFECTLY <<<")
else:
    print(f"\n>>> ISSUES DETECTED: {len(results['errors'])} <<<")
