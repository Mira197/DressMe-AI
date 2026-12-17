"""
BO2 Phase 3B Pilot — Step 8: Generate HTML Comparison Gallery
=============================================================
Creates dataset_benchmark_bo2/pilot_comparison_gallery_bo2.html with:
  Section 1: Pilot garment grid (ZooClaw vs H&M side-by-side)
  Section 2: Recommendation test results per occasion
  Section 3: VTO-ready garments preview
"""

import sys, os, json, base64
sys.path.insert(0, 'd:/5emeesprit/PI/DressMe-AI')

NORMALIZED_PATH  = 'dataset_benchmark_bo2/pilot_normalized_bo2.json'
PILOT_IMG_DIR    = 'dataset_benchmark_bo2/images_pilot_bo2'
REC_RESULTS_PATH = 'dataset_benchmark_bo2/recommendation_test_results_bo2.json'
VTO_REPORT_PATH  = 'dataset_benchmark_bo2/vto_validation_report_bo2.json'
VTO_OUTPUT_DIR   = 'dataset_benchmark_bo2/vto_test_pilot_bo2'
OUTPUT_PATH      = 'dataset_benchmark_bo2/pilot_comparison_gallery_bo2.html'

CSS = """
* { box-sizing: border-box; margin: 0; padding: 0; }
body { font-family: 'Segoe UI', Arial, sans-serif; background: #0f0f13; color: #e8e8f0; min-height: 100vh; }
header { background: linear-gradient(135deg, #1a1a2e 0%, #16213e 50%, #0f3460 100%);
    padding: 40px 30px; text-align: center; border-bottom: 2px solid #e94560; }
header h1 { font-size: 2.5rem; color: #fff; letter-spacing: 2px; margin-bottom: 8px; }
header p  { color: #a8a8c0; font-size: 1.1rem; }
.badge { display: inline-block; padding: 4px 12px; border-radius: 20px; font-size: 0.8rem;
    font-weight: 600; margin: 2px; }
.badge-zooclaw { background: #e94560; color: #fff; }
.badge-hm      { background: #0f3460; color: #fff; border: 1px solid #4fc3f7; }
.badge-pilot   { background: #2e7d32; color: #fff; }
section { padding: 40px 20px; max-width: 1400px; margin: 0 auto; }
section h2 { font-size: 1.8rem; color: #e94560; margin-bottom: 20px;
    border-bottom: 1px solid #333; padding-bottom: 10px; }
.grid { display: grid; grid-template-columns: repeat(auto-fill, minmax(220px, 1fr)); gap: 20px; }
.card { background: #1a1a2e; border-radius: 12px; overflow: hidden;
    border: 1px solid #2a2a4a; transition: transform 0.2s; }
.card:hover { transform: translateY(-4px); border-color: #e94560; }
.card img { width: 100%; height: 280px; object-fit: cover; display: block; }
.card-body { padding: 14px; }
.card-body h4 { font-size: 0.9rem; color: #e8e8f0; margin-bottom: 6px; white-space: nowrap;
    overflow: hidden; text-overflow: ellipsis; }
.card-meta { font-size: 0.75rem; color: #7a7a9a; line-height: 1.6; }
.cat-badge { display: inline-block; padding: 2px 8px; border-radius: 10px; font-size: 0.7rem;
    font-weight: 600; margin-bottom: 6px; }
.cat-tops       { background: #4a1a5a; color: #e0a0ff; }
.cat-bottoms    { background: #1a3a4a; color: #80d8ff; }
.cat-outerwear  { background: #3a2a1a; color: #ffcc80; }
.cat-footwear   { background: #1a4a1a; color: #a5d6a7; }
.cat-accessories { background: #4a3a1a; color: #ffe082; }
.stats-grid { display: grid; grid-template-columns: repeat(auto-fit, minmax(200px, 1fr)); gap: 16px; margin-bottom: 30px; }
.stat-box { background: #1a1a2e; border: 1px solid #2a2a4a; border-radius: 10px;
    padding: 20px; text-align: center; }
.stat-box .num { font-size: 2.5rem; font-weight: 700; color: #e94560; }
.stat-box .label { font-size: 0.85rem; color: #7a7a9a; margin-top: 4px; }
.occasion-grid { display: grid; grid-template-columns: repeat(auto-fit, minmax(300px, 1fr)); gap: 20px; }
.occasion-card { background: #1a1a2e; border: 1px solid #2a2a4a; border-radius: 12px; padding: 20px; }
.occasion-card h3 { color: #4fc3f7; margin-bottom: 14px; }
.comparison-row { display: flex; justify-content: space-between; margin-bottom: 8px; }
.comparison-label { font-size: 0.8rem; color: #7a7a9a; }
.comparison-val   { font-size: 0.9rem; font-weight: 600; }
.val-pilot    { color: #a5d6a7; }
.val-baseline { color: #ffcc80; }
.sep { margin: 4px 0; border-color: #2a2a4a; }
.vto-grid { display: grid; grid-template-columns: repeat(auto-fill, minmax(250px, 1fr)); gap: 20px; }
.vto-card { background: #1a1a2e; border-radius: 12px; overflow: hidden;
    border: 1px solid #2a2a4a; }
.vto-card img { width: 100%; height: 320px; object-fit: contain; background: #fff; display: block; }
.vto-card .vto-body { padding: 14px; }
.ready-badge { display: inline-block; padding: 3px 10px; border-radius: 10px; font-size: 0.75rem; font-weight: 700; }
.ready-yes { background: #1b5e20; color: #a5d6a7; }
.ready-no  { background: #5a1a1a; color: #ef9a9a; }
footer { text-align: center; padding: 30px; color: #7a7a9a; font-size: 0.85rem;
    border-top: 1px solid #2a2a4a; margin-top: 40px; }
"""


