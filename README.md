# DressMe — Life & Style Planner (BO6 / DSO6)

## BO1 + BO3 + BO4 + BO5 + BO6

This branch adds BO5 Visual Fashion Discovery to `/discover`. Its catalogue, local vectors, feedback and saved browser outfits are independent of BO1, BO3, BO4 and BO6. BO5's saved outfits use the browser key `bo5-discovery-outfits` and are shown in Discover, not My Wardrobe. Existing storage is not migrated. The BO5 source branch's historical standalone instructions and observations are in `BO5.md`; use the commands below for this integrated branch.

Use Windows, Python 3.12 and a Node version supported by Vite 8. Keep the existing BO1, BO3, BO4 and BO6 environments and `.env`. BO5 requires its own environment because its pinned Transformers version differs from the existing BO6 environment. Create `.venv-bo5` only if it does not already exist, then install BO5's source requirements:

```powershell
python -m venv .venv-bo5
.\.venv-bo5\Scripts\python.exe -m pip install -r requirements-bo5.txt
npm.cmd --prefix frontend ci
```

BO5 installation on the integration machine stopped with insufficient disk space. After freeing space safely, resume the `pip install` command above; do not overwrite existing environments. BO5's first model and catalogue preparation may require substantial additional disk space and network access. The source provides the following optional model preparation commands:

```powershell
.\.venv-bo5\Scripts\python.exe -m scripts.prepare_fashionclip
.\.venv-bo5\Scripts\python.exe -m scripts.prepare_outfit_detector
```

Start the existing services as documented in `BO1_BO4_BO6_INTEGRATION.md` and the BO3 section below. In a separate terminal, start BO5 from the project root:

```powershell
.\.venv-bo5\Scripts\python.exe -m uvicorn backend.app.bo5_main:app --host 127.0.0.1 --port 8765 --workers 1
```

Start the frontend with `.\scripts\start-frontend.ps1 -Port 8443`. Open `http://localhost:8443/wardrobe` (BO1), `/colors` (BO3), `/shopping` (BO4), `/discover` (BO5), or `/planner` (BO6). BO5 owns `/api/discovery` on port 8765; Vite proxies that prefix to BO5, `/api` to BO6 on 8000 and `/color-analysis` to BO3 on 8763. BO1 and BO4 use ports 8761 and 8764. Production and Vite preview need equivalent reverse-proxy routing. One BO5 worker must own its local Qdrant files.

BO5 uses embedded local Qdrant at `qdrant_storage/bo5`, collection `fashionclip_products_v1`, and product images and review data under `data/processed/`. Its runtime does not need PostgreSQL or a remote Qdrant key. FashionCLIP and Grounding DINO weights are cached under `models/`; optional trained heads and datasets are described in `BO5_REAL_PHOTO_TRAINING.md`. The catalogue must be populated using the BO5 interface before real discovery searches. Do not delete or recreate any existing store; initial model downloads and catalogue import require network access. BO3/BO6 Qdrant configuration and all other modules' data remain separate.

BO5 checks: `.\.venv-bo5\Scripts\python.exe -m pytest -q tests/test_discovery.py tests/test_real_photo_training.py`. The source tests use a deterministic encoder and temporary/in-memory stores; they do not establish real model accuracy. Existing BO1, BO3, BO4 and BO6 checks remain documented below.

## BO1 + BO3 + BO4 + BO6

This branch adds Personal Color Analysis at `/colors` to the existing BO1, BO4 and BO6 application. The modules retain their own data flows; BO3 does not send its palette or profile to the other modules. See `BO1_BO4_BO6_INTEGRATION.md` for the existing BO1/BO4/BO6 setup and limitations.

Use Windows, Python 3.12, a Node version supported by Vite 8, and Docker Desktop for the full BO6 service setup. Keep the separate BO1, BO4 and BO6 environments described in the integration guide. BO3 uses its own environment because MediaPipe's protobuf requirement conflicts with BO6's OR-Tools. `datasets` supports optional dataset ingestion. Install BO3 into a **new** environment rather than changing an existing one:

```powershell
python -m venv .venv-bo3
.\.venv-bo3\Scripts\python.exe -m pip install -r requirements-bo3.txt
npm.cmd --prefix frontend ci
```

For the full BO6 PostgreSQL, Qdrant, Ollama and n8n setup, follow the existing Windows instructions below and preserve the existing `.env` and volumes. The integration guide also documents BO6's explicitly limited offline mode.

