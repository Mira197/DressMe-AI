# Agent BO4 : disponibilité réelle

Le graphe LangGraph est une boucle `reason -> tools -> reason -> finish`. Un modèle injecté via `bind_tools` et `invoke` décide des appels. Les outils sont liés à la demande validée : leurs arguments sont vides, ils ne peuvent pas remplacer le budget, les possessions ou les identifiants par des valeurs proposées par le LLM. Le nœud final réutilise le moteur de décision BO4 et ignore les recommandations textuelles du modèle.

L'état étend `BO4FarahState` sans modifier le contrat existant. Il conserve la demande, les messages de conversation et de tool calling en mémoire, les résultats, erreurs et étapes d'exécution. Aucun raisonnement privé du modèle n'est demandé. Six appels au maximum par tour, six tours par défaut (paramétrables entre 1 et 20). Les erreurs sont explicites et bornées ; aucune reconnexion automatique ni ingestion. Pas de persistance ni de partage entre utilisateurs.

## Exécution indépendante

LangGraph 1.2.15 et langchain-core 1.6.10 ont été installés avec autorisation dans `bo4_farah_agent_venv`. Cet environnement voit les dépendances scientifiques déjà installées grâce à `--system-site-packages` ; les nouvelles dépendances sont locales, aucune installation globale. Les noms internes standards du venv et des packages sont générés par Python/pip, tous les fichiers applicatifs développés portent le préfixe BO4. Aucun SDK de fournisseur LLM ni clé n'a été choisi. Désactiver toute configuration de tracing extérieure avant d'utiliser des données privées.

Depuis la racine DressMe, démonstration technique synthétique, sans API ni modèle ML :

```powershell
$env:LANGSMITH_TRACING = "false"
$env:LANGCHAIN_TRACING_V2 = "false"
& ai/agents/bo4_farah_smart_shopping/bo4_farah_agent_venv/Scripts/python.exe -B -m ai.agents.bo4_farah_smart_shopping.bo4_farah_run_agent --simulation
```

Demande réelle fournie dans un JSON BO4 (montants en chaînes décimales) :

```powershell
& ai/agents/bo4_farah_smart_shopping/bo4_farah_agent_venv/Scripts/python.exe -B -m ai.agents.bo4_farah_smart_shopping.bo4_farah_run_agent --request ai/agents/bo4_farah_smart_shopping/bo4_farah_request.json
```

Ce fichier n'est pas créé automatiquement. Champs requis : `user_id`, `product.product_id` ; champs optionnels conformes à `ShoppingRequest`. Sans modèle injecté, la commande retourne explicitement `llm_not_configured`, aucun parcours agentique n'est présenté comme une autonomie réelle. L'exemple synthétique ne peut pas recevoir une demande réelle. `--wardrobe` accepte un JSON BO4 dont les clés sont les identifiants utilisateurs et les valeurs des listes conformes à `WardrobeItem`. Les données Polyvore ne constituent jamais une garde-robe utilisateur.

## Injection du modèle et des outils

```python
from ai.agents.bo4_farah_smart_shopping.bo4_farah_agent import BO4FarahAgent

# configured_model doit être fourni par l'application après choix explicite
# du fournisseur, configuration des secrets et autorisation de transport.
agent = BO4FarahAgent(model=configured_model, wardrobe_provider=authorized_provider,
                     encoder=local_encoder, compatibility_engine=evaluated_engine,
                     knowledge_reader=bo4_reader)
result = agent.run(validated_request)
```

Le modèle doit produire des messages compatibles langchain-core avec `tool_calls`. Les données de demande et résultats d'outils lui sont transmis : choisir un modèle local pour une exécution privée, ou autoriser explicitement un transport externe avant injection. Pas d'images ni d'embeddings envoyés au LLM par les outils par défaut. Pas de fournisseur configuré dans les fichiers BO4 existants ; l'autonomie LLM réelle demeure indisponible.

## Outils et limites