def load_json_safe(path):
    if os.path.exists(path):
        with open(path, encoding='utf-8') as f:
            return json.load(f)
    return None


def img_to_b64(path: str) -> str:
    """Encode image as base64 data URI."""
    if not os.path.exists(path):
        return ''
    try:
        with open(path, 'rb') as f:
            data = f.read()
        return 'data:image/jpeg;base64,' + base64.b64encode(data).decode()
    except Exception:
        return ''


def cat_class(cat: str) -> str:
    return f"cat-{cat.replace(' ', '-')}"


def garment_card(rec: dict) -> str:
    fname  = rec.get('local_filename', '')
    img_path = os.path.join(PILOT_IMG_DIR, fname)
    b64 = img_to_b64(img_path)
    img_tag = f'<img src="{b64}" alt="{rec.get("name","")}">' if b64 else '<div style="height:280px;background:#111;display:flex;align-items:center;justify-content:center;color:#555">No Image</div>'

    src = rec.get('source_dataset', 'unknown')
    src_badge_cls = 'badge-zooclaw' if src == 'zooclaw' else 'badge-hm'
    src_label = 'ZooClaw' if src == 'zooclaw' else 'H&M'

    return f'''
<div class="card">
  {img_tag}
  <div class="card-body">
    <span class="cat-badge {cat_class(rec.get("category",""))}">{rec.get("category","").upper()}</span>
    <span class="badge {src_badge_cls}">{src_label}</span>
    <h4>{rec.get("name","N/A")}</h4>
    <div class="card-meta">
      🎨 {rec.get("color","N/A")} &nbsp;|&nbsp; 👤 {rec.get("gender","N/A")}<br>
      🏷️ {rec.get("article_type","N/A")}<br>
      🌿 {rec.get("season","N/A")} &nbsp;|&nbsp; 💼 {rec.get("usage","N/A")}<br>
      <span style="color:#555">ID: {rec.get("garment_id","N/A")}</span>
    </div>
  </div>
</div>'''


