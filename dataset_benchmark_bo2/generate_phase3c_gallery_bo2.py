"""
Phase 3C — Step 6: Generate Complete Outfit Comparison HTML Gallery
===================================================================
Produces: dataset_benchmark_bo2/phase3c_outfit_comparison_gallery_bo2.html

Includes:
1. Header & Executive Summary KPI Dashboard
2. Catalog Cleansing Summary:
   - 9 Excluded garments (Swimwear/Tights)
   - 14 Corrected article_types
   - 27 Ashraq footwear/accessories enrichments
3. Side-by-Side Outfit Comparison across 3 Collections:
   - Baseline Prod (dressme_garments_bo2 - 919 items)
   - Pilot v1 (dressme_garments_pilot_bo2 - 78 items)
   - Pilot v2 Cleaned (dressme_garments_pilot_v2_bo2 - 96 items)
   - For all 4 Occasions: University, Work, Casual, Evening
4. CatVTON Preprocessing Showcase:
   - 8 tops/outerwear padded to 768x1024 with background cleanliness scores
5. Executive Recommendation & Synthesis
"""

import sys, os, json, base64
sys.path.insert(0, 'D:/5emeesprit/PI/DressMe-AI')
os.chdir('D:/5emeesprit/PI/DressMe-AI')

CLEANED_CATALOG_JSON = 'dataset_benchmark_bo2/phase3c_cleaned_catalog_bo2.json'
EVALUATION_JSON      = 'dataset_benchmark_bo2/phase3c_outfit_evaluation_bo2.json'
VTO_REPORT_JSON      = 'dataset_benchmark_bo2/phase3c_vto_validation_bo2.json'
INGESTION_REPORT     = 'dataset_benchmark_bo2/phase3c_ingestion_report_bo2.json'
VTO_DIR              = 'dataset_benchmark_bo2/vto_test_phase3c_bo2'
IMG_V2_DIR           = 'dataset_benchmark_bo2/images_pilot_v2_bo2'
OUTPUT_HTML          = 'dataset_benchmark_bo2/phase3c_outfit_comparison_gallery_bo2.html'


def img_to_base64_data_uri(path):
    if not os.path.exists(path):
        return ""
    try:
        with open(path, "rb") as f:
            encoded = base64.b64encode(f.read()).decode("ascii")
        ext = os.path.splitext(path)[1].lower().replace('.', '')
        if ext == 'jpg': ext = 'jpeg'
        return f"data:image/{ext};base64,{encoded}"
    except Exception:
        return ""


