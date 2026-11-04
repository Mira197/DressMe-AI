"""Generate high-end HTML comparison gallery for Fashion Benchmark BO2."""
import os
import json
import html

METADATA_FILE = "dataset_benchmark_bo2/sample_metadata_bo2.json"
OUTPUT_HTML = "dataset_benchmark_bo2/dataset_comparison_bo2.html"

with open(METADATA_FILE, "r", encoding="utf-8") as f:
    items = json.load(f)

# Dataset summary statistics
datasets = {}
categories_set = set()
for item in items:
    ds = item["dataset"]
    datasets.setdefault(ds, []).append(item)
    categories_set.add(item.get("category", "other"))

categories_list = sorted(list(categories_set))

html_content = f"""<!DOCTYPE html>
<html lang="fr">
<head>
    <meta charset="UTF-8">
    <meta name="viewport" content="width=device-width, initial-scale=1.0">
    <title>DressMe AI Stylist — Fashion Dataset Benchmark (Phase 3A)</title>
    <link rel="preconnect" href="https://fonts.googleapis.com">
    <link rel="preconnect" href="https://fonts.gstatic.com" crossorigin>
    <link href="https://fonts.googleapis.com/css2?family=Plus+Jakarta+Sans:wght@300;400;500;600;700;800&family=Playfair+Display:ital,wght@0,600;0,700;1,600&display=swap" rel="stylesheet">
    <style>
        :root {{
            --bg-primary: #0a0c10;
            --bg-secondary: #12151c;
            --bg-card: rgba(22, 27, 34, 0.75);
            --border-color: rgba(255, 255, 255, 0.08);
            --border-hover: rgba(99, 102, 241, 0.4);
            --accent-primary: #6366f1;
            --accent-gradient: linear-gradient(135deg, #6366f1 0%, #a855f7 50%, #ec4899 100%);
            --text-main: #f8fafc;
            --text-muted: #94a3b8;
            --text-dim: #64748b;
            --badge-packshot: #0ea5e9;
            --badge-flatlay: #10b981;
            --badge-person: #f59e0b;
            --badge-synthetic: #ec4899;
            --font-sans: 'Plus Jakarta Sans', system-ui, sans-serif;
            --font-serif: 'Playfair Display', Georgia, serif;
        }}

        * {{
            box-sizing: border-box;
            margin: 0;
            padding: 0;
        }}

        body {{
            background-color: var(--bg-primary);
            color: var(--text-main);
            font-family: var(--font-sans);
            line-height: 1.6;
            min-height: 100vh;
            padding-bottom: 80px;
        }}

        header {{
            background: linear-gradient(180deg, rgba(18, 21, 28, 0.95) 0%, rgba(10, 12, 16, 0.8) 100%);
            border-bottom: 1px solid var(--border-color);
            padding: 40px 5% 30px;
            position: sticky;
            top: 0;
            z-index: 50;
            backdrop-filter: blur(16px);
        }}

        .header-top {{
            display: flex;
            justify-content: space-between;
            align-items: center;
            flex-wrap: wrap;
            gap: 20px;
            margin-bottom: 24px;
        }}

        .brand-badge {{
            display: inline-flex;
            align-items: center;
            gap: 8px;
            background: rgba(99, 102, 241, 0.15);
            border: 1px solid rgba(99, 102, 241, 0.3);
            color: #818cf8;
            padding: 6px 14px;
            border-radius: 9999px;
            font-size: 0.75rem;
            font-weight: 700;
            text-transform: uppercase;
            letter-spacing: 0.08em;
        }}

        h1 {{
            font-family: var(--font-serif);
            font-size: 2.2rem;
            font-weight: 700;
            letter-spacing: -0.02em;
            background: var(--accent-gradient);
            -webkit-background-clip: text;
            -webkit-text-fill-color: transparent;
            margin-top: 6px;
        }}

        .subtitle {{
            color: var(--text-muted);
            font-size: 0.95rem;
            max-width: 700px;
            margin-top: 4px;
        }}

        .stats-summary {{
            display: flex;
            gap: 16px;
            flex-wrap: wrap;
        }}

        .stat-box {{
            background: var(--bg-card);
            border: 1px solid var(--border-color);
            border-radius: 12px;
            padding: 12px 20px;
            text-align: center;
            min-width: 110px;
        }}

        .stat-val {{
            font-size: 1.5rem;
            font-weight: 800;
            color: #fff;
        }}

        .stat-label {{
            font-size: 0.72rem;
            color: var(--text-dim);
            text-transform: uppercase;
            font-weight: 600;
        }}

        /* Controls: Filter & Tabs */
        .controls-bar {{
            display: flex;
            justify-content: space-between;
            align-items: center;
            flex-wrap: wrap;
            gap: 16px;
        }}

        .tabs-group {{
            display: flex;
            gap: 8px;
            overflow-x: auto;
            padding-bottom: 4px;
        }}

        .tab-btn {{
            background: rgba(255, 255, 255, 0.04);
            border: 1px solid var(--border-color);
            color: var(--text-muted);
            padding: 8px 16px;
            border-radius: 8px;
            font-size: 0.85rem;
            font-weight: 600;
            cursor: pointer;
            transition: all 0.2s ease;
            white-space: nowrap;
        }}

        .tab-btn:hover {{
            background: rgba(255, 255, 255, 0.08);
            color: #fff;
        }}

        .tab-btn.active {{
            background: var(--accent-primary);
            border-color: var(--accent-primary);
            color: #fff;
            box-shadow: 0 4px 14px rgba(99, 102, 241, 0.4);
        }}

        .filter-group {{
            display: flex;
            align-items: center;
            gap: 8px;
            flex-wrap: wrap;
        }}

        .filter-btn {{
            background: transparent;
            border: 1px solid var(--border-color);
            color: var(--text-dim);
            padding: 6px 14px;
            border-radius: 20px;
            font-size: 0.8rem;
            cursor: pointer;
            transition: all 0.2s ease;
        }}

        .filter-btn:hover {{
            color: var(--text-main);
            border-color: rgba(255, 255, 255, 0.2);
        }}

        .filter-btn.active {{
            background: rgba(255, 255, 255, 0.12);
            color: #fff;
            border-color: rgba(255, 255, 255, 0.3);
            font-weight: 600;
        }}

        /* Content Container */
        .main-container {{
            max-width: 1600px;
            margin: 30px auto;
            padding: 0 4%;
        }}

        /* Dataset Section */
        .dataset-section {{
            margin-bottom: 50px;
            background: var(--bg-secondary);
            border: 1px solid var(--border-color);
            border-radius: 18px;
            padding: 28px;
            box-shadow: 0 10px 30px rgba(0, 0, 0, 0.2);
        }}

        .dataset-header {{
            display: flex;
            justify-content: space-between;
            align-items: flex-start;
            flex-wrap: wrap;
            gap: 16px;
            margin-bottom: 22px;
            border-bottom: 1px solid var(--border-color);
            padding-bottom: 18px;
        }}

        .dataset-title-block {{
            display: flex;
            align-items: center;
            gap: 14px;
        }}

        .dataset-rank {{
            background: linear-gradient(135deg, #f59e0b, #d97706);
            color: #000;
            font-weight: 800;
            font-size: 0.85rem;
            padding: 4px 10px;
            border-radius: 6px;
            letter-spacing: 0.05em;
        }}

        .dataset-name {{
            font-size: 1.4rem;
            font-weight: 700;
            color: #fff;
        }}

        .dataset-score-badge {{
            background: rgba(99, 102, 241, 0.15);
            border: 1px solid rgba(99, 102, 241, 0.4);
            color: #a5b4fc;
            padding: 6px 14px;
            border-radius: 8px;
            font-size: 0.9rem;
            font-weight: 700;
        }}

        .dataset-meta-specs {{
            color: var(--text-muted);
            font-size: 0.82rem;
            line-height: 1.5;
            margin-top: 6px;
        }}

        /* Grid of Products */
        .product-grid {{
            display: grid;
            grid-template-columns: repeat(auto-fill, minmax(230px, 1fr));
            gap: 18px;
        }}

        /* Product Card */
        .product-card {{
            background: var(--bg-card);
            border: 1px solid var(--border-color);
            border-radius: 14px;
            overflow: hidden;
            display: flex;
            flex-direction: column;
            transition: all 0.25s cubic-bezier(0.16, 1, 0.3, 1);
            backdrop-filter: blur(8px);
        }}

        .product-card:hover {{
            transform: translateY(-4px);
            border-color: var(--border-hover);
            box-shadow: 0 12px 28px rgba(0, 0, 0, 0.4);
        }}

        .image-wrapper {{
            position: relative;
            width: 100%;
            padding-top: 130%; /* 4:3 or standard fashion vertical ratio */
            background: #ffffff; /* White background for fashion packshot contrast */
            overflow: hidden;
        }}

        .product-img {{
            position: absolute;
            top: 0;
            left: 0;
            width: 100%;
            height: 100%;
            object-fit: contain;
            padding: 6px;
            transition: transform 0.3s ease;
        }}

        .product-card:hover .product-img {{
            transform: scale(1.05);
        }}

        .card-badges {{
            position: absolute;
            top: 10px;
            left: 10px;
            right: 10px;
            display: flex;
            justify-content: space-between;
            pointer-events: none;
        }}

        .pill-badge {{
            font-size: 0.68rem;
            font-weight: 700;
            text-transform: uppercase;
            padding: 4px 8px;
            border-radius: 4px;
            box-shadow: 0 2px 6px rgba(0,0,0,0.3);
        }}

        .pill-res {{
            background: rgba(0, 0, 0, 0.7);
            color: #fff;
            backdrop-filter: blur(4px);
        }}

        .pill-pres {{
            background: rgba(99, 102, 241, 0.85);
            color: #fff;
        }}

        .pill-pres.person {{ background: #d97706; }}
        .pill-pres.flat-lay {{ background: #059669; }}
        .pill-pres.isolated {{ background: #0284c7; }}
        .pill-pres.synthetic {{ background: #db2777; }}

        .card-details {{
            padding: 14px;
            display: flex;
            flex-direction: column;
            gap: 6px;
            flex-grow: 1;
        }}

        .card-category {{
            font-size: 0.72rem;
            font-weight: 700;
            text-transform: uppercase;
            letter-spacing: 0.05em;
            color: #818cf8;
        }}

        .card-title {{
            font-size: 0.86rem;
            font-weight: 600;
            color: #f1f5f9;
            line-height: 1.35;
            display: -webkit-box;
            -webkit-line-clamp: 2;
            -webkit-box-orient: vertical;
            overflow: hidden;
            text-overflow: ellipsis;
            min-height: 2.3em;
        }}

        .card-footer {{
            margin-top: auto;
            padding-top: 10px;
            border-top: 1px solid rgba(255, 255, 255, 0.05);
            display: flex;
            justify-content: space-between;
            align-items: center;
            font-size: 0.72rem;
            color: var(--text-dim);
        }}

        .card-id {{
            font-family: monospace;
            background: rgba(255, 255, 255, 0.06);
            padding: 2px 6px;
            border-radius: 4px;
        }}

        /* Gated Notice Card */
        .gated-box {{
            background: rgba(239, 68, 68, 0.08);
            border: 1px dashed rgba(239, 68, 68, 0.3);
            border-radius: 12px;
            padding: 24px;
            color: #fca5a5;
            display: flex;
            align-items: center;
            gap: 16px;
        }}

        .gated-box svg {{
            width: 32px;
            height: 32px;
            flex-shrink: 0;
            stroke: #ef4444;
        }}

        /* Floating Lightbox */
        .modal {{
            display: none;
            position: fixed;
            top: 0;
            left: 0;
            width: 100vw;
            height: 100vh;
            background: rgba(0, 0, 0, 0.9);
            z-index: 1000;
            justify-content: center;
            align-items: center;
            padding: 40px;
        }}

        .modal.active {{
            display: flex;
        }}

        .modal-content {{
            max-width: 90vw;
            max-height: 90vh;
            display: flex;
            flex-direction: column;
            background: var(--bg-secondary);
            border-radius: 16px;
            overflow: hidden;
            border: 1px solid var(--border-color);
        }}

        .modal-img {{
            max-width: 80vw;
            max-height: 75vh;
            object-fit: contain;
            background: #fff;
        }}

        .modal-info {{
            padding: 16px 20px;
            display: flex;
            justify-content: space-between;
            align-items: center;
            background: var(--bg-card);
        }}

        .close-btn {{
            background: transparent;
            border: none;
            color: #fff;
            font-size: 1.6rem;
            cursor: pointer;
            padding: 0 10px;
        }}
    </style>
</head>
<body>

<header>
    <div class="header-top">
        <div>
            <div class="brand-badge">DressMe AI — BO2 Phase 3A</div>
            <h1>Fashion Catalog Benchmark</h1>
            <p class="subtitle">Analyse comparative et visuelle des 5 datasets candidats pour le catalogue Styliste IA face au baseline BO2 actuel.</p>
        </div>
        <div class="stats-summary">
            <div class="stat-box">
                <div class="stat-val">{len(items)}</div>
                <div class="stat-label">Images Échantillonnées</div>
            </div>
            <div class="stat-box">
                <div class="stat-val">5 + 1</div>
                <div class="stat-label">Datasets Évalués</div>
            </div>
            <div class="stat-box">
                <div class="stat-val">93.5%</div>
                <div class="stat-label">Meilleur Score</div>
            </div>
        </div>
    </div>

    <div class="controls-bar">
        <div class="tabs-group" id="datasetTabs">
            <button class="tab-btn active" data-ds="all">Tous les Datasets ({len(items)})</button>
            <button class="tab-btn" data-ds="ZooClaw-Fashion">ZooClaw (14)</button>
            <button class="tab-btn" data-ds="H&M Personalized Recommendations">H&M (11)</button>
            <button class="tab-btn" data-ds="Fashion LookMatch">LookMatch (14)</button>
            <button class="tab-btn" data-ds="Fashion-1K">Fashion-1K (14)</button>
            <button class="tab-btn" data-ds="Baseline BO2 (ashraq / Myntra)">Baseline BO2 (13)</button>
            <button class="tab-btn" data-ds="Garments2Look (Mytheresa/Polyvore)">Garments2Look (Gated)</button>
        </div>

        <div class="filter-group" id="categoryFilters">
            <span style="font-size: 0.75rem; color: var(--text-dim); text-transform: uppercase; font-weight: 700;">Catégorie :</span>
            <button class="filter-btn active" data-cat="all">Toutes</button>
            <button class="filter-btn" data-cat="tops">Tops</button>
            <button class="filter-btn" data-cat="bottoms">Bottoms</button>
            <button class="filter-btn" data-cat="outerwear">Outerwear</button>
            <button class="filter-btn" data-cat="shoes">Shoes</button>
            <button class="filter-btn" data-cat="accessories">Accessories</button>
            <button class="filter-btn" data-cat="dresses">Dresses</button>
        </div>
    </div>
</header>

<main class="main-container">
"""