def occasion_section(rec_results: dict) -> str:
    if not rec_results:
        return '<p style="color:#7a7a9a">Recommendation test results not available.</p>'

    cards = []
    comparison = rec_results.get('comparison', {})
    for occasion, comp in comparison.items():
        p_cats = comp.get('pilot', {}).get('categories', {})
        b_cats = comp.get('baseline', {}).get('categories', {})
        p_total = comp.get('pilot', {}).get('total_candidates', 0)
        b_total = comp.get('baseline', {}).get('total_candidates', 0)

        rows = ''
        for cat in ['tops', 'bottoms', 'footwear', 'outerwear', 'accessories']:
            p_v = p_cats.get(cat, 0)
            b_v = b_cats.get(cat, 0)
            rows += f'''
<div class="comparison-row">
  <span class="comparison-label">{cat}</span>
  <span><span class="comparison-val val-pilot">{p_v}</span>
  <span style="color:#444">vs</span>
  <span class="comparison-val val-baseline">{b_v}</span></span>
</div>'''

        cards.append(f'''
<div class="occasion-card">
  <h3>🎯 {occasion}</h3>
  <div style="font-size:0.8rem;margin-bottom:12px;">
    <span style="color:#a5d6a7">●</span> Pilot <span style="color:#ffcc80">●</span> Baseline
  </div>
  {rows}
  <hr class="sep">
  <div class="comparison-row">
    <span class="comparison-label"><strong>Total</strong></span>
    <span><span class="comparison-val val-pilot">{p_total}</span>
    <span style="color:#444"> vs </span>
    <span class="comparison-val val-baseline">{b_total}</span></span>
  </div>
</div>''')

    return f'<div class="occasion-grid">{"".join(cards)}</div>'


def vto_section(vto_report: dict) -> str:
    if not vto_report:
        return '<p style="color:#7a7a9a">VTO validation results not available.</p>'

    results = vto_report.get('results', [])
    cards = []
    for res in results:
        if 'error' in res:
            continue
        out_file = res.get('output_file', '')
        img_path = os.path.join(VTO_OUTPUT_DIR, out_file)
        b64 = img_to_b64(img_path)
        img_tag = (f'<img src="{b64}" alt="{res.get("name","")}">'
                   if b64 else '<div style="height:320px;background:#eee;display:flex;align-items:center;justify-content:center;color:#999">No Image</div>')

        vto_ready = res.get('vto_ready', False)
        ready_cls = 'ready-yes' if vto_ready else 'ready-no'
        ready_txt = '✓ VTO Ready' if vto_ready else '✗ Background Issue'

        bg_type = res.get('background_type', 'unknown')
        orig_sz = f"{res.get('original_size', ['?','?'])[0]}×{res.get('original_size', ['?','?'])[1]}"
        proc_sz = f"{res.get('processed_size', ['?','?'])[0]}×{res.get('processed_size', ['?','?'])[1]}"

        src = res.get('source_dataset', 'unknown')
        src_label = 'ZooClaw' if src == 'zooclaw' else 'H&M'

        cards.append(f'''
<div class="vto-card">
  {img_tag}
  <div class="vto-body">
    <span class="cat-badge {cat_class(res.get("category",""))}">{res.get("category","").upper()}</span>
    <span class="badge {"badge-zooclaw" if src=="zooclaw" else "badge-hm"}">{src_label}</span>
    <h4 style="margin-top:8px;font-size:0.9rem">{res.get("name","N/A")[:45]}</h4>
    <div class="card-meta">
      Original: {orig_sz} → Processed: {proc_sz}<br>
      Background: {bg_type}<br>
      <span class="ready-badge {ready_cls}" style="margin-top:6px;display:inline-block">{ready_txt}</span>
    </div>
  </div>
</div>''')

    return f'<div class="vto-grid">{"".join(cards)}</div>'


