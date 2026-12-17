import json, os
from pathlib import Path

comparison = json.load(open("scratch/phase2e_comparison_results.json", encoding="utf-8"))
vto_manifest = json.load(open("scratch/phase2e_vto_manifest.json", encoding="utf-8"))

def rel(p):
    return p.replace("\\", "/")

html = """<!DOCTYPE html>
<html lang="en">
<head>
  <meta charset="UTF-8">
  <title>DressMe BO2 — Phase 2E High-Resolution Image Comparison Gallery</title>
  <link rel="preconnect" href="https://fonts.googleapis.com">
  <link rel="preconnect" href="https://fonts.gstatic.com" crossorigin>
  <link href="https://fonts.googleapis.com/css2?family=Cormorant+Garamond:ital,wght@0,500;0,600;0,700;1,400&family=Inter:wght@400;500;600;700&display=swap" rel="stylesheet">
  <style>
    :root {
      --ivory: #fff9f5;
      --surface: #ffffff;
      --blush: #f9e3e5;
      --rose: #c98193;
      --burgundy: #790d35;
      --wine: #411a2b;
      --taupe: #7a686c;
      --border: #eedfe2;
      --gold: #d4af37;
    }
    * { box-sizing: border-box; margin: 0; padding: 0; }
    body {
      font-family: 'Inter', -apple-system, sans-serif;
      background: var(--ivory);
      color: var(--wine);
      padding: 40px 24px 80px;
      line-height: 1.5;
    }
    .container { max-width: 1440px; margin: 0 auto; }
    
    header {
      margin-bottom: 32px;
      padding-bottom: 24px;
      border-bottom: 1px solid var(--border);
    }
    .eyebrow {
      font-size: 0.72rem;
      font-weight: 700;
      letter-spacing: 0.18em;
      text-transform: uppercase;
      color: var(--burgundy);
      display: inline-block;
      margin-bottom: 8px;
    }
    h1 {
      font-family: 'Cormorant Garamond', Georgia, serif;
      font-size: 2.7rem;
      font-weight: 600;
      color: var(--burgundy);
      line-height: 1.15;
      margin-bottom: 12px;
    }
    .lead {
      color: var(--taupe);
      font-size: 1.02rem;
      max-width: 950px;
      line-height: 1.6;
    }

    /* Key Findings Grid */
    .summary-grid {
      display: grid;
      grid-template-columns: repeat(auto-fit, minmax(230px, 1fr));
      gap: 16px;
      margin-bottom: 36px;
    }
    .summary-card {
      background: var(--surface);
      border: 1px solid var(--border);
      border-radius: 12px;
      padding: 18px 20px;
      box-shadow: 0 4px 12px rgba(65, 26, 43, 0.03);
    }
    .summary-card h4 {
      font-size: 0.68rem;
      text-transform: uppercase;
      letter-spacing: 0.1em;
      color: var(--taupe);
      margin-bottom: 6px;
    }
    .summary-val {
      font-family: 'Cormorant Garamond', serif;
      font-size: 2rem;
      font-weight: 700;
      color: var(--burgundy);
      line-height: 1.1;
    }
    .summary-desc {
      font-size: 0.76rem;
      color: var(--taupe);
      margin-top: 4px;
    }

    /* Sticky Toolbar */
    .toolbar {
      position: sticky;
      top: 16px;
      z-index: 100;
      display: flex;
      align-items: center;
      justify-content: space-between;
      flex-wrap: wrap;
      gap: 16px;
      background: rgba(255, 255, 255, 0.94);
      backdrop-filter: blur(12px);
      padding: 12px 20px;
      border: 1px solid var(--border);
      border-radius: 14px;
      box-shadow: 0 8px 30px rgba(65, 26, 43, 0.06);
      margin-bottom: 36px;
    }
    .toolbar-left, .toolbar-right { display: flex; align-items: center; gap: 12px; flex-wrap: wrap; }
    .toolbar-title { font-size: 0.8rem; font-weight: 700; color: var(--wine); }
    .btn {
      padding: 7px 14px;
      border-radius: 8px;
      border: 1px solid var(--border);
      background: white;
      color: var(--wine);
      font-size: 0.75rem;
      font-weight: 600;
      cursor: pointer;
      transition: all 0.2s;
    }
    .btn:hover, .btn.active {
      background: var(--burgundy);
      color: white;
      border-color: var(--burgundy);
    }
    .btn-group { display: inline-flex; gap: 6px; }

    /* Section Styling */
    section { margin-bottom: 56px; }
    .section-header { margin-bottom: 24px; }
    .section-title {
      font-family: 'Cormorant Garamond', serif;
      font-size: 2.1rem;
      color: var(--burgundy);
      margin-bottom: 6px;
    }
    .section-desc {
      color: var(--taupe);
      font-size: 0.9rem;
      max-width: 900px;
    }

    /* Comparison Card */
    .garment-card {
      background: var(--surface);
      border: 1px solid var(--border);
      border-radius: 16px;
      padding: 24px;
      margin-bottom: 32px;
      box-shadow: 0 4px 20px rgba(65, 26, 43, 0.03);
    }
    .garment-header {
      display: flex;
      justify-content: space-between;
      align-items: flex-start;
      margin-bottom: 20px;
      padding-bottom: 14px;
      border-bottom: 1px solid var(--border);
    }
    .garment-title { font-size: 1.15rem; font-weight: 700; color: var(--wine); }
    .garment-meta { font-size: 0.76rem; color: var(--taupe); margin-top: 3px; }
    .tag {
      font-size: 0.65rem;
      font-weight: 700;
      text-transform: uppercase;
      letter-spacing: 0.08em;
      padding: 4px 10px;
      border-radius: 4px;
      background: var(--blush);
      color: var(--burgundy);
    }
    .tag.model { background: #fbeae5; color: #b33924; }
    .tag.packshot { background: #e8f4ed; color: #206d44; }

    /* 3-Column Image Grid */
    .img-grid-3 {
      display: grid;
      grid-template-columns: 1fr 1fr 1fr;
      gap: 20px;
      margin-bottom: 20px;
    }
    .img-col {
      display: flex;
      flex-direction: column;
      align-items: center;
      gap: 8px;
    }
    .img-col-header {
      width: 100%;
      display: flex;
      justify-content: space-between;
      align-items: center;
      padding: 0 4px;
    }
    .img-label { font-size: 0.74rem; font-weight: 700; color: var(--burgundy); }
    .img-badge {
      font-size: 0.62rem;
      font-weight: 600;
      padding: 2px 7px;
      border-radius: 4px;
      background: var(--blush);
      color: var(--burgundy);
    }
    .img-badge.hires { background: #e3f3ff; color: #0b62a4; font-weight: 700; }
    
    .img-frame {
      width: 100%;
      height: 340px;
      border-radius: 10px;
      border: 1px solid var(--border);
      display: flex;
      align-items: center;
      justify-content: center;
      overflow: hidden;
      padding: 12px;
      position: relative;
      cursor: zoom-in;
      transition: background 0.2s, box-shadow 0.2s;
    }
    .img-frame img {
      max-width: 100%;
      max-height: 100%;
      object-fit: contain;
      transition: transform 0.3s ease;
    }
    .img-frame:hover img {
      transform: scale(1.04);
    }
    .img-frame.zoomed img {
      transform: scale(2.2);
      cursor: zoom-out;
    }
    .img-specs {
      font-size: 0.72rem;
      color: var(--taupe);
      text-align: center;
      margin-top: 4px;
    }
    .img-notes {
      font-size: 0.74rem;
      color: var(--wine);
      line-height: 1.45;
      background: #faf6f4;
      padding: 10px 12px;
      border-radius: 8px;
      width: 100%;
      min-height: 64px;
    }
    .hallucination-warning {
      background: #fdf2f0;
      border-left: 3px solid #d9534f;
      padding: 8px 12px;
      font-size: 0.72rem;
      color: #942b26;
      border-radius: 6px;
      margin-top: 10px;
    }

    /* Background Modes */
    .bg-white-mode { background: #ffffff !important; }
    .bg-ivory-mode { background: #faf6f2 !important; }
    .bg-dark-mode  { background: #1a1618 !important; }
    .bg-check-mode {
      background-color: #f7f7f7 !important;
      background-image: linear-gradient(45deg,#e5e5e5 25%,transparent 25%),linear-gradient(-45deg,#e5e5e5 25%,transparent 25%),linear-gradient(45deg,transparent 75%,#e5e5e5 75%),linear-gradient(-45deg,transparent 75%,#e5e5e5 75%) !important;
      background-size: 16px 16px !important;
      background-position: 0 0, 0 8px, 8px -8px, -8px 0px !important;
    }

    /* Editorial Collage Showcase */
    .collage-comparison-wrap {
      display: grid;
      grid-template-columns: 1fr 1fr;
      gap: 32px;
      margin-top: 24px;
    }
    .collage-box {
      background: white;
      border: 1px solid var(--border);
      border-radius: 16px;
      padding: 24px;
      box-shadow: 0 8px 30px rgba(65, 26, 43, 0.04);
    }
    .collage-box-title {
      font-family: 'Cormorant Garamond', serif;
      font-size: 1.4rem;
      color: var(--burgundy);
      margin-bottom: 4px;
    }
    .collage-box-subtitle {
      font-size: 0.74rem;
      color: var(--taupe);
      margin-bottom: 20px;
    }

    /* Editorial Flat-Lay Layout */
    .flatlay-board {
      width: 100%;
      height: 480px;
      background: var(--ivory);
      border-radius: 12px;
      border: 1px solid var(--border);
      position: relative;
      overflow: hidden;
      box-shadow: inset 0 2px 8px rgba(0,0,0,0.02);
    }
    .flatlay-slot {
      position: absolute;
      display: flex;
      align-items: center;
      justify-content: center;
      mix-blend-mode: multiply;
      transition: transform 0.25s ease;
    }
    .flatlay-slot:hover {
      transform: scale(1.05) translateZ(0);
      z-index: 10;
    }
    .flatlay-slot img {
      width: 100%;
      height: 100%;
      object-fit: contain;
      filter: drop-shadow(0 10px 14px rgba(65, 26, 43, 0.09));
    }

    /* Slots Placement */
    .slot-top    { top: 20px; left: 40px; width: 220px; height: 260px; z-index: 2; }
    .slot-bottom { top: 140px; right: 40px; width: 230px; height: 300px; z-index: 1; }
    .slot-shoe   { bottom: 25px; left: 50px; width: 140px; height: 140px; z-index: 3; }
    .slot-bag    { top: 35px; right: 60px; width: 130px; height: 130px; z-index: 3; }

    /* Zoom modal */
    .modal-overlay {
      display: none;
      position: fixed;
      inset: 0;
      background: rgba(40, 16, 26, 0.85);
      backdrop-filter: blur(8px);
      z-index: 1000;
      align-items: center;
      justify-content: center;
      padding: 30px;
    }
    .modal-overlay.open { display: flex; }
    .modal-content {
      max-width: 90vw;
      max-height: 90vh;
      background: white;
      border-radius: 14px;
      overflow: hidden;
      display: flex;
      flex-direction: column;
      box-shadow: 0 20px 60px rgba(0,0,0,0.4);
    }
    .modal-header {
      padding: 14px 20px;
      display: flex;
      justify-content: space-between;
      align-items: center;
      border-bottom: 1px solid var(--border);
    }
    .modal-body {
      padding: 20px;
      overflow: auto;
      display: flex;
      gap: 20px;
      align-items: center;
      justify-content: center;
    }
    .modal-body img { max-height: 75vh; object-fit: contain; }

    @media (max-width: 950px) {
      .img-grid-3 { grid-template-columns: 1fr; }
      .collage-comparison-wrap { grid-template-columns: 1fr; }
    }
  </style>
</head>
<body>
<div class="container">
  <header>
    <span class="eyebrow">DressMe BO2 &middot; Phase 2E High-Resolution Image Retrieval</span>
    <h1>Garment Quality Comparison: Thumbnails vs. AI-Upscaling vs. High-Resolution Source</h1>
    <p class="lead">
      Evaluating 13 pilot garments across three quality levels: <strong>Original Cloudinary 60&times;80 thumbnails</strong>, 
      <strong>Real-ESRGAN x4 (240&times;320)</strong>, and <strong>Original High-Resolution (900&times;1200)</strong> retrieved from the dataset source.
    </p>
  </header>

  <!-- Metric Summaries -->
  <div class="summary-grid">
    <div class="summary-card">
      <h4>Garments Evaluated</h4>
      <div class="summary-val">13 / 13</div>
      <div class="summary-desc">100% successful direct retrieval via DuckDB httpfs</div>
    </div>
    <div class="summary-card">
      <h4>Resolution Leap</h4>
      <div class="summary-val">225&times;</div>
      <div class="summary-desc">From 4,800 pixels (60&times;80) to 1,080,000 pixels (900&times;1200)</div>
    </div>
    <div class="summary-card">
      <h4>Real-ESRGAN Artifacts</h4>
      <div class="summary-val">10 / 13</div>
      <div class="summary-desc">Items exhibited plastic texture smoothing or blurred logos</div>
    </div>
    <div class="summary-card">
      <h4>Dataset Access Efficiency</h4>
      <div class="summary-val">0.0%</div>
      <div class="summary-desc">Zero Kaggle downloads required; retrieved via selective parquet shards</div>
    </div>
  </div>

  <!-- Sticky Controls -->
  <div class="toolbar">
    <div class="toolbar-left">
      <span class="toolbar-title">Background Tone:</span>
      <div class="btn-group">
        <button class="btn active" onclick="setBg('ivory')">Editorial Ivory</button>
        <button class="btn" onclick="setBg('white')">Pure White</button>
        <button class="btn" onclick="setBg('dark')">Dark Slate</button>
        <button class="btn" onclick="setBg('check')">Checkerboard</button>
      </div>
    </div>
    <div class="toolbar-right">
      <span class="toolbar-title">Jump to:</span>
      <a href="#collages" class="btn">Editorial Collages</a>
      <a href="#garments" class="btn">Individual Garments</a>
      <a href="#vto" class="btn">VTO Manifest</a>
    </div>
  </div>

  <!-- SECTION: COLLAGE COMPARISON -->
  <section id="collages">
    <div class="section-header">
      <span class="eyebrow">Side-by-Side Editorial Collage</span>
      <h2 class="section-title">Outfit Collage Comparison: 60&times;80 Thumbnails vs. 900&times;1200 Source</h2>
      <p class="section-desc">
        Both collages use identical editorial flat-lay layouts, layering, and CSS styles (<code>mix-blend-mode: multiply</code>). 
        Observe how the 60&times;80 thumbnails suffer from pixelation when enlarged in editorial containers, while the 900&times;1200 source renders with pristine catalog sharpness.
      </p>
    </div>

    <div class="collage-comparison-wrap">
      <!-- Collage A: Original Thumbnails -->
      <div class="collage-box">
        <h3 class="collage-box-title">Collage A &middot; Original Cloudinary (60&times;80)</h3>
        <p class="collage-box-subtitle">Using current production thumbnails (~1.8 KB per garment)</p>
        
        <div class="flatlay-board">
          <!-- Top: 39727 Arrow Blue Shirt -->
          <div class="flatlay-slot slot-top">
            <img src="pilot_images/original/39727.jpg" alt="Arrow Blue Shirt">
          </div>
          <!-- Bottom: 44581 Lee Jeans -->
          <div class="flatlay-slot slot-bottom">
            <img src="pilot_images/original/44581.jpg" alt="Lee Navy Jeans">
          </div>
          <!-- Shoe: 50784 Clarks Wedges -->
          <div class="flatlay-slot slot-shoe">
            <img src="pilot_images/original/50784.jpg" alt="Clarks Wedges">
          </div>
          <!-- Bag: 3391 Murcia Bag -->
          <div class="flatlay-slot slot-bag">
            <img src="pilot_images/original/3391.jpg" alt="Murcia White Bag">
          </div>
        </div>
      </div>

      <!-- Collage B: 900x1200 High-Res -->
      <div class="collage-box">
        <h3 class="collage-box-title">Collage B &middot; Original High-Resolution (900&times;1200)</h3>
        <p class="collage-box-subtitle">Using source high-resolution imagery (~140 KB per garment)</p>
        
        <div class="flatlay-board">
          <!-- Top: 39727 Arrow Blue Shirt -->
          <div class="flatlay-slot slot-top">
            <img src="phase2e_images/original_hires/39727.jpg" alt="Arrow Blue Shirt">
          </div>
          <!-- Bottom: 44581 Lee Jeans -->
          <div class="flatlay-slot slot-bottom">
            <img src="phase2e_images/original_hires/44581.jpg" alt="Lee Navy Jeans">
          </div>
          <!-- Shoe: 50784 Clarks Wedges -->
          <div class="flatlay-slot slot-shoe">
            <img src="phase2e_images/original_hires/50784.jpg" alt="Clarks Wedges">
          </div>
          <!-- Bag: 3391 Murcia Bag -->
          <div class="flatlay-slot slot-bag">
            <img src="phase2e_images/original_hires/3391.jpg" alt="Murcia White Bag">
          </div>
        </div>
      </div>
    </div>
  </section>

  <!-- SECTION: 13 GARMENT COMPARISONS -->
  <section id="garments">
    <div class="section-header">
      <span class="eyebrow">Tri-Level Visual Quality Audit</span>
      <h2 class="section-title">13 Pilot Garments: Original vs. Real-ESRGAN x4 vs. High-Resolution</h2>
      <p class="section-desc">Click any image to toggle 2.2&times; inspection zoom. Examine fabric textures, branding logos, stitching, and background noise.</p>
    </div>
"""

