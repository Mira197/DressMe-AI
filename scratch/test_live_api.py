import urllib.request
import json

base_url = 'http://127.0.0.1:8000/api/bo2/recommendations'
occasions = ['Casual', 'Work', 'University', 'Evening']

for occ in occasions:
    url = f'{base_url}?occasion={occ}&catalog_mode=pilot_v3'
    req = urllib.request.urlopen(url)
    data = json.loads(req.read().decode('utf-8'))
    outfits = data.get('top_3_outfits', [])
    print(f'Occasion: {occ} -> {len(outfits)} outfits')
    for o in outfits:
        g_names = [g['name'][:25] for g in o['garments']]
        g_imgs = [bool(g.get('image_url')) for g in o['garments']]
        rank = o['rank']
        title = o['title']
        score = o['style_match_percent']
        print(f"   Rank {rank}: {title} ({score}%) | {g_names} | Images all valid: {all(g_imgs)}")