Start the BO1, BO4 and BO6 services using `BO1_BO4_BO6_INTEGRATION.md`. Start BO3 and the frontend in separate terminals from the repository root:

```powershell
.\.venv-bo3\Scripts\python.exe -m uvicorn backend.app.bo3_main:app --host 127.0.0.1 --port 8763 --workers 1
.\scripts\start-frontend.ps1 -Port 8443
```

Open `http://localhost:8443/wardrobe` (BO1), `/colors` (BO3), `/shopping` (BO4), or `/planner` (BO6). BO1 uses port 8761, BO3 8763, BO4 8764, and BO6 8000. Vite proxies `/api` to BO6 and `/color-analysis` to BO3; production or Vite preview needs equivalent proxy rules. `VITE_API_BASE_URL` can override BO3's same-origin API base when a deployment provides suitable CORS.

BO3 accepts an image and optional style preference through `POST /color-analysis/analyze`. Its Qdrant collection is `bo3_color_profiles`, with separate image and profile vectors. Qdrant defaults to `http://127.0.0.1:6333` and uses `QDRANT_URL` and `QDRANT_API_KEY`; missing retrieval has an existing fallback. The optional dataset ingestion script loads `lihicarmeli/fashion-stylist-multimodal-v2`; the hair knowledge JSON is included in the source. CLIP and MiniLM weights may be downloaded on first use. BiSeNet uses an optional local `BO3_BISENET_MODEL_PATH`, otherwise its source checkpoint is downloaded; failures retain the implementation's fallback. Never run `scripts/recreate_bo3_multivector_collection.py` against data you need to preserve: it deletes the BO3 collection.

Optional Groq reasoning uses `GROQ_API_KEY` and `BO3_LLM_MODEL`; BO3 quality thresholds are listed in `.env.example`. Keep credentials in the ignored `.env`. Set `BO3_HAIRCLIP_API_URL` to the remote HairCLIP service URL to enable optional hair-color previews. The original uploaded portrait is sent to that service, once per supported recommendation, and up to four previews are returned; generation can take several minutes. If the service is unavailable, analysis continues without previews. The separate generic outfit try-on remains a sample preview.

Checks include `python -m pytest -q tests/test_bo3_hair_color.py tests/test_bo3_integration.py`, the existing BO1 and BO4 tests described in their guides, `python -m pytest -q tests/test_planner_api.py`, and `npm.cmd --prefix frontend run typecheck` / `npm.cmd --prefix frontend run build`.

## BO4 + BO6 : installation et lancement

Cette branche réunit le planner BO6 et Smart Shopping BO4 dans la même interface. BO4 fonctionne avec son propre service local et ses propres images et données ; les garde-robes BO4 et BO6 ne sont pas encore synchronisées. Les deux modules sont des démonstrations locales à utilisateur unique.

Prérequis : Windows, Python 3.12, Node compatible avec Vite 8, Docker Desktop. Depuis la racine, créer `.venv` avec `python -m venv .venv`, puis installer les dépendances communes et BO4 avec `.venv\Scripts\python.exe -m pip install -r requirements-bo4.txt`. Installer l'interface avec `npm.cmd --prefix frontend ci`. Si nécessaire pour le CPU, installer d'abord PyTorch CPU suivant la procédure ci-dessous. Les données d'entraînement et poids locaux ne sont pas téléchargés par pip ; pour préparer le CLIP de BO4, exécuter `.venv\Scripts\python.exe -m scripts.setup_bo4_models` (téléchargement réseau). Les modèles BO6 sont préparés par `scripts.prepare_ai` comme indiqué plus bas.

Démarrer les services BO6 et le workflow selon les instructions ci-dessous. Puis ouvrir trois terminaux depuis la racine : `./scripts/start-backend.ps1`, `./scripts/start-bo4.ps1` et `./scripts/start-frontend.ps1`. L'interface est sur http://localhost:8543 ; BO6 utilise le port 8000 et BO4 le port 8764. Si le port frontend change, utiliser le même numéro avec `./scripts/start-frontend.ps1 -Port 8443` et `./scripts/start-bo4.ps1 -FrontendPort 8443` pour autoriser cette origine. Les services BO4 restent destinés à un usage local sans authentification.