# Specific dataset order and metadata descriptions
dataset_configs = [
    {
        "name": "ZooClaw-Fashion",
        "rank": "#1 Recommandé",
        "score": "93.5 / 100",
        "meta": "Photos studio multi-marques ultra-nettes (SSENSE / Luxury). Résolutions 1000x1334 à 1812x2048. Packshots isolés sans mannequins. Licence : CC BY-NC 4.0."
    },
    {
        "name": "H&M Personalized Recommendations",
        "rank": "#2 Recommandé",
        "score": "87.5 / 100",
        "meta": "Catalogue officiel H&M mondial (105k articles). Métadonnées exemplaires (couleur, type, coupe, transactions). Résolutions ~1166x1750. Packshots pack / ghost mannequin."
    },
    {
        "name": "Fashion LookMatch",
        "rank": "#3 Synthétique",
        "score": "82.0 / 100",
        "meta": "1 000 images 100% synthétiques générées par Stable Diffusion XL (SDXL). Vêtements centrés sur fond neutre. Format 1024x1024. Licence : MIT."
    },
    {
        "name": "Fashion-1K",
        "rank": "#4 Flatlay Niche",
        "score": "74.0 / 100",
        "meta": "1 000 compositions vêtements à plat (Flat Lay) et ghost mannequins sans aucun visage ni membre humain. Format 1124x1124. Licence : OpenRAIL."
    },
    {
        "name": "Baseline BO2 (ashraq / Myntra)",
        "rank": "Baseline Actuel",
        "score": "68.0 / 100",
        "meta": "Collection Qdrant dressme_garments_bo2 actuelle (919 articles). E-commerce Myntra classique, vignettes 60x80 indexées par CLIP, 13 originaux haute résolution 900x1200."
    },
    {
        "name": "Garments2Look (Mytheresa/Polyvore)",
        "rank": "Gated / Inaccessible",
        "score": "N/A (Restreint)",
        "meta": "Dataset CVPR 2026 de 98k tenues multi-références Mytheresa & Polyvore. REQUIS ACCÈS & TOKEN HF (HTTP 401 Gated Repo). Aucune donnée publique téléchargeable sans authentification."
    }
]