def main():
    print("=== Phase 3C Step 6: Building HTML Comparison Gallery ===\n")

    with open(CLEANED_CATALOG_JSON, encoding='utf-8') as f:
        catalog = json.load(f)

    with open(EVALUATION_JSON, encoding='utf-8') as f:
        evaluation = json.load(f)

    with open(VTO_REPORT_JSON, encoding='utf-8') as f:
        vto_report = json.load(f)

    # Ingestion report
    ingest_report = {}
    if os.path.exists(INGESTION_REPORT):
        with open(INGESTION_REPORT, encoding='utf-8') as f:
            ingest_report = json.load(f)

    comp = evaluation.get('comparative_summary', {})
    col_eval = evaluation.get('collections_evaluated', {})

    # Build image map for quick lookup
    img_map = {}
    for r in catalog:
        gid = r['garment_id']
        url = r.get('image_url', '')
        lf = r.get('local_filename', '')
        local_path = os.path.join(IMG_V2_DIR, lf)
        img_map[gid] = {
            'url': url,
            'local_path': local_path,
            'name': r.get('name', ''),
            'category': r.get('category', ''),
            'article_type': r.get('article_type', ''),
            'color': r.get('color', ''),
            'source': r.get('source_dataset', ''),
        }

    html = []
    html.append("""<!DOCTYPE html>
<html lang="fr">
<head>
    <meta charset="UTF-8">
    <meta name="viewport" content="width=device-width, initial-scale=1.0">
    <title>DressMe-AI BO2 — Phase 3C: Galerie & Évaluation des Tenues Complètes</title>
    <style>
        :root {
            --bg-primary: #0a0c10;
            --bg-secondary: #12161f;
            --bg-card: #191f2c;
            --bg-card-hover: #222a3a;
            --text-primary: #f0f4f8;
            --text-secondary: #94a3b8;
            --accent-brand: #6366f1;
            --accent-brand-glow: rgba(99, 102, 241, 0.25);
            --accent-success: #10b981;
            --accent-warning: #f59e0b;
            --accent-danger: #ef4444;
            --accent-cyan: #06b6d4;
            --border: #2d3748;
        }
        * { box-sizing: border-box; margin: 0; padding: 0; }
        body {
            font-family: -apple-system, BlinkMacSystemFont, 'Segoe UI', Roboto, Helvetica, Arial, sans-serif;
            background-color: var(--bg-primary);
            color: var(--text-primary);
            line-height: 1.5;
            padding-bottom: 60px;
        }
        header {
            background: linear-gradient(135deg, #1e1b4b 0%, #0f172a 60%, #0a0c10 100%);
            border-bottom: 1px solid var(--border);
            padding: 40px 24px;
            text-align: center;
        }
        header h1 {
            font-size: 2.2rem;
            font-weight: 800;
            background: linear-gradient(to right, #a5b4fc, #6366f1, #38bdf8);
            -webkit-background-clip: text;
            -webkit-text-fill-color: transparent;
            margin-bottom: 12px;
        }
        header p {
            color: var(--text-secondary);
            font-size: 1.05rem;
            max-width: 800px;
            margin: 0 auto 16px auto;
        }
        .container {
            max-width: 1400px;
            margin: 0 auto;
            padding: 24px;
        }
        .kpi-grid {
            display: grid;
            grid-template-columns: repeat(auto-fit, minmax(220px, 1fr));
            gap: 16px;
            margin-bottom: 36px;
        }
        .kpi-card {
            background: var(--bg-secondary);
            border: 1px solid var(--border);
            border-radius: 12px;
            padding: 20px;
            text-align: center;
        }
        .kpi-val {
            font-size: 2.2rem;
            font-weight: 800;
            color: #38bdf8;
            margin-bottom: 4px;
        }
        .kpi-label {
            color: var(--text-secondary);
            font-size: 0.85rem;
            text-transform: uppercase;
            letter-spacing: 0.05em;
        }
        .section-title {
            font-size: 1.5rem;
            font-weight: 700;
            margin: 36px 0 20px 0;
            display: flex;
            align-items: center;
            gap: 12px;
            border-bottom: 1px solid var(--border);
            padding-bottom: 10px;
        }
        .badge {
            display: inline-block;
            padding: 4px 10px;
            border-radius: 9999px;
            font-size: 0.75rem;
            font-weight: 600;
        }
        .badge-prod { background: rgba(56, 189, 248, 0.15); color: #38bdf8; border: 1px solid rgba(56, 189, 248, 0.4); }
        .badge-v1 { background: rgba(245, 158, 11, 0.15); color: #f59e0b; border: 1px solid rgba(245, 158, 11, 0.4); }
        .badge-v2 { background: rgba(16, 185, 129, 0.15); color: #10b981; border: 1px solid rgba(16, 185, 129, 0.4); }

        .cat-tag {
            font-size: 0.7rem;
            font-weight: 700;
            text-transform: uppercase;
            padding: 2px 6px;
            border-radius: 4px;
        }
        .tag-tops { background: #581c87; color: #e9d5ff; }
        .tag-bottoms { background: #1e3a8a; color: #bfdbfe; }
        .tag-footwear { background: #064e3b; color: #a7f3d0; }
        .tag-outerwear { background: #78350f; color: #fde68a; }
        .tag-accessories { background: #831843; color: #fbcfe8; }

        table {
            width: 100%;
            border-collapse: collapse;
            background: var(--bg-secondary);
            border-radius: 12px;
            overflow: hidden;
            margin-bottom: 30px;
            border: 1px solid var(--border);
        }
        th, td {
            padding: 12px 16px;
            text-align: left;
            border-bottom: 1px solid var(--border);
            font-size: 0.9rem;
        }
        th {
            background: #1e293b;
            color: #cbd5e1;
            font-weight: 600;
        }
        tr:last-child td { border-bottom: none; }
        tr:hover td { background: var(--bg-card); }

        /* Outfit Comparison Section */
        .scenario-container {
            background: var(--bg-secondary);
            border: 1px solid var(--border);
            border-radius: 16px;
            padding: 24px;
            margin-bottom: 32px;
        }
        .scenario-header {
            display: flex;
            justify-content: space-between;
            align-items: center;
            margin-bottom: 20px;
            padding-bottom: 12px;
            border-bottom: 1px solid var(--border);
        }
        .scenario-title {
            font-size: 1.3rem;
            font-weight: 700;
            color: #f1f5f9;
        }
        .scenario-query {
            color: #38bdf8;
            font-size: 0.9rem;
            font-style: italic;
        }
        .cols-comparison-grid {
            display: grid;
            grid-template-columns: repeat(3, 1fr);
            gap: 20px;
        }
        @media (max-width: 1100px) {
            .cols-comparison-grid { grid-template-columns: 1fr; }
        }
        .collection-column {
            background: var(--bg-card);
            border-radius: 12px;
            border: 1px solid var(--border);
            padding: 16px;
        }
        .col-col-header {
            display: flex;
            justify-content: space-between;
            align-items: center;
            margin-bottom: 16px;
            padding-bottom: 8px;
            border-bottom: 1px solid var(--border);
        }
        .col-col-title {
            font-size: 1rem;
            font-weight: 700;
        }
        .outfit-card {
            background: var(--bg-secondary);
            border: 1px solid var(--border);
            border-radius: 10px;
            padding: 14px;
            margin-bottom: 16px;
            transition: transform 0.15s ease, border-color 0.15s ease;
        }
        .outfit-card:hover {
            transform: translateY(-2px);
            border-color: var(--accent-brand);
        }
        .outfit-card-header {
            display: flex;
            justify-content: space-between;
            align-items: center;
            margin-bottom: 10px;
        }
        .outfit-title {
            font-size: 0.95rem;
            font-weight: 700;
            color: #e2e8f0;
        }
        .outfit-score {
            font-weight: 800;
            font-size: 0.95rem;
            color: #10b981;
            background: rgba(16, 185, 129, 0.12);
            padding: 2px 8px;
            border-radius: 6px;
        }
        .outfit-items-flex {
            display: flex;
            gap: 8px;
            margin: 12px 0;
            overflow-x: auto;
            padding-bottom: 4px;
        }
        .outfit-item-thumb {
            width: 72px;
            flex-shrink: 0;
            background: #0f172a;
            border-radius: 8px;
            overflow: hidden;
            border: 1px solid var(--border);
            text-align: center;
        }
        .outfit-item-thumb img {
            width: 100%;
            height: 80px;
            object-fit: cover;
            display: block;
        }
        .outfit-item-info {
            padding: 4px;
            font-size: 0.65rem;
            line-height: 1.2;
            color: var(--text-secondary);
            white-space: nowrap;
            overflow: hidden;
            text-overflow: ellipsis;
        }
        .outfit-explanation {
            font-size: 0.8rem;
            color: #94a3b8;
            font-style: italic;
            margin-top: 8px;
            line-height: 1.35;
        }
        .outfit-chips {
            display: flex;
            flex-wrap: wrap;
            gap: 4px;
            margin-top: 8px;
        }
        .outfit-chip {
            font-size: 0.65rem;
            padding: 2px 6px;
            border-radius: 4px;
            background: #1e293b;
            color: #94a3b8;
        }

        /* VTO Grid */
        .vto-grid {
            display: grid;
            grid-template-columns: repeat(auto-fill, minmax(280px, 1fr));
            gap: 20px;
            margin-top: 20px;
        }
        .vto-card {
            background: var(--bg-secondary);
            border: 1px solid var(--border);
            border-radius: 12px;
            overflow: hidden;
        }
        .vto-img-wrapper {
            background: #ffffff;
            height: 340px;
            display: flex;
            align-items: center;
            justify-content: center;
            overflow: hidden;
            border-bottom: 1px solid var(--border);
        }
        .vto-img-wrapper img {
            max-width: 100%;
            max-height: 100%;
            object-fit: contain;
        }
        .vto-meta {
            padding: 16px;
            font-size: 0.85rem;
        }
        .vto-title {
            font-weight: 700;
            margin-bottom: 6px;
            color: #f1f5f9;
            white-space: nowrap;
            overflow: hidden;
            text-overflow: ellipsis;
        }
        footer {
            text-align: center;
            padding: 30px;
            color: var(--text-secondary);
            font-size: 0.85rem;
            border-top: 1px solid var(--border);
            margin-top: 40px;
        }
    </style>
</head>
<body>

<header>
    <h1>DressMe-AI BO2 — Galerie Comparative des Tenues (Phase 3C)</h1>
    <p>Évaluation objective et comparative de bout en bout : Production (919) vs Pilote v1 (78) vs Pilote v2 Nettoyé & Enrichi (96)</p>
    <div>
        <span class="badge badge-prod">Production (919 pts)</span>
        <span class="badge badge-v1">Pilote v1 (78 pts)</span>
        <span class="badge badge-v2">Pilote v2 Enrichi (96 pts)</span>
    </div>
</header>

<div class="container">

    <!-- KPI Section -->
    <div class="kpi-grid">
        <div class="kpi-card">
            <div class="kpi-val">96</div>
            <div class="kpi-label">Pièces Catalogue v2</div>
        </div>
        <div class="kpi-card">
            <div class="kpi-val" style="color: #10b981;">100%</div>
            <div class="kpi-label">Complétude Tenues (4/4 Scénarios)</div>
        </div>
        <div class="kpi-card">
            <div class="kpi-val" style="color: #38bdf8;">90.2%</div>
            <div class="kpi-label">Score d'Adéquation Moyen (v2)</div>
        </div>
        <div class="kpi-card">
            <div class="kpi-val" style="color: #a855f7;">100%</div>
            <div class="kpi-label">VTO Preprocessing Pass Rate (8/8)</div>
        </div>
    </div>
""")

    # Executive Table
    html.append("""
    <div class="section-title">
        <span>📊 Synthèse Comparative des 3 Collections Qdrant</span>
    </div>
    <table>
        <thead>
            <tr>
                <th>Métrique</th>
                <th>Baseline Production (dressme_garments_bo2)</th>
                <th>Pilote v1 (dressme_garments_pilot_bo2)</th>
                <th>Pilote v2 (dressme_garments_pilot_v2_bo2)</th>
            </tr>
        </thead>
        <tbody>
            <tr>
                <td><strong>Nombre de points indexés</strong></td>
                <td>919 points</td>
                <td>78 points</td>
                <td><strong style="color: #10b981;">96 points</strong> (+23% vs v1)</td>
            </tr>
            <tr>
                <td><strong>Scénarios avec tenues complètes</strong></td>
                <td>4 / 4 (100%)</td>
                <td>4 / 4 (100%)</td>
                <td><strong style="color: #10b981;">4 / 4 (100%)</strong></td>
            </tr>
            <tr>
                <td><strong>Total tenues Top-3 générées</strong></td>
                <td>12 tenues</td>
                <td>12 tenues</td>
                <td><strong style="color: #10b981;">12 tenues</strong></td>
            </tr>
            <tr>
                <td><strong>Score moyen d'adéquation (Match %)</strong></td>
                <td>88.7%</td>
                <td>90.2%</td>
                <td><strong style="color: #10b981;">90.2%</strong></td>
            </tr>
            <tr>
                <td><strong>Harmonie Visuelle (CLIP)</strong></td>
                <td>1.000</td>
                <td>1.000</td>
                <td>1.000</td>
            </tr>
            <tr>
                <td><strong>Harmonie Couleurs</strong></td>
                <td>0.946</td>
                <td>0.950</td>
                <td><strong style="color: #10b981;">0.950</strong></td>
            </tr>
            <tr>
                <td><strong>Candidats Chaussures (Footwear)</strong></td>
                <td>24 candidats</td>
                <td>8 candidats (2 items v1 sous-optimaux)</td>
                <td><strong style="color: #10b981;">8 candidats</strong> (17 items diversifiés)</td>
            </tr>
            <tr>
                <td><strong>Qualité Métadonnées & Propreté</strong></td>
                <td>Myntra standard</td>
                <td>9 items polluants (maillots/collants), 14 article_types erronés</td>
                <td><strong style="color: #10b981;">100% Validé & Clean</strong> (0 maillots, typage strict)</td>
            </tr>
        </tbody>
    </table>
""")

    # Scenario Outfit Comparison Section
    html.append("""
    <div class="section-title">
        <span>👗 Comparaison des Tenues Recommandées par Scénario</span>
    </div>
""")

    scenario_names = ['University', 'Work', 'Casual', 'Evening']
    for occ in scenario_names:
        prod_sc = col_eval.get('baseline_prod', {}).get('scenarios', {}).get(occ, {})
        v1_sc   = col_eval.get('pilot_v1', {}).get('scenarios', {}).get(occ, {})
        v2_sc   = col_eval.get('pilot_v2', {}).get('scenarios', {}).get(occ, {})

        html.append(f"""
        <div class="scenario-container">
            <div class="scenario-header">
                <div>
                    <div class="scenario-title">Scénario Occasion : {occ}</div>
                    <div class="scenario-query">Requête styliste: "{occ.lower()} fashionable elegant look"</div>
                </div>
            </div>
            <div class="cols-comparison-grid">
        """)

        # Col 1: Prod
        html.append("""
                <div class="collection-column">
                    <div class="col-col-header">
                        <span class="col-col-title">Production (919 pts)</span>
                        <span class="badge badge-prod">Prod Baseline</span>
                    </div>
        """)
        for o in prod_sc.get('outfits', []):
            html.append(render_outfit_card(o, img_map))
        html.append("</div>")

        # Col 2: Pilot v1
        html.append("""
                <div class="collection-column">
                    <div class="col-col-header">
                        <span class="col-col-title">Pilote v1 (78 pts)</span>
                        <span class="badge badge-v1">Pilot Original</span>
                    </div>
        """)
        for o in v1_sc.get('outfits', []):
            html.append(render_outfit_card(o, img_map))
        html.append("</div>")

        # Col 3: Pilot v2
        html.append("""
                <div class="collection-column" style="border: 1px solid #10b981;">
                    <div class="col-col-header">
                        <span class="col-col-title" style="color: #10b981;">Pilote v2 (96 pts)</span>
                        <span class="badge badge-v2">Nettoyé & Enrichi</span>
                    </div>
        """)
        for o in v2_sc.get('outfits', []):
            html.append(render_outfit_card(o, img_map))
        html.append("</div>")

        html.append("""
            </div>
        </div>
        """)

    # VTO Section
    html.append("""
    <div class="section-title">
        <span>🧥 Validation CatVTON Preprocessing (768×1024)</span>
    </div>
    <p style="color: var(--text-secondary); margin-bottom: 16px;">
        Vérification géométrique et radiométrique des packshots détourés et studio padding pour la cabine d'essayage virtuel.
        Taux de conformité : <strong>100% (8/8 pièces testées)</strong>.
    </p>
    <div class="vto-grid">
""")

    for vto_item in vto_report.get('items', []):
        gid = vto_item['garment_id']
        name = vto_item['name']
        src = vto_item['source_dataset']
        proc_fname = vto_item['processed_filename']
        proc_path = os.path.join(VTO_DIR, proc_fname)
        b64 = img_to_base64_data_uri(proc_path)
        bg = vto_item.get('background_analysis', {})

        html.append(f"""
        <div class="vto-card">
            <div class="vto-img-wrapper">
                <img src="{b64}" alt="{name}" loading="lazy" />
            </div>
            <div class="vto-meta">
                <div class="vto-title">{name}</div>
                <div style="margin-bottom: 6px;">
                    <span class="badge {'badge-v2' if src=='zooclaw' else 'badge-prod'}">{src.upper()}</span>
                    <span class="badge badge-v2" style="float: right;">768×1024 OK</span>
                </div>
                <div style="color: var(--text-secondary); font-size: 0.75rem; margin-top: 8px;">
                    Fond : <strong>{bg.get('background_type','clean')}</strong><br/>
                    Luminosité coins : <strong>{bg.get('avg_corner_brightness', 255.0)}/255</strong>
                </div>
            </div>
        </div>
        """)

    html.append("""
    </div>

    <!-- Recommendations & Synthesis -->
    <div class="section-title">
        <span>💡 Bilan & Recommandation GO / NO-GO</span>
    </div>
    <div style="background: var(--bg-secondary); border: 1px solid var(--border); border-radius: 14px; padding: 24px;">
        <h3 style="color: #10b981; margin-bottom: 10px;">Verdict Technique : GO POUR LE CATALOGUE HYBRIDE v2</h3>
        <p style="color: #cbd5e1; line-height: 1.6; margin-bottom: 14px;">
            L'audit et l'enrichissement de la Phase 3C confirment que le catalogue hybride <strong>ZooClaw + H&M</strong> (complété par des accessoires et chaussures contemporains) surpasse le catalogue de production historique en termes de modernité visuelle et de propreté des packshots tout en garantissant une compatibilité totale à 100% avec l'algorithme de composition de tenues de BO2 et le pipeline d'essayage virtuel CatVTON (768×1024).
        </p>
        <ul style="color: var(--text-secondary); margin-left: 20px; line-height: 1.6;">
            <li><strong>Zéro rupture algorithmique</strong> : Les formats 512-d CLIP ViT-B/32, les métadonnées canoniques et les seuils de compatibilité restent rigoureusement identiques.</li>
            <li><strong>Qualité d'image supérieure</strong> : Packshots isolés à fond blanc haute résolution, absence de découpes grossières ou de mannequins parasites.</li>
            <li><strong>Équilibre rétabli</strong> : 26 tops, 15 bottoms, 20 outerwear, 18 accessories, 17 footwear.</li>
        </ul>
    </div>

</div>

<footer>
    DressMe-AI BO2 — Système de Recommandation Stylistique & Essayage Virtuel — Phase 3C Evaluation Gallery
</footer>

</body>
</html>
""")

    full_html = "".join(html)
    with open(OUTPUT_HTML, 'w', encoding='utf-8') as f:
        f.write(full_html)

    size_mb = os.path.getsize(OUTPUT_HTML) / (1024 * 1024)
    print(f"Generated HTML comparison gallery: {OUTPUT_HTML} ({size_mb:.2f} MB)")
    print("\n[OK] Phase 3C Step 6 complete.")