- `bo4_farah_wardrobe_tool.py` : données fournies dans la demande ou fournisseur en lecture seule. Interface publique `WardrobeProvider.read(user_id)` pour un futur BO1 autorisé. `None` est inconnu, `[]` connu vide.
- `bo4_farah_budget_tool.py` : moteur Decimal existant ; aucune conversion ni score arbitraire.
- `bo4_farah_redundancy_tool.py` : encodeur injecté, chemins d'images limités à BO4, comparaison des catégories identiques, cosinus brut. `shared_clip_encoder` réutilise l'encodeur partagé uniquement avec `HF_HUB_OFFLINE=1` et `TRANSFORMERS_OFFLINE=1`, cache BO4 configuré avant import. L'incompatibilité actuelle de l'encodeur partagé avec Transformers 5.5.4 n'est pas corrigée ici ; une erreur devient une indisponibilité. Aucun chargement par défaut.
- `bo4_farah_compatibility_tool.py` : réutilise `CompatibilityEngine` et `CompatibilityResult` ; sans moteur évalué : `not_evaluated`, score `null`. Un futur adaptateur Colab doit fournir une référence de méthode évaluée et gérer les métadonnées/versions de son artefact. La baseline FITB n'est pas ce modèle.
- `bo4_farah_knowledge_tool.py` : interface injectable en lecture seule, collection toujours `dressme_bo4_farah_shopping_knowledge`. Aucun client Qdrant créé ni connexion par défaut. Sans lecteur : indisponible. Le lecteur futur doit gérer ses timeouts, valider ses documents et ne proposer aucune opération d'administration.
- `bo4_farah_decision_tool.py` : moteur préliminaire existant, `skip` pour dépassement budgétaire avéré, sinon `insufficient_information`. Aucun `buy` actuellement. Même un score fourni par un futur moteur de compatibilité reste une observation distincte : il faudra une politique de décision évaluée pour l'utiliser dans une décision positive. Aucune confiance inventée.

`bo4_farah_graph.py` gère la boucle et les bornes ; `bo4_farah_agent.py` fournit l'API indépendante ; `bo4_farah_run_agent.py` le CLI. La sortie distingue données utilisateur, observations d'outils, informations manquantes, règles métier, décision, erreurs et limites. Les erreurs exposent leur type, pas les secrets contenus dans les exceptions.

## Tests

```powershell
& ai/agents/bo4_farah_smart_shopping/bo4_farah_agent_venv/Scripts/python.exe -B -m pytest -p no:cacheprovider -o "python_files=bo4_farah_test_*.py" ai/agents/bo4_farah_smart_shopping/tests/ -q
```

Les tests agent exécutent réellement LangGraph avec un faux LLM injectable et des données synthétiques ; connexions réseau bloquées. Aucun entraînement, modèle téléchargé, modification de dataset, Qdrant, Docker ou orchestrateur. Les artefacts Colab pourront être branchés aux interfaces existantes sans modifier les nœuds du graphe, mais leur validation scientifique et la politique décisionnelle restent des étapes distinctes.


## Application service and persistent visual index (integration preparation)

`bo4_farah_application_service.py` provides `BO4ApplicationService`; it wraps the
existing agent and graph, not another orchestrator. `AccessProvider.authenticate`
must verify the hosting application's session/token and return `BO4Principal`.
`authorize_candidate` must check that principal's access to the actual candidate
image (not just its supplied item ID). No production authentication implementation
was found in the inspected shared backend. TestAccess in tests is simulated and
must never be used as an application's authentication mechanism.

Application lifecycle wiring (trusted adapters supplied by the application):

```python
from ai.agents.bo4_farah_smart_shopping.bo4_farah_application_service import BO4ApplicationService
from ai.agents.bo4_farah_smart_shopping.bo4_farah_wardrobe_tool import LocalWardrobeProvider

service = BO4ApplicationService.persistent(
    access=trusted_access_adapter,
    wardrobe=LocalWardrobeProvider(private_bo4_wardrobe_json),
    load_trained=True,
)
# session_context comes from verified application middleware, never the LLM.
service.sync_wardrobe(session_context)  # explicit initial sync or wardrobe update
result = service.analyze(session_context, shopping_request)  # local tools by default
# Application shutdown/lifespan:
service.close()
```