for cfg in dataset_configs:
    ds_name = cfg["name"]
    ds_items = datasets.get(ds_name, [])
    
    html_content += f"""
    <section class="dataset-section" data-dataset-section="{ds_name}">
        <div class="dataset-header">
            <div>
                <div class="dataset-title-block">
                    <span class="dataset-rank">{cfg["rank"]}</span>
                    <h2 class="dataset-name">{ds_name}</h2>
                </div>
                <p class="dataset-meta-specs">{cfg["meta"]}</p>
            </div>
            <div class="dataset-score-badge">Score Pondéré : {cfg["score"]}</div>
        </div>
    """
    
    if ds_name.startswith("Garments2Look"):
        html_content += f"""
        <div class="gated-box">
            <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2">
                <rect x="3" y="11" width="18" height="11" rx="2" ry="2"></rect>
                <path d="M7 11V7a5 5 0 0 1 10 0v4"></path>
            </svg>
            <div>
                <strong>Accès Restreint (Gated Dataset) :</strong> Le dépôt Hugging Face <code>ArtmeScienceLab/Garments2Look</code> renvoie une erreur <code>401 Client Error</code>. Conformément aux consignes de sécurité, aucun contournement d'authentification n'a été effectué et aucune image externe n'a été substituée.
            </div>
        </div>
        """
    else:
        html_content += '<div class="product-grid">'
        for item in ds_items:
            cat_norm = item.get("category", "other").lower()
            if cat_norm in ["top", "tshirt", "t-shirt", "shirt"]: cat_norm = "tops"
            elif cat_norm in ["bottom", "pant", "pants", "jeans"]: cat_norm = "bottoms"
            elif cat_norm in ["jacket", "coat"]: cat_norm = "outerwear"
            elif cat_norm in ["shoes", "sneakers", "footwear"]: cat_norm = "shoes"
            
            pres = item.get("presentation", "packshot").lower()
            pres_class = "isolated"
            if "person" in pres: pres_class = "person"
            elif "flat" in pres: pres_class = "flat-lay"
            elif item.get("is_ai_generated"): pres_class = "synthetic"
            
            ai_flag = '<span class="pill-badge pill-pres synthetic" style="margin-left:4px;">SDXL AI</span>' if item.get("is_ai_generated") else ''
            
            html_content += f"""
            <div class="product-card" data-category="{cat_norm}">
                <div class="image-wrapper" onclick="openModal('{item["rel_path"]}', '{html.escape(item["title"])}', '{item["resolution"]}', '{item["dataset"]}')">
                    <img class="product-img" src="{item["rel_path"]}" alt="{html.escape(item["title"])}" loading="lazy">
                    <div class="card-badges">
                        <span class="pill-badge pill-res">{item["resolution"]}</span>
                        <div>
                            <span class="pill-badge pill-pres {pres_class}">{pres}</span>
                            {ai_flag}
                        </div>
                    </div>
                </div>
                <div class="card-details">
                    <span class="card-category">{cat_norm}</span>
                    <div class="card-title" title="{html.escape(item["title"])}">{html.escape(item["title"])}</div>
                    <div class="card-footer">
                        <span class="card-id">ID: {item["id"]}</span>
                        <span>{item.get("sample_type", "rep")}</span>
                    </div>
                </div>
            </div>
            """
        html_content += '</div>'
        
    html_content += '</section>'