BO4 prend en charge l'analyse locale ; le fournisseur Groq est facultatif et exige sa configuration privée et le consentement explicite dans l'interface. Voir `ai/agents/bo4_farah_smart_shopping/bo4_farah_docs/bo4_farah_FRONTEND_API_GUIDE.md`. Ne jamais versionner les clés.

### Échantillon Polyvore pour BO4

L'échantillon visuel se place dans `ai/agents/bo4_farah_smart_shopping/data/bo4_farah_polyvore_compatibility_sample/` et ses métadonnées dans `data/bo4_farah_polyvore/bo4_farah_polyvore_item_metadata.json` sous le même dossier BO4. Ces données locales sont ignorées par Git. Les photos peuvent être chargées manuellement dans Smart Shopping pour essayer l'analyse ; elles constituent des articles de référence, pas une garde-robe personnelle.

Pour activer les cinq cas FITB via `/bo4/polyvore/cases`, l'index exige en plus `bo4_farah_valid.json`, `bo4_farah_fill_in_blank_valid.json` et `bo4_farah_validation.parquet` dans `data/bo4_farah_polyvore/`. Ces fichiers doivent correspondre aux empreintes de l'index. Le lecteur Parquet est inclus dans `requirements-bo4.txt`. La source Hugging Face référencée est soumise à autorisation ; obtenir les fichiers auprès de leur propriétaire ou par un accès autorisé. Les fonctionnalités Smart Shopping avec photos téléversées restent utilisables sans ces trois fichiers.

Le planner propose une tenue pour un événement, répartit des tenues sur une semaine et optimise une valise. La V1 fonctionne pour un utilisateur local avec **8 vêtements de démonstration et 12 combinaisons**. Les autres écrans du projet gardent leurs données de prototype.

Depuis le 14 octobre, le sélecteur « Garde-robe utilisée » propose par défaut **34 pièces et 53 combinaisons de démonstration** : 30 photos de produits et 4 illustrations IA inspirées de vêtements tunisiens, identifiées comme telles. Les occasions incluent Aïd, Ramadan, mariage, henna, diplôme, sport et bord de mer. Styles, occasions et températures restent des hypothèses à relire. Chaque nouveau job conserve un snapshot de son catalogue ; les anciens résultats gardent leurs données et preuves initiales. Voir [les exemples tunisiens](docs/EXEMPLES-TUNISIENS.md).

Si les photos manquent, le second catalogue est désactivé. Après téléchargement de l'échantillon public initial, lancer `.venv\Scripts\python.exe -m scripts.discover_demo_products`, `.venv\Scripts\python.exe -m scripts.prepare_cultural_assets`, puis `.venv\Scripts\python.exe -m scripts.prepare_product_catalog`. Les quatre PNG d'illustration sont conservés dans `data/assets/traditional/`. L'API accepte `catalog_id: "demo" | "products"` (défaut API `demo`, choix initial React `products`). `GET /api/planner/catalog?catalog_id=products` expose les pièces ; seuls les identifiants de photos sélectionnés sont servis, avec vérification SHA-256.

Pour reprendre le projet étape par étape : [guide détaillé de compréhension, lancement et tests](docs/GUIDE-LECTURE-ET-TESTS.md).

Dernière avancée : [intégration des vraies photos, tests des trois parcours et persistance du 11 octobre](docs/avancee-11-octobre.md).

Nouvelles fonctions : [calendrier, suivi réel, preuves techniques, diagnostics et fiche imprimable](docs/fonctionnalites-planner.md). La [connexion BO1/BO2](docs/BO1-BO2-CONTRAT.md) est préparée avec des contrats et un import validé ; les véritables endpoints/exports du groupe restent à fournir. Dernier contrôle : 150 tests Python réussis. [Valise Plan B](docs/VALISE-PLAN-B.md) ajoute deux simulations météo et une valise commune avec tenues de secours. La variété tient compte des pièces principales et « Modifier ce plan » conserve les versions ; voir le chapitre 18 du guide. « Renommer ce plan » sauvegarde un titre sans modifier la demande ni le calcul. Les anciennes illustrations restent accessibles via « Voir les anciens exemples ».

Les nouveaux plans affichent aussi le détail des temps dans « Preuves techniques → Où passe le temps ? ». Les prompts Contexte/Planification v6 réduisent les échanges inutiles ; les versions précédentes restent disponibles pour une comparaison. Voir [la mesure et le protocole avant/après](docs/PERFORMANCE-BO6.md). Les trois essais réels v6 ont terminé sans secours ni réponse invalide : événement 179 → 126 s, semaine 247 → 161 s, valise 209 → 165 s, avec les mêmes calculs métier. Ce sont des observations locales après chargement des modèles, pas des garanties statistiques.