The existing JSON wardrobe schema is a mapping of verified subject IDs to arrays
of `WardrobeItem` records. Store only authorized real items and durable BO4-local
image paths. Keep that private JSON in an ignored directory, not in source control.
The provider is read-only; its session-to-owner mapping is the application's job.
The request user ID must match the verified subject. Foreign wardrobe/context IDs
are refused; canonical snapshot fields replace request-supplied fields.

Default database path, relative to BO4:
`bo4_farah_storage/.cache/bo4_farah_qdrant_visual/`.
The existing Git `.cache/` exclusion covers this private storage; no shared Git
configuration was edited. Despite its directory name it is persistent: do not
remove it during cache cleanup. No image bytes are stored in Qdrant. Source image
files and the wardrobe JSON must remain available across restarts. Sync updates
stable owner/item IDs and never deletes a collection. Removed wardrobe IDs are
excluded by the agent's authoritative snapshot even if old vectors remain.

Only one process may own a local Qdrant directory. Close it before restart and do
not disable its lock. For multiple application workers, inject an authorized
Qdrant server client via `BO4VisualIndex` instead. No server is started here.
Do not create one local service per HTTP request: keep it in application lifespan.
The service serializes operations on its client/encoder/model using a lock.

`analyze` returns the internal BO4 agent result, including tool evidence. Adapt it
to the application's existing response contract; do not forward local paths or
full internal records to a public frontend. The shared application and existing
unauthenticated BO4 HTTP routes have NOT been rewired automatically.

Local mode uses the existing technical `LocalToolDriver`, explicitly labeled as
such in `application_context`, not an autonomous real LLM. For intentional Groq
execution, both `BO4_FARAH_ALLOW_GROQ_API=1` and
`analyze(..., provider='groq', cloud_consent=True)` are required. The existing
private configuration loader is reused only in that explicit branch. Never pass
credentials through the request or frontend. No real Groq call was run here.

Offline persistent integration test (real CLIP/ranker; simulated access provider,
local tool driver, Polyvore reference images never claimed as personal clothes):

```powershell
$env:BO4_FARAH_RUN_PERSISTENT_INTEGRATION="1"
& ai/agents/bo4_farah_smart_shopping/bo4_farah_agent_venv/Scripts/python.exe -B -m pytest -p no:cacheprovider ai/agents/bo4_farah_smart_shopping/tests/bo4_farah_test_application_service.py -q -s
```

No compatibility logit or retrieval cosine becomes a purchase probability. The
existing budget/decision policy and missing-model behavior remain authoritative.


## Immediate local demonstration (no authentication, 2026-10-28)

The explicit launcher below reuses the current API, LangGraph, CLIP, trained
Type-Aware engine and frontend contract. No frontend/shared source was edited.
It is a SINGLE local demonstration profile, NOT authenticated multi-user hosting.
It must remain on 127.0.0.1. Its separate persistent index lives at
`bo4_farah_storage/.cache/bo4_farah_demo_qdrant/`, using only the BO4 visual
collection. Never expose this anonymous demo to a network or use it to infer
verified ownership. The application service/auth adapters remain available and
unchanged for a future authenticated deployment.

From the repository root, backend terminal:
```powershell
& .\ai\agents\bo4_farah_smart_shopping\bo4_farah_agent_venv\Scripts\python.exe -B -m ai.agents.bo4_farah_smart_shopping.bo4_farah_run_demo
```
The launcher refuses occupied port 8764 instead of killing a process. Stop only
an identified previous BO4 API before launching it. Groq defaults to disabled; explicit BO4_FARAH_ALLOW_GROQ_API=1 is preserved;
CLIP and Type-Aware inference are offline and real. LocalToolDriver chooses tool
calls deterministically through the existing graph; it is not a real cloud LLM.
No model prediction or business decision is mocked by this driver.

