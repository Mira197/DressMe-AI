import urllib.request
import json
import sys

base_url = 'http://127.0.0.1:8000/api/bo2/recommendations'
occasions = ['Casual', 'Work', 'University', 'Evening']
catalogs = ['pilot_v3', 'pilot_v2', 'production']

all_passed = True

for cat in catalogs:
    print(f"\n==========================================")
    print(f"Testing Catalog Mode: {cat}")
    print(f"==========================================")
    for occ in occasions:
        url = f'{base_url}?occasion={occ}&catalog_mode={cat}'
        try:
            req = urllib.request.urlopen(url, timeout=30)
            data = json.loads(req.read().decode('utf-8'))
            outfits = data.get('top_3_outfits', [])
            print(f"\nOccasion: {occ} ({len(outfits)} outfits)")
            if len(outfits) != 3:
                print(f"  FAIL: Expected 3 outfits, got {len(outfits)}")
                all_passed = False
            for o in outfits:
                rank = o.get('rank')
                title = o.get('title')
                score = o.get('style_match_percent')
                garments = o.get('garments', [])
                g_names = [g.get('name', '')[:25] for g in garments]
                g_imgs = [g.get('image_url') for g in garments]
                valid_imgs = all(img and 'res.cloudinary.com' in img for img in g_imgs)
                print(f"  Rank #{rank}: {title} ({score}%) | {len(garments)} items: {g_names} | Cloudinary images valid: {valid_imgs}")
                if not valid_imgs:
                    print(f"    FAIL: Invalid or missing Cloudinary image URL in outfit!")
                    all_passed = False
                if len(garments) < 2:
                    print(f"    FAIL: Outfit has fewer than 2 items!")
                    all_passed = False
        except Exception as e:
            print(f"  ERROR calling {url}: {e}")
            all_passed = False

if all_passed:
    print("\n>>> ALL LIVE API ENDPOINT CHECKS PASSED FOR ALL MODES AND OCCASIONS! <<<")
else:
    print("\n>>> SOME CHECKS FAILED! <<<")
    sys.exit(1)