html_content += """
</main>

<!-- Lightbox Modal -->
<div class="modal" id="imageModal" onclick="closeModal()">
    <div class="modal-content" onclick="event.stopPropagation()">
        <img class="modal-img" id="modalImg" src="" alt="Zoom">
        <div class="modal-info">
            <div>
                <strong id="modalTitle" style="color:#fff;">Titre</strong>
                <div id="modalMeta" style="color:var(--text-muted); font-size:0.8rem; margin-top:4px;">Specs</div>
            </div>
            <button class="close-btn" onclick="closeModal()">&times;</button>
        </div>
    </div>
</div>

<script>
    // Tab switching (by Dataset)
    const tabs = document.querySelectorAll('.tab-btn');
    const sections = document.querySelectorAll('.dataset-section');

    tabs.forEach(tab => {
        tab.addEventListener('click', () => {
            tabs.forEach(t => t.classList.remove('active'));
            tab.classList.add('active');
            const targetDs = tab.getAttribute('data-ds');

            sections.forEach(sec => {
                const secDs = sec.getAttribute('data-dataset-section');
                if (targetDs === 'all' || secDs.includes(targetDs)) {
                    sec.style.display = 'block';
                } else {
                    sec.style.display = 'none';
                }
            });
        });
    });

    // Category filtering
    const catFilters = document.querySelectorAll('.filter-btn');
    const cards = document.querySelectorAll('.product-card');

    catFilters.forEach(btn => {
        btn.addEventListener('click', () => {
            catFilters.forEach(b => b.classList.remove('active'));
            btn.classList.add('active');
            const targetCat = btn.getAttribute('data-cat');

            cards.forEach(card => {
                const cardCat = card.getAttribute('data-category');
                if (targetCat === 'all' || cardCat === targetCat) {
                    card.style.display = 'flex';
                } else {
                    card.style.display = 'none';
                }
            });
        });
    });

    // Lightbox modal logic
    function openModal(imgSrc, title, res, ds) {
        document.getElementById('modalImg').src = imgSrc;
        document.getElementById('modalTitle').innerText = title;
        document.getElementById('modalMeta').innerText = `Dataset: ${ds} | Résolution: ${res}`;
        document.getElementById('imageModal').classList.add('active');
    }

    function closeModal() {
        document.getElementById('imageModal').classList.remove('active');
    }

    document.addEventListener('keydown', (e) => {
        if (e.key === 'Escape') closeModal();
    });
</script>
</body>
</html>
"""

with open(OUTPUT_HTML, "w", encoding="utf-8") as f:
    f.write(html_content)

print(f"Comparison gallery successfully generated at: {OUTPUT_HTML}")