for item in comparison:
    gid = item["garment_id"]
    name = item["name"]
    archetype = item["archetype"]
    is_model = item["has_human_model"]
    
    orig = item["original_thumbnail"]
    esrgan = item["realesrgan_x4"]
    hires = item["original_hires"]
    
    tag_class = "model" if is_model else "packshot"
    tag_label = "Model Worn" if is_model else "Product Packshot"
    
    hallucination_html = ""
    if esrgan.get("hallucination_detected"):
        hallucination_html = f"""
        <div class="hallucination-warning">
          <strong>AI Synthesis Artifact:</strong> {esrgan.get("hallucination_note")}
        </div>
        """

    html += f"""
    <div class="garment-card" id="garment-{gid}">
      <div class="garment-header">
        <div>
          <div class="garment-title">#{gid} &middot; {name}</div>
          <div class="garment-meta">{archetype} &bull; Category: {item["category"]} / {item["article_type"]}</div>
        </div>
        <span class="tag {tag_class}">{tag_label}</span>
      </div>

      <div class="img-grid-3">
        <!-- A. Original Cloudinary -->
        <div class="img-col">
          <div class="img-col-header">
            <span class="img-label">A. Cloudinary Thumbnail</span>
            <span class="img-badge">{orig["resolution"]}</span>
          </div>
          <div class="img-frame bg-canvas" onclick="toggleZoom(this)">
            <img src="{rel(orig['path'])}" alt="{name} thumbnail">
          </div>
          <div class="img-specs">{orig["file_size_kb"]} KB &bull; Native low-res dataset thumbnail</div>
          <div class="img-notes">Original low-resolution representation currently stored in Cloudinary. Notice severe blur and lack of fabric detail when rendered at display scale.</div>
        </div>

        <!-- B. Real-ESRGAN x4 -->
        <div class="img-col">
          <div class="img-col-header">
            <span class="img-label">B. Real-ESRGAN x4</span>
            <span class="img-badge">{esrgan["resolution"]}</span>
          </div>
          <div class="img-frame bg-canvas" onclick="toggleZoom(this)">
            <img src="{rel(esrgan['path'])}" alt="{name} ESRGAN">
          </div>
          <div class="img-specs">{esrgan["file_size_kb"]} KB &bull; 4&times; Super-Resolution upscale</div>
          <div class="img-notes">{esrgan["assessment"]}</div>
        </div>

        <!-- C. Original High-Res -->
        <div class="img-col">
          <div class="img-col-header">
            <span class="img-label">C. Source High-Resolution</span>
            <span class="img-badge hires">{hires["resolution"]}</span>
          </div>
          <div class="img-frame bg-canvas" onclick="toggleZoom(this)">
            <img src="{rel(hires['path'])}" alt="{name} High-Res">
          </div>
          <div class="img-specs">{hires["file_size_kb"]} KB &bull; True photographic source ({item["resolution_multiplier_vs_original"]}&times; pixel count)</div>
          <div class="img-notes">{hires["assessment"]}</div>
        </div>
      </div>

      {hallucination_html}
    </div>
    """

