"""
Step 1: Build Pilot Manifest for Phase 2C
Selects 13 representative garments across all required test conditions:
- Tops alone (packshots)
- Tops/outerwear with human models
- Jeans/trousers (bottoms)
- Footwear (including grey vignette backdrop)
- Accessories (bags/belts)
- White-on-white garment
"""
import sys, os, urllib.request, json, ssl
from PIL import Image
from io import BytesIO
sys.path.insert(0, os.path.abspath("."))
import certifi
from ai.rag.qdrant_client import qdrant_client

ssl_ctx = ssl.create_default_context(cafile=certifi.where())

# 13 Carefully selected candidate IDs representing every challenging scenario
CANDIDATE_CONFIG = [
    {
        "id": 2288,
        "archetype": "top_packshot",
        "description": "Black t-shirt, pure product packshot on white background",
        "has_human_model": False,
        "bg_type": "white"
    },
    {
        "id": 2049,
        "archetype": "white_on_white",
        "description": "White t-shirt on white background (critical edge bleed & fabric preservation test)",
        "has_human_model": False,
        "bg_type": "white"
    },
    {
        "id": 39727,
        "archetype": "top_packshot",
        "description": "Blue women's button-down shirt, structured packshot on white",
        "has_human_model": False,
        "bg_type": "white"
    },
    {
        "id": 21173,
        "archetype": "top_model",
        "description": "Grey shirt worn by human studio model (face, arms, hair)",
        "has_human_model": True,
        "bg_type": "white"
    },
    {
        "id": 20232,
        "archetype": "top_model",
        "description": "Striped blue knit sweater worn by human model",
        "has_human_model": True,
        "bg_type": "white"
    },
    {
        "id": 19342,
        "archetype": "outerwear_model",
        "description": "Solid black outerwear jacket worn by human model",
        "has_human_model": True,
        "bg_type": "white"
    },
    {
        "id": 7193,
        "archetype": "bottoms_jegging",
        "description": "Black jeggings on legs against white background",
        "has_human_model": False,
        "bg_type": "white"
    },
    {
        "id": 44581,
        "archetype": "bottoms_jeans",
        "description": "Navy slim-fit denim jeans packshot",
        "has_human_model": False,
        "bg_type": "white"
    },
    {
        "id": 57139,
        "archetype": "bottoms_trouser",
        "description": "Black slim tailored trousers packshot",
        "has_human_model": False,
        "bg_type": "white"
    },
    {
        "id": 2629,
        "archetype": "footwear_grey_bg",
        "description": "Black strappy sandal on prominent grey vignette studio backdrop",
        "has_human_model": False,
        "bg_type": "grey_vignette"
    },
    {
        "id": 50784,
        "archetype": "footwear_cream",
        "description": "Cream leather wedge sandal, fine straps on light background",
        "has_human_model": False,
        "bg_type": "off_white"
    },
    {
        "id": 3391,
        "archetype": "accessory_bag",
        "description": "White leather handbag with fine strap & stitching on white",
        "has_human_model": False,
        "bg_type": "white"
    },
    {
        "id": 14869,
        "archetype": "accessory_belt",
        "description": "Black leather belt with metal buckle, thin profile",
        "has_human_model": False,
        "bg_type": "white"
    }
]

os.makedirs("scratch/pilot_manifest", exist_ok=True)
os.makedirs("scratch/pilot_images/original", exist_ok=True)

manifest = []
print("=" * 65)
print("AUDITING PILOT GARMENTS (13 SELECTED ITEMS)")
print("=" * 65)

ids = [c["id"] for c in CANDIDATE_CONFIG]
qdrant_records = {r.id: r.payload for r in qdrant_client.retrieve("dressme_garments_bo2", ids=ids, with_payload=True)}

for config in CANDIDATE_CONFIG:
    gid = config["id"]
    payload = qdrant_records.get(gid, {})
    url = payload.get("image_url")
    name = payload.get("name")
    category = payload.get("category")
    article = payload.get("article_type")
    color = payload.get("color")

    # Download image locally to inspect dimensions and cache
    local_path = f"scratch/pilot_images/original/{gid}.jpg"
    if not os.path.exists(local_path):
        req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0"})
        with urllib.request.urlopen(req, context=ssl_ctx) as resp:
            img_bytes = resp.read()
        with open(local_path, "wb") as f:
            f.write(img_bytes)
    
    with Image.open(local_path) as im:
        width, height = im.size
        format_name = im.format

    entry = {
        "garment_id": gid,
        "category": category,
        "article_type": article,
        "name": name,
        "color": color,
        "original_image_url": url,
        "local_original_path": local_path,
        "resolution": f"{width}x{height}",
        "width": width,
        "height": height,
        "format": format_name,
        "background_type": config["bg_type"],
        "has_human_model": config["has_human_model"],
        "archetype": config["archetype"],
        "description": config["description"]
    }
    manifest.append(entry)

    print(f"[{entry['archetype']:18s}] ID {gid:5d}: {name[:32]:32s} | {entry['resolution']} | BG: {entry['background_type']} | Model: {entry['has_human_model']}")

manifest_path = "scratch/pilot_manifest.json"
with open(manifest_path, "w", encoding="utf-8") as f:
    json.dump(manifest, f, indent=2)

print("\n" + "=" * 65)
print(f"Manifest successfully generated with {len(manifest)} items: {manifest_path}")
print("=" * 65)
