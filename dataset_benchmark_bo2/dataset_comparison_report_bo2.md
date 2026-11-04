# DressMe BO2 — Phase 3A : Rapport d'Évaluation Comparative des Datasets Mode

## 1. Objectif du Benchmark

L'objectif de cette **Phase 3A** est d'évaluer rigoureusement cinq datasets de mode contemporains afin d'identifier le catalogue le plus pertinent pour le sous-système **BO2 — Styliste IA Personnalisé** de DressMe-AI.

Actuellement, la collection Qdrant active `dressme_garments_bo2` héberge **919 vêtements** (dérivés du dataset `ashraq/fashion-product-images-small` issu du catalogue Myntra), indexés avec le modèle multimodal **CLIP ViT-B/32**. Bien que fonctionnel pour la logique de filtrage et de recommandation, ce catalogue souffre de limitations visuelles notables :
- Résolution native très faible (vignettes 60×80 et 80×100 indexées).
- Esthétique datée (années 2012–2019) manquant de modernité et de sophistication.
- Présence hétérogène de mannequins coupés, membres humains et cadrages asymétriques.

DressMe recherche un catalogue composé de :
1. Vêtements modernes, tendances et visuellement séduisants.
2. Photos de produits ultra-nettes, haute définition, avec éclairage de studio professionnel.
3. Vêtements isolés (*packshots / ghost mannequin / flat-lay*) sans visages ni corps humains distrayants.
4. Une riche diversité de catégories : tops, bas, vêtements d'extérieur, chaussures et accessoires.
5. Une compatibilité fluide des métadonnées avec le moteur de recommandation contextuel et personnalisé de BO2.

> **Règle de sécurité stricte :** Cette phase est exclusivement dédiée à la recherche, l'échantillonnage, la comparaison visuelle et l'évaluation. **Aucune collection Qdrant n'a été modifiée ou créée**, aucun code d'application n'a été altéré, et aucun modèle lourd n'a été installé.

---

## 2. Vue d'Ensemble des Datasets Évalués

| Dataset | Source / Organisation | Type d'Images | Volume Total | Résolution Typique | Licence | Statut d'Accès |
| :--- | :--- | :--- | :--- | :--- | :--- | :--- |
| **ZooClaw-Fashion** | Serendipity One (`srpone/zooclaw-fashion-eval`) | Packshots e-commerce réels multi-marques | 28 474 articles | 1000×1334 à 1812×2048 | CC BY-NC 4.0 | Accessible (Streaming Parquet) |
| **H&M Recommendations** | H&M Retail Group (Kaggle / `tomytjandra`) | Photos studio réelles e-commerce | 105 100 articles | 1166×1750 à 1531×1750 | Kaggle Competition | Accessible (Dataset & Captions) |
| **Fashion LookMatch** | Orian Rivlin (`orianrivlin/fashion-lookmatch-dataset`) | Synthétique (Stable Diffusion XL) | 1 000 images | 1024×1024 | MIT | Accessible (Parquet) |
| **Fashion-1K** | Humanbased-AI (`Humanbased-AI/Fashion-1K`) | Flat-lays & packshots réels | 1 000 images | 1124×1124 | OpenRAIL | Accessible (ImageFolder) |
| **Baseline BO2 Actuel** | Myntra / `ashraq/fashion-product-images-small` | E-commerce indien standard | 919 indexés (44k brut) | 60×80 (vignettes) / 900×1200 | Open Research | Accessible (Localement en base) |
| **Garments2Look** | ArtmeScienceLab (`ArtmeScienceLab/Garments2Look`) | Mytheresa / Polyvore haute couture | 98 012 tenues | 576×768 à 1024×1536 | Apache 2.0 (Code) | **Restreint / Gated (HTTP 401)** |

---

## 3. Qualité Visuelle, Tendance et Présence Humaine

### 3.1. ZooClaw-Fashion (Score Visuel : 5.0/5)
- **Esthétique & Tendance :** Exceptionnelle. Produits issus de plateformes contemporaines de créateurs (Golden Goose, Acne Studios, Chloé, Molo). Les coupes, finitions et textures reflètent les tendances de mode internationale 2024–2026.
- **Netteté & Éclairage :** Studio professionnel de premier ordre, piqué remarquable révélant la texture des mailles, du denim et du cuir.
- **Présence humaine :** Quasi-nulle. La grande majorité des articles sont des packshots en suspension ou posés à plat sur fond blanc ou gris très clair neutre.