Frontend terminal, only when Vite is not already running:
```powershell
Set-Location frontend
npm run dev -- --host 127.0.0.1 --port 8443 --strictPort
```
Open http://127.0.0.1:8443/shopping and API docs at
http://127.0.0.1:8764/docs. Existing Vite dependencies must already be installed;
no package installation or config edits are required here.

1. Import your actual candidate photo. Check/correct its detected category only
   if needed. Enter price 110 and budget 180 TND: remaining amount must be 70.
2. Open Ma garde-robe and add real photos you voluntarily provide. Analyze: the
   API indexes their actual CLIP vectors and returns same-category similarities.
   Similarity is not verified identity or a commercial duplicate label. Old
   indexed upload IDs outside the current snapshot are filtered before Top-K.
3. For a relative Type-Aware comparison, provide another item in the candidate's
   category plus context garments with known categories. Choose Tester ma propre
   tenue, select that context (not the candidate or its alternatives), and analyze.
   Alternatively inspect an automatic proposal and test it. The backend now
   forwards the wardrobe into this endpoint instead of discarding alternatives.
   Without a valid substitution context the result remains explicitly unevaluated.
4. In API responses inspect tool_calls, redundancy.source (owner-scoped visual
   index), compatibility.relative_ranking and output_semantics. Global compatibility
   remains unvalidated. The normal frontend keeps its existing concise summaries.
5. Change price to 220 and budget to 150: overrun 70 TND, formal skip, presentation
   verdict SKIP. Otherwise the current abstention is presented as REVIEW through
   shopping_verdict; legacy decision.recommendation remains unchanged for React.
   BUY is RESERVED for a supported business-policy result. Current preliminary
   policy never issues buy; no threshold or positive recommendation was invented.

Model/vision API integration test:
```powershell
$env:BO4_FARAH_RUN_DEMO_INTEGRATION="1"
& .\ai\agents\bo4_farah_smart_shopping\bo4_farah_agent_venv\Scripts\python.exe -B -m pytest -p no:cacheprovider ai/agents/bo4_farah_smart_shopping/tests/bo4_farah_test_demo_api.py -q -s
```
Evidence: evaluation/bo4_farah_local_demo_results.json (8 real Polyvore reference
images, not personal possessions); evaluation/bo4_farah_demo_browser_results.json
(two existing user-provided blazers, real browser budget/retrieval tests), with
bo4_farah_demo_review_browser.png and bo4_farah_demo_skip_browser.png screenshots.

Experimental metrics have been organized under bo4_farah_experiments/bo4_farah_abo
and bo4_farah_experiments/bo4_farah_fashioniq. They are evaluation artifacts only,
not inference models. The ABO retrieval-results CSV was not found; no replacement
was generated. The expanded source manifest was left untouched in Downloads.


## Purchase policy v2 and local recovery (2026-10-28)

The same LangGraph graph executes local tools if Groq is disabled, consent is absent,
client configuration fails, or a provider request fails. The response retains
`provider_warning` (the sanitized code); ML tool unavailability is not substituted
with scores. No automatic Groq retry occurs during recovery.

`bo4_purchase_v2` has no cosine/logit threshold. A known budget overrun vetoes purchase.
Explicit user-confirmed concerning overlap with a nonempty wardrobe and a reason
also yields SKIP. BUY requires an affordable known budget, an available wardrobe,
an explicit outfit context, a stated added-value reason, user acceptance of the
outfit, and explicit absence of concerning overlap. Exact-image evidence prevents
BUY pending clarification. All other cases REVIEW. These are declared human
assessments, NOT predictions of style, product identity or purchase success.
The Type-Aware model still provides separate raw Polyvore ranking evidence.