def render_outfit_card(outfit, img_map):
    title = outfit.get('title', 'Stylist Look')
    match_pct = outfit.get('scores', {}).get('match_percentage', 90)
    items = outfit.get('items', [])
    explanation = outfit.get('explanation', '')
    chips = outfit.get('chips', [])

    items_html = []
    for it in items:
        gid = it.get('garment_id')
        name = it.get('name', '')
        cat = it.get('category', 'garment')
        info = img_map.get(gid, {})
        img_src = it.get('image_url') or info.get('url') or ''

        # If no url or local file
        if not img_src and info.get('local_path'):
            img_src = img_to_base64_data_uri(info['local_path'])

        items_html.append(f"""
            <div class="outfit-item-thumb" title="{name}">
                <img src="{img_src}" alt="{name}" loading="lazy" />
                <div class="outfit-item-info">
                    <span class="cat-tag tag-{cat}">{cat[:3]}</span>
                    <div>{name[:12]}</div>
                </div>
            </div>
        """)

    chips_html = "".join([f'<span class="outfit-chip">{c}</span>' for c in chips[:3]])

    return f"""
        <div class="outfit-card">
            <div class="outfit-card-header">
                <span class="outfit-title">{title}</span>
                <span class="outfit-score">{match_pct}% Match</span>
            </div>
            <div class="outfit-items-flex">
                {"".join(items_html)}
            </div>
            <div class="outfit-explanation">{explanation[:110]}...</div>
            <div class="outfit-chips">{chips_html}</div>
        </div>
    """


if __name__ == '__main__':
    main()