### 3.2. H&M Personalized Recommendations (Score Visuel : 4.2/5)
- **Esthétique & Tendance :** Style *fast fashion* et *ready-to-wear* grand public, moderne, sobre et polyvalent. Très adapté aux profils vestimentaires décontractés, universitaires et professionnels de bureau.
- **Netteté & Éclairage :** Très haute qualité d'éclairage commercial régulier, photographies professionnelles 1166×1750 sans ombres dures.
- **Présence humaine :** Environ 80% de *ghost mannequins* (mannequins invisibles) et packshots à plat, avec environ 20% de photos portées sur modèles.

### 3.3. Fashion LookMatch (Score Visuel : 3.5/5)
- **Esthétique & Tendance :** Variée et bien balancée, mais **100% synthétique**. Généré par Stable Diffusion XL base 1.0.
- **Netteté & Artefacts :** Bonne définition en 1024×1024, mais présente les signatures caractéristiques de la diffusion : contours parfois trop doux, symétrie non fonctionnelle des coutures ou poches, et textures synthétiques manquant de réalisme tactile.
- **Présence humaine :** Absente à 100% (les prompts imposaient un cadrage centré de produit isolé sans humain).

### 3.4. Fashion-1K (Score Visuel : 3.8/5)
- **Esthétique & Tendance :** Axé sur des tenues estivales et bohèmes féminines, avec une mise en scène esthétique en *flat lay* soignée.
- **Netteté :** Bonne (1124×1124).
- **Présence humaine :** Rigoureusement aucune (sans visage, sans peau). Idéal pour la présentation directe, mais la perspective à plat modifie le drapé naturel des vêtements.

### 3.5. Garments2Look (Analyse Documentaire)
- **Limitation d'accès constatée :** Le dépôt Hugging Face officiel `ArtmeScienceLab/Garments2Look` est **verrouillé par authentification (Gated Repo)** et retourne un code HTTP `401 Client Error`. Conformément aux règles d'intégrité, aucune tentative de contournement n'a été menée.
- **Potentiel théorique :** D'après la publication CVPR 2026, il s'agit d'un dataset luxueux de 98k tenues avec pièces isolées issues de Mytheresa.

### 3.6. Baseline BO2 Actuel (Score Visuel : 2.5/5)
- Les vignettes 60×80 actuellement indexées dans Qdrant pixellisent dès qu'elles sont affichées dans l'interface React. Bien que 13 articles disposent d'originaux 900×1200 dans le dossier de travail, l'ensemble du catalogue conserve une patine visuelle des années 2010 qui dessert le positionnement haut de gamme de DressMe.

---

## 4. Résolutions d'Image et Diversité des Catégories

### Répartition constatée sur les échantillons réels prélevés :

| Dataset | Résolution (L×H) | Tops | Bottoms | Outerwear | Footwear | Accessories / Bags | Total Prélevé |
| :--- | :--- | :---: | :---: | :---: | :---: | :---: | :---: |
| **ZooClaw-Fashion** | 1000×1334 à 1812×2048 | 4 | 3 | 3 | 2 | 2 | **14** |
| **H&M Recommendations** | 1166×1750 à 1531×1750 | 3 | 3 | 3 | 0 (textiles) | 2 | **11** |
| **Fashion LookMatch** | 1024×1024 | 3 | 3 | 3 | 3 | 2 | **14** |
| **Fashion-1K** | 1124×1124 | 1 | 0 | 1 | 1 | 4 (8 robes) | **14** |
| **Baseline BO2** | 900×1200 | 4 | 3 | 2 | 2 | 2 | **13** |
| **Garments2Look** | 576×768 à 1024×1536 | - | - | - | - | - | **0 (Gated)** |

*Remarque sur H&M :* Le shard textuel exploré contenait principalement des vêtements textiles (hauts, bas, vestes, lingerie et accessoires). Les chaussures H&M sont répertoriées dans d'autres partitions du dataset global Kaggle (`product_group_name == 'Shoes'`).

---

## 5. Compatibilité Métadonnées avec l'Architecture BO2