In /docs, POST /bo4/images with real image bytes or reuse opaque IDs from your
current /shopping request. POST /bo4/analyze with the same candidate/wardrobe/context
and decimal strings price/budget, provider local. To supply explicit evidence add:

```json
"purchase_assessment": {
  "source": "user_confirmed",
  "added_value_reason": "Your actual reason for this particular purchase",
  "outfit_acceptable": true,
  "concerning_overlap": false
}
```

Never copy a test justification as actual evidence. Without these declarations
REVIEW is expected. With price 220/budget 150, SKIP overrides positive declarations.
Concerning overlap requires `concerning_overlap: true` and `overlap_reason`.
Inspect `shopping_verdict`, `decision_criteria`, `decision_rules`,
`decision_explanation`, `provider_warning` and `wardrobe_comparison`.
`wardrobe_comparison.items` contains actual retrieved IDs, image URLs and raw scores.
Empty, unavailable, no comparable results and ranked comparisons are distinct.
No calibrated threshold establishes 'no notable resemblance'.

### Frontend patch requiring approval (NOT applied)

`frontend/src/services/bo4_farah_shopping_api.ts`: in analyze response validation,
replace `["skip", "insufficient_information"]` with
`["buy", "skip", "insufficient_information"]`. Extend AnalyzeRequest with optional
purchase_assessment matching the schema above and Analysis with decision_criteria,
decision_rules, decision_explanation, provider_warning, shopping_verdict and
wardrobe_comparison. Do not populate human confirmations automatically.

`frontend/src/components/bo4_farah_AnalysisPanel.tsx`: replace the two-branch verdict
text with explicit buy/skip/review labels and display decision_explanation, rather
than assuming every SKIP is caused by budget. Render wardrobe_comparison.items as
image cards in the wardrobe section; image_url is API-relative and must use the
configured API origin. Expose provider_warning in understandable French and retain
local analysis results. The Groq-availability precheck in the BO4 page must allow
an explicitly indicated local fallback instead of blocking the whole request.
Add user evidence controls only after approval; BUY cannot be enabled honestly by
silently generating their values.

Until that patch is approved, /shopping supports existing local REVIEW/SKIP flows;
use /docs to test the complete v2 decision contract. No shared/frontend file was
modified for this backend-only delivery.


## Verified autonomous browser execution (2026-10-28)

From the project root, with no other API on 8764:

```powershell
$env:BO4_FARAH_ALLOW_GROQ_API="1"
& .\ai\agents\bo4_farah_smart_shopping\bo4_farah_agent_venv\Scripts\python.exe -B -m ai.agents.bo4_farah_smart_shopping.bo4_farah_run_demo
```

The launcher respects that explicit flag; leaving it unset defaults to local-only.
Open http://127.0.0.1:8443/shopping, enable the existing autonomous-agent checkbox,
then click Analyze. Neither startup nor checking the box alone calls Groq.
`/bo4/readiness` must show server_enabled=true and configuration_valid=true.
Network response `/bo4/analyze` exposes agent_execution with request-local provider
attempts/successful_calls, iterations and decision_source. A valid structured final
LLM verdict yields decision_source=llm_agent; missing/malformed final verdict or an
iteration limit is explicitly reported through provider_warning, never mislabeled
as a successful autonomous decision. The graph permits 10 Groq turns, allowing
sequential tools plus a final synthesis. Local routing remains bounded at 6.

An explicitly authorized real Edge browser analysis used two existing blazer photos,
price 110/budget 180. It received HTTP 200, 5 successful Groq calls, 4 executed tools
(wardrobe, budget, redundancy, compatibility), final REVIEW from the LLM, no fallback.
No complete outfit was supplied: compatibility was honestly not_evaluated.
Actual Qdrant cosine: 0.9675510482344749; budget remaining: 70 TND.
Evidence: evaluation/bo4_farah_groq_browser_results.json and bo4_farah_groq_browser.png.
The test script tests/bo4_farah_groq_browser.py makes real provider calls; run it ONLY
with explicit authorization. It is deliberately not collected by pytest.