## Lancer sur Windows

Prérequis : Python 3.12, Node compatible avec Vite 8, Docker Desktop démarré. Ouvrir PowerShell dans ce dossier.

```powershell
python -m venv .venv
.venv\Scripts\python.exe -m pip install -r requirements-ai.txt
.\scripts\bootstrap.ps1
docker compose up -d
docker compose exec -T ollama ollama pull qwen2.5:3b
.venv\Scripts\python.exe -m scripts.prepare_ai
.\scripts\install-workflow.ps1
```

`bootstrap.ps1` génère des secrets locaux dans `.env`, ignoré par Git, et conserve une configuration existante. Les quatre services utilisent leurs propres volumes `dressme_*`. Le premier téléchargement des modèles peut prendre du temps. Sur CPU, installer d'abord la roue PyTorch CPU pour réduire l'espace nécessaire :

```powershell
.venv\Scripts\python.exe -m pip install torch --index-url https://download.pytorch.org/whl/cpu
```

Dans **deux terminaux séparés**, lancer :

```powershell
# Terminal backend, depuis la racine
.\scripts\start-backend.ps1

# Terminal frontend, depuis la racine
cd frontend
npm.cmd ci
cd ..
.\scripts\start-frontend.ps1
```

Interface : http://localhost:8543/planner · API/OpenAPI : http://localhost:8000/docs · n8n : http://localhost:5678 · Qdrant : http://localhost:6333/dashboard. Le frontend transmet `/api` à FastAPI. Un seul worker backend doit être utilisé dans cette V1.

Le workflow exporté est `workflows/bo6-planner.json`. Le script l'importe, le publie et redémarre **uniquement le service DressMe n8n**. En cas de publication CLI impossible, l'importer dans l'éditeur n8n et cliquer sur **Publish**. L'instance locale peut demander la création de son compte propriétaire lors de la première ouverture.

## Tester sans Docker ni modèles

```powershell
.venv\Scripts\python.exe -m pip install -r requirements.txt
.\scripts\start-backend.ps1 -DevelopmentOnly
```

Ce mode explicite utilise SQLite dans `.cache/dressme-dev.db`, exécute directement les outils Python et désactive LLM, RAG et CLIP. Les résultats l'indiquent. Saisir une météo manuelle pour une démonstration entièrement hors ligne. Il permet de développer l'interface et les algorithmes ; il ne constitue pas la démonstration IA/n8n demandée par le cours. Fermer le terminal de développement, ouvrir un nouveau PowerShell et redémarrer le backend sans `-DevelopmentOnly` pour retrouver la configuration `.env` PostgreSQL/n8n/IA.

## Parcours et API

- **Événement** : date complète, ville, occasion et préférences ; jusqu'à trois tenues classées. Les exclusions et la disponibilité sont des contraintes.
- **Semaine** : sept jours maximum, deux activités par jour, score total pénalisé de 15 points par réutilisation des mêmes pièces principales (haut, bas ou robe) après leur première utilisation.
- **Valise** : mêmes limites de calendrier ; minimiser les pièces distinctes sous le plafond, puis maximiser le score. Chaque activité doit être couverte. Les pièces peuvent être réutilisées, sans gestion du lavage.
- **Météo** : prévision Open-Meteo (maximum journalier de température ressentie, probabilité de pluie et vent), ou valeurs manuelles identifiées. Dates hors horizon et destinations ambiguës demandent une saisie ; aucune prévision n'est fabriquée.
- **Sélection** : les alternatives sont vérifiées par le serveur et enregistrées. Un choix manuel n'est plus déclaré optimal. Pour une valise, seules des tenues utilisant les pièces déjà retenues sont proposées.

| Endpoint | Usage |
|---|---|
| `GET /api/planner/catalog` | Fournisseurs de garde-robe et de tenues de démonstration |
| `POST /api/planner/jobs` | Demande asynchrone, réponse 202 avec identifiant |
| `GET /api/planner/jobs/{id}` | État, résultat, provenance et traces des agents |
| `GET /api/planner/jobs` | Les 50 demandes les plus récentes |
| `PUT /api/planner/jobs/{id}/selection` | Corps `{event_id, outfit_id}` |