### 5.1. Spécifications requises par BO2
Pour alimenter sans friction le pipeline actuel (`ingestion_bo2.py`, `retrieval_bo2.py`, `recommender_bo2.py`), un article requiert :
- `garment_id` : Identifiant entier unique.
- `name` : Nom lisible pour l'UI et le prompt LLM.
- `category` : Clé canonique (`tops`, `bottoms`, `footwear`, `outerwear`, `accessories`).
- `color` : Couleur de base (cruciale pour le calcul `color_harmony`).
- `article_type` : Type vestimentaire (ex: `blazers`, `jeans`, `casual shoes` pour les filtres `OCCASION_RULES`).
- `season` : Saison (`Summer`, `Winter`, `Spring`, `Fall`, `All season`).
- `usage` : Formality / Registre (`Casual`, `Formal`, `Ethnic`, `Party`).
- `gender` : Cible (`Men`, `Women`, `Unisex`).

### 5.2. Tableau Comparatif de Disponibilité des Attributs

| Champ Requis BO2 | ZooClaw-Fashion | H&M Recommendations | Fashion LookMatch | Fashion-1K |
| :--- | :--- | :--- | :--- | :--- |
| **ID / Nom** | Direct (`corpus_id`, `title`, `brand`) | Direct (`article_id`, `prod_name`) | Direct (`id`, `caption`) | Nom de fichier (`0001`) |
| **Category** | Présent (`top`, `bottom`, `outerwear`, `bag`, `shoes`) | Présent (`product_group_name`) | Présent (12 classes) | **Absent** (à inférer) |
| **Article Type** | Présent dans le titre (`sweater`, `boots`) | Direct (`product_type_name`) | Présent (`category`) | **Absent** (à inférer) |
| **Color** | À inférer (CLIP / VLM) | **Direct (`colour_group_name`)** | Direct (`color`) | **Absent** (à inférer) |
| **Gender** | Présent (`demographic`) | Direct (`index_group_name`) | Absent (Unisex par défaut) | **Absent** (à inférer) |
| **Season** | À inférer (heuristique ou CLIP) | Heuristique via `section_name` | Direct (`season`) | **Absent** (à inférer) |
| **Usage / Formality** | Heuristique via marque & catégorie | Heuristique via section | Direct (`style_tags`) | **Absent** (à inférer) |

### 5.3. Impact Technique sur CLIP, Qdrant et le Moteur de Recommandation
- **Indexation CLIP :** Les images de ZooClaw (1000×1334) et H&M (1166×1750) améliorent drastiquement la séparabilité dans l'espace latent 512-d par rapport aux vignettes 60×80 du baseline. Les embeddings captent des motifs fins (textile, rayures, textures) inaccessibles auparavant.
- **Composition des Tenues :** H&M et ZooClaw permettent de composer l'ensemble complet (Top + Bottom + Footwear + Veste + Accessoire) sans rupture.
- **Effort d'adaptation :**
  - **H&M :** Effort minimal (simple fichier de mapping de colonnes).
  - **ZooClaw :** Effort faible (nécessite une fonction d'enrichissement zero-shot pour la couleur et la saison lors de l'ingestion).
  - **Fashion-1K :** Effort élevé (absence totale de métadonnées tabulaires, inférence obligatoire de 100% des attributs).

---

## 6. Évaluation Chiffrée et Matrice de Pondération

Conformément à la grille de pondération définie :
1. **Fashion aesthetics / trendiness :** 30%
2. **Image quality / sharpness :** 25%
3. **Individual garments without people :** 20%
4. **Category diversity :** 15%
5. **Metadata quality / BO2 compatibility :** 10%

$$\text{Score Pondéré (sur 100)} = \left(\sum \text{Score} \times \text{Poids}\right) \times 20$$

| Critère (Poids) | ZooClaw-Fashion | H&M Recommendations | Fashion LookMatch | Fashion-1K | Baseline BO2 | Garments2Look |
| :--- | :---: | :---: | :---: | :---: | :---: | :---: |
| **Esthétique / Tendance (30%)** | **5.0** | 4.0 | 3.5 | 3.5 | 3.0 | *5.0\** |
| **Qualité / Netteté d'image (25%)** | **5.0** | 4.5 | 4.0 | 4.0 | 2.5 | *4.5\** |
| **Vêtements isolés sans humains (20%)** | 4.5 | 4.0 | **5.0** | **5.0** | 3.5 | *4.5\** |
| **Diversité des catégories (15%)** | 4.5 | **5.0** | 4.0 | 3.0 | 4.5 | *5.0\** |
| **Qualité métadonnées & BO2 (10%)** | 3.5 | **5.0** | 4.5 | 2.0 | **5.0** | *4.5\** |
| **Score Pondéré Calculé (/100)** | **93.5** | **87.5** | **82.0** | **74.0** | **68.0** | **Non noté (Gated)** |
| **Classement Final** | **1er** | **2ème** | **3ème** | **4ème** | **5ème** | **Exclu (401)** |