html += """
  </section>

  <!-- SECTION: VTO READINESS -->
  <section id="vto">
    <div class="section-header">
      <span class="eyebrow">Virtual Try-On Planning</span>
      <h2 class="section-title">Virtual Try-On (CatVTON / IDM-VTON) Pilot Readiness</h2>
      <p class="section-desc">Summary of preprocessing recommendations and compatibility status across all 13 garments.</p>
    </div>

    <div style="background: white; border: 1px solid var(--border); border-radius: 14px; overflow-x: auto; padding: 20px;">
      <table style="width: 100%; border-collapse: collapse; font-size: 0.8rem;">
        <thead>
          <tr style="border-bottom: 2px solid var(--border); text-align: left; color: var(--burgundy);">
            <th style="padding: 10px;">ID</th>
            <th style="padding: 10px;">Garment Name</th>
            <th style="padding: 10px;">Target Region</th>
            <th style="padding: 10px;">VTO Eligible</th>
            <th style="padding: 10px;">CatVTON Recommendation</th>
            <th style="padding: 10px;">IDM-VTON Recommendation</th>
          </tr>
        </thead>
        <tbody>
"""

for item in vto_manifest["garments"]:
    eligible_badge = "<span style='color: #206d44; font-weight:700;'>YES</span>" if item["is_vto_candidate"] else "<span style='color: #a04030;'>No (Accessory)</span>"
    html += f"""
          <tr style="border-bottom: 1px solid var(--border);">
            <td style="padding: 10px; font-weight: 700;">#{item["garment_id"]}</td>
            <td style="padding: 10px;">{item["name"]}</td>
            <td style="padding: 10px;"><code>{item["vto_target_region"]}</code></td>
            <td style="padding: 10px;">{eligible_badge}</td>
            <td style="padding: 10px; font-size: 0.74rem;">{item["preprocessing_notes"]["catvton"]}</td>
            <td style="padding: 10px; font-size: 0.74rem;">{item["preprocessing_notes"]["idmvton"]}</td>
          </tr>
    """

html += """
        </tbody>
      </table>
    </div>
  </section>
</div>

<script>
  function setBg(mode) {
    const frames = document.querySelectorAll('.bg-canvas');
    frames.forEach(f => {
      f.classList.remove('bg-white-mode', 'bg-ivory-mode', 'bg-dark-mode', 'bg-check-mode');
      if (mode === 'white') f.classList.add('bg-white-mode');
      else if (mode === 'ivory') f.classList.add('bg-ivory-mode');
      else if (mode === 'dark') f.classList.add('bg-dark-mode');
      else if (mode === 'check') f.classList.add('bg-check-mode');
    });

    document.querySelectorAll('.btn-group .btn').forEach(b => b.classList.remove('active'));
    event.target.classList.add('active');
  }

  function toggleZoom(frame) {
    frame.classList.toggle('zoomed');
  }
</script>
</body>
</html>
"""

with open("scratch/phase2e_gallery.html", "w", encoding="utf-8") as f:
    f.write(html)

print(f"Gallery written to scratch/phase2e_gallery.html ({len(html)} bytes)")