def main():
    print("Loading data for gallery generation...")
    normalized = load_json_safe(NORMALIZED_PATH) or []
    rec_results = load_json_safe(REC_RESULTS_PATH)
    vto_report  = load_json_safe(VTO_REPORT_PATH)

    zoo_items = [r for r in normalized if r.get('source_dataset') == 'zooclaw']
    hm_items  = [r for r in normalized if r.get('source_dataset') == 'hm']

    # Stats
    total = len(normalized)
    zoo_count = len(zoo_items)
    hm_count  = len(hm_items)
    cat_counts = {}
    for r in normalized:
        cat = r.get('category', 'unknown')
        cat_counts[cat] = cat_counts.get(cat, 0) + 1

    pilot_pts = rec_results.get('pilot_points', total) if rec_results else total
    prod_pts  = rec_results.get('production_points', 919) if rec_results else 919

    # Section 1: Stats
    stats_html = f'''
<div class="stats-grid">
  <div class="stat-box"><div class="num">{total}</div><div class="label">Total Pilot Garments</div></div>
  <div class="stat-box"><div class="num">{zoo_count}</div><div class="label">ZooClaw</div></div>
  <div class="stat-box"><div class="num">{hm_count}</div><div class="label">H&amp;M</div></div>
  <div class="stat-box"><div class="num">{prod_pts}</div><div class="label">Production Collection</div></div>
  <div class="stat-box"><div class="num">{cat_counts.get("tops",0)}</div><div class="label">Tops</div></div>
  <div class="stat-box"><div class="num">{cat_counts.get("bottoms",0)}</div><div class="label">Bottoms</div></div>
  <div class="stat-box"><div class="num">{cat_counts.get("footwear",0)}</div><div class="label">Footwear</div></div>
  <div class="stat-box"><div class="num">{cat_counts.get("outerwear",0)}</div><div class="label">Outerwear</div></div>
  <div class="stat-box"><div class="num">{cat_counts.get("accessories",0)}</div><div class="label">Accessories</div></div>
</div>'''

    # Section 2: ZooClaw garments grid
    zoo_cards = ''.join(garment_card(r) for r in zoo_items)
    hm_cards  = ''.join(garment_card(r) for r in hm_items)

    html = f'''<!DOCTYPE html>
<html lang="fr">
<head>
<meta charset="UTF-8">
<meta name="viewport" content="width=device-width, initial-scale=1.0">
<title>DressMe-AI BO2 — Phase 3B Pilot Gallery</title>
<style>{CSS}</style>
</head>
<body>

<header>
  <h1>👗 DressMe-AI BO2 — Phase 3B Pilot Gallery</h1>
  <p>Hybrid Catalog Pilot: 50 ZooClaw + 50 H&M Garments</p>
  <p style="margin-top:8px">
    <span class="badge badge-zooclaw">ZooClaw-Fashion</span>
    <span class="badge badge-hm">H&M</span>
    <span class="badge badge-pilot">Pilot Collection</span>
  </p>
</header>

<section>
  <h2>📊 Pilot Statistics</h2>
  {stats_html}
</section>

<section>
  <h2>👕 ZooClaw Garments ({zoo_count})</h2>
  <div class="grid">
    {zoo_cards if zoo_cards else '<p style="color:#7a7a9a">No ZooClaw images available.</p>'}
  </div>
</section>

<section>
  <h2>🛍️ H&amp;M Garments ({hm_count})</h2>
  <div class="grid">
    {hm_cards if hm_cards else '<p style="color:#7a7a9a">No H&M images available.</p>'}
  </div>
</section>

<section>
  <h2>🧠 Recommendation Test Results</h2>
  <p style="color:#7a7a9a;margin-bottom:20px">
    Candidate coverage per category/occasion: Pilot (green) vs Baseline/Production (orange).
    Pilot has ~{total} garments vs {prod_pts} in production.
  </p>
  {occasion_section(rec_results)}
</section>

<section>
  <h2>🧥 VTO Readiness Validation</h2>
  <p style="color:#7a7a9a;margin-bottom:20px">
    Upper-body garments processed to 768×1024 px (CatVTON format).
    Background detection: white = VTO-ready.
  </p>
  {vto_section(vto_report)}
</section>

<footer>
  <p>DressMe-AI BO2 — Phase 3B Pilot Gallery | Generated automatically</p>
  <p>Pilot Collection: dressme_garments_pilot_bo2 | Production: dressme_garments_bo2 ({prod_pts} points)</p>
</footer>

</body>
</html>'''

    with open(OUTPUT_PATH, 'w', encoding='utf-8') as f:
        f.write(html)

    size_kb = os.path.getsize(OUTPUT_PATH) // 1024
    print(f"Gallery saved to {OUTPUT_PATH} ({size_kb} KB)")
    print(f"  ZooClaw cards: {len(zoo_items)}")
    print(f"  H&M cards: {len(hm_items)}")
    print(f"  Recommendation occasions: {len(rec_results.get('comparison', {})) if rec_results else 0}")
    print(f"  VTO results: {len(vto_report.get('results', [])) if vto_report else 0}")


if __name__ == '__main__':
    main()