Exemple de demande :

```json
{
  "mode": "event",
  "events": [{"id": "cours", "title": "Cours du matin", "date": "2026-10-15", "city": "Tunis", "occasion": "university", "outdoor": false, "manual_weather": {"temperature_c": 23, "rain_probability": 10, "wind_kph": 15}}],
  "preferred_styles": ["casual", "minimal"],
  "excluded_item_ids": [],
  "max_pieces": 8
}
```

Occasions : `university`, `work`, `casual`, `dinner`, `formal`, `outdoor`. Les dates sont ISO `YYYY-MM-DD`, les identifiants uniques ; les noms de vêtements ne servent pas d'identifiants. La météo manuelle est facultative. Les états de job sont `queued`, `running`, `completed`, `needs_input`, `failed` ; le statut du résultat distingue `optimal`, `feasible`, `infeasible`, `unknown`.

Les deux routes internes de contexte/planification exigent `X-DressMe-Token`. Leur secret est injecté dans n8n via l'environnement, jamais dans l'export. Les demandes interrompues par un redémarrage restent visibles comme échouées ; les plans terminés survivent. Le watchdog marque les demandes bloquées après 25 minutes.

## Architecture et contribution scientifique

```mermaid
flowchart LR
  UI[React Planner] --> API[FastAPI / jobs]
  API --> DB[(PostgreSQL)]
  API --> N[n8n webhook]
  N --> C[Agent Contexte]
  C --> M[Outil météo]
  C --> R[RAG E5 / Qdrant]
  C --> P[Agent Planification]
  P --> V[Photos / CLIP]
  P --> E[Classement / CP-SAT]
  C -. modèle partagé .-> O[Ollama Qwen2.5 3B]
  P -. modèle partagé .-> O
  P --> DB
```

n8n orchestre réellement deux agents exécutés dans FastAPI ; leurs boucles d'outils bornées sont du Python, pas deux simples prompts présentés comme six agents indépendants. L'agent Contexte choisit sa requête documentaire et appelle `collect_context`. L'agent Planification appelle `rank_outfits`, `schedule_week` ou `optimize_packing` selon le mode. Chaque agent reçoit les résultats de son outil, puis termine avec une explication JSON. Trois étapes maximum et une correction au maximum ; actions non autorisées et citations inconnues sont rejetées. Les décisions, latences, erreurs et versions de prompts sont conservées dans les traces du job.

Le schéma envoyé à Ollama limite également la génération à l'action de l'étape courante et aux identifiants documentaires disponibles. Les réponses sont limitées à 256 tokens, les explications à 400 caractères ; les passages du contexte sont dédupliqués. La comparaison v1/v2 conserve volontairement l'énumération complète des actions pour mesurer l'effet du prompt ; les garde-fous de génération s'ajoutent dans le workflow réel.

Le score utilise 35 % occasion, 30 % météo, 20 % préférences et 15 % CLIP. L'occasion est actuellement un critère binaire fondé sur des usages annotés ; les plages thermiques et poids sont des heuristiques de démonstration. Si CLIP est absent, son score vaut `null` et les autres poids sont renormalisés sur 85 %. Le LLM ne choisit pas les scores ni le nombre de pièces. Les solutions CP-SAT sont étiquetées selon le statut réel du solveur ; une expiration sans solution reste `unknown`.

Les deux interfaces `WardrobeProvider` et `OutfitProvider` permettent de remplacer les fixtures par BO1/BO2. Le groupe pourra intégrer BO6 à son orchestrateur global après stabilisation des contrats. Les photos existantes sont des illustrations non vérifiées, parfois des scènes ; CLIP utilise leur contenu réel, mais cela limite la pertinence des scores. Aucun entraînement ni fine-tuning n'est revendiqué.

## RAG, prompts et mesures
La checklist de valise est sauvegardée côté serveur, dans `packed_item_ids` du job. `PUT /api/planner/jobs/{id}/packing/items/{item_id}` avec `{ "packed": true }` ou `{ "packed": false }` ne modifie que l'état de préparation d'une pièce appartenant à la valise. Les anciennes coches locales ne sont pas importées automatiquement. Voir le chapitre 16 du guide pour tester.


