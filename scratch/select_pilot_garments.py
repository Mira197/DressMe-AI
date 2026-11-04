"""
Select 12-15 representative garments from Qdrant for Phase 2C Pilot.
Criteria:
- 2-3 tops alone (packshots)
- 2-3 tops/outerwear worn by human models
- 2 bottoms (jeans/trousers)
- 2 footwear (including grey/tinted backgrounds)
- 2 accessories (bags/belts/watches)
- At least 1 white/light garment on white background
"""
import sys, os, urllib.request, json
from PIL import Image
from io import BytesIO
sys.path.insert(0, os.path.abspath("."))
from ai.rag.qdrant_client import qdrant_client

print("Scrolling Qdrant garments...")
all_points = []
offset = None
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

print(f"Total garments retrieved: {len(all_points)}")

# Categorize points by category
by_cat = {}
for p in all_points:
    cat = (p.payload or {}).get("category", "other").lower()
    by_cat.setdefault(cat, []).append(p)

for c, items in by_cat.items():
    print(f"Category '{c}': {len(items)} items")

# Let's inspect some candidates
# We want to check specific garment IDs that we've seen in our tests:
# Tops packshots vs model:
# 2288: Nike Women Black T-shirt (packshot)
# 39727: Arrow Woman Blue Shirt (packshot / model?)
# 39386: s.Oliver Women Grey Shirt (model)
# 19342: United Colors of Benetton Women Solid Black Jacket (model)
# 47501: Wrangler Women Felt Blue Sweater (model)
# 57139: Elle Women Black Etra Slim Fit Trou (packshot/flat)
# 44581: Lee Rinse Navy Blue Slim Fit Jeans (packshot/flat)
# 34455: Carlton London Women Four Strapped Black Sandal (grey vignette background!)
# 34455 or Clarks Wedges (12531 / wedges): packshot
# 1638: Swimming goggles or accessory
# Let's search for white/light garments:
white_items = [p for p in all_points if 'white' in ((p.payload or {}).get('color') or '').lower() or 'cream' in ((p.payload or {}).get('color') or '').lower()]
print(f"White/Cream garments found: {len(white_items)}")
for w in white_items[:10]:
    payload = w.payload or {}
    print(f"  ID {w.id}: {payload.get('name')} | {payload.get('color')} | {payload.get('category')} | {payload.get('image_url')}")