*\*Scores Garments2Look théoriques basés sur la littérature CVPR, mais non comptabilisés en raison de l'inaccessibilité publique directe.*

---

## 7. Recommandation des 2 Meilleurs Datasets

### 🏆 1er Recommandé : ZooClaw-Fashion (Score : 93.5 / 100)
- **Pourquoi :** C'est le catalogue qui apporte le plus grand saut qualitatif à l'expérience utilisateur de DressMe. Ses vêtements contemporains de créateurs et ses résolutions ultra-nettes (jusqu'à 2048px) métamorphosent l'interface du Styliste IA en une expérience digne des plateformes de luxe modernes (style Farfetch / SSENSE).
- **Adéquation VTO :** Les vêtements isolés sur fond clair constituent des entrées parfaites pour les modèles de Virtual Try-On (CatVTON / IDM-VTON) sans segmentation complexe préalable.

### 🥈 2ème Recommandé : H&M Personalized Recommendations (Score : 87.5 / 100)
- **Pourquoi :** Une richesse de métadonnées inégalée dans l'industrie de la mode. Toutes les variables requises par le moteur de recommandation (`colour_group_name`, `product_type_name`, `garment_group_name`) sont déjà catégorisées de manière rigoureuse et standardisée.
- **Polyvalence :** Couvre toutes les silhouettes de la vie quotidienne (travail, université, casual, sorties).

---

## 8. Analyse d'un Catalogue Hybride (ZooClaw + H&M)

La stratégie optimale pour DressMe BO2 consiste à **combiner ZooClaw et H&M en un catalogue hybride unifié** :
1. **ZooClaw** apporte les pièces maîtresses (*hero pieces*) : vestes de créateurs, sacs iconiques, baskets tendance et pièces d'expression visuelle forte.
2. **H&M** fournit les basiques indispensables et intemporels : t-shirts unis, chemises habillées, pantalons de toile, chinos, et accessoires quotidiens avec des métadonnées de couleurs parfaites.
3. **Synergie algorithmique :** Lors du calcul de compatibilité d'une tenue (ex: une veste créateur ZooClaw associée à un pantalon classique et un t-shirt neutre H&M), le moteur de recommandation peut composer des tenues à la fois réalistes, accessibles et ultra-stylées.

---

## 9. Contraintes d'Accès, Licences et Coûts Techniques

1. **ZooClaw-Fashion :**
   - Licence : `CC BY-NC 4.0` (usage académique et prototypage non commercial).
   - Coût technique : Téléchargement léger (~1.8 Go pour le parquet complet de 28 474 articles). Streaming instantané via l'API Hugging Face sans authentification requise.
2. **H&M Personalized Recommendations :**
   - Licence : Conditions de la compétition Kaggle (usage d'évaluation et de recherche).
   - Coût technique : Volume complet important (28 Go), mais accessible en sous-ensembles ciblés via le miroir Hugging Face (`tomytjandra/h-and-m-fashion-caption` ou extraction ciblée de 2 000 articles clés).
3. **Garments2Look :**
   - Statut : Inaccessible publiquement sans accord d'accès explicite et jeton Hugging Face. Aucune dépendance critique ne doit être établie sur ce dataset tant que les accès ne sont pas officiellement validés.

---

## 10. Proposition pour la Phase 3B (Validation Opérationnelle)

Pour valider ces conclusions sans perturber le système en production :
1. **Création d'une collection Qdrant de test isolée :**
   - Nommer la collection `dressme_garments_benchmark_bo2` ou tester dans un espace séparé (ex: `dressme_zooclaw_pilot_bo2` de 300 articles).
   - Ne jamais altérer la collection de référence `dressme_garments_bo2`.
2. **Pipeline d'enrichissement léger :**
   - Implémenter un script d'ingestion miroir `ingest_zooclaw_pilot_bo2.py` qui infère la couleur via CLIP pour les articles ZooClaw.
3. **Évaluation comparative des recommandations :**
   - Exécuter le `recommender_bo2.py` sur les deux catalogues en parallèle et comparer la cohérence esthétique et stylistique des Top-3 tenues générées pour l'utilisatrice de référence *Nour*.