20 fiches originales en français : `data/knowledge/planner_cards.json`. Leur provenance et leur statut de relecture sont conservés. Le groupe doit les relire avant de les présenter comme validées. E5 multilingual-small produit des vecteurs normalisés de 384 dimensions, avec `query:` / `passage:`. Comparaison de fenêtres 250/40 et paragraphes de 250 tokens maximum sans chevauchement. Les collections Qdrant sont distinctes. CLIP produit des vecteurs de 512 dimensions dans un cache séparé ; aucune comparaison entre espaces E5 et CLIP.

```powershell
.venv\Scripts\python.exe -m pytest -q
cd frontend
npm.cmd run typecheck
npm.cmd run build
cd ..
.venv\Scripts\python.exe -m scripts.evaluate_rag
.venv\Scripts\python.exe -m scripts.evaluate_ranking
.venv\Scripts\python.exe -m scripts.evaluate_agents
.venv\Scripts\python.exe -m scripts.smoke_e2e --require-ai
.venv\Scripts\python.exe -m scripts.smoke_e2e --catalog-id products --require-ai --output artifacts/e2e_products.json
```

Les rapports JSON sont écrits dans `artifacts/` et enregistrent les mesures réellement effectuées. Une panne produit un rapport échoué, pas des scores fictifs. RAG : Recall@5 sur 20 requêtes annotées. Classement : dix scénarios avec/sans CLIP. Agents : validité des actions et latence, comparaison v1/v2. Les jeux de pertinence sont petits, synthétiques et à relire ; aucune amélioration générale n'est présumée.

La bibliothèque séparée `prompts/README.md` décrit les rôles, techniques et erreurs à examiner. `docs/suivi-15-octobre.md` contient le déroulé du suivi. Le rapport final de huit pages et la répartition des interventions concernent l'ensemble du groupe.

## Configuration et dépannage

- PostgreSQL utilise maintenant `127.0.0.1:15432` (`POSTGRES_PORT` et port de `DATABASE_URL` dans `.env`). Après redémarrage Windows, l’ancien port 55432 se trouvait dans une plage réservée et empêchait Docker de démarrer ce conteneur. Le changement conserve le volume `dressme_postgres_data` et les plans existants. Si un autre port devient nécessaire, vérifier sa disponibilité, modifier les deux valeurs ensemble puis lancer `docker compose up -d --no-deps postgres` ; ne pas supprimer le volume.

- `.env.example` ne contient plus la clé Qdrant cloud présente dans la version initiale. Si cette ancienne clé était active, son propriétaire doit la révoquer ; son retrait du fichier ne l'efface pas de l'historique Git.
- Modèle absent : `docker compose exec -T ollama ollama pull qwen2.5:3b`.
- Corpus absent : relancer `python -m scripts.prepare_ai --rag-only` avec le Python de `.venv`.
- Workflow inaccessible : vérifier la publication et le port 5678, puis les exécutions n8n et le journal backend.
- Docker en lecture seule / erreur 500 : problème d'environnement à résoudre avant le lancement complet ; le mode développement reste disponible. Ne pas supprimer les volumes d'autres projets.
- Téléchargement Hugging Face coupé : `python -m scripts.download_hf_weight intfloat/multilingual-e5-small model.safetensors` reprend par plages vérifiées et contrôle le SHA-256 avant d'activer le poids dans le cache officiel.
- Après préparation des modèles, `HF_HUB_OFFLINE=true` et `TRANSFORMERS_OFFLINE=true` dans `.env` évitent les vérifications distantes pendant l'inférence. Les remettre à `false` pour télécharger un modèle absent. La météo reste un appel réseau distinct.
- Photos et poids des modèles sont en cache ignoré par Git. Aucun fichier utilisateur privé n'est envoyé à un fournisseur de LLM ; la météo interroge seulement ville et date, et les modèles/photos publics sont téléchargés au premier lancement.
## Résultats de validation locale

La [recherche de datasets et les tests sur de vraies photos](docs/datasets-et-tests.md) couvrent Fashion Product Images, Fashionpedia et un premier test du moteur BO6 avec des produits externes.

Les trois parcours ont été exécutés avec l'IA et n8n réels. Voir [les mesures du 10 octobre](docs/validation-10-octobre.md) et [la fiche pour le suivi](docs/suivi-15-octobre.md). Sur le CPU de cette machine, prévoir environ six à sept minutes par demande complète.


# BO1, BO4 and BO6 integration

For independent service startup, ports, separate Python environments, validation and known missing datasets, see [BO1_BO4_BO6_INTEGRATION.md](BO1_BO4_BO6_INTEGRATION.md).

