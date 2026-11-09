# Smart Shopping : page existante et API BO4

## Automatic wardrobe proposals and optional manual outfit

BO4 remains independent from BO1. The existing wardrobe tool now uses every item
in the authorized BO4 snapshot to produce proposals; it never filters that set
by outfit_context. Images are decoded and hashed; candidate and duplicate photos
are excluded. Up to 64 structural candidates are generated across the 12-item BO4 snapshot, then three distinct
compositions selected for garment coverage. This fallback is not compatibility
ranking. Real category/color descriptions and the user's declared occasion are
shown without claiming that an image proves an occasion or fashion style.

The default UI mode is agent proposals, with no garment checkboxes required.
"Tester ma propre tenue" is optional and separate. Selecting an agent proposal
opens that manual path. Manual selections do not change automatic suggestions.
The browser audit verified three real-photo cards before any selection, then
selected and replaced an explicit test composition. Polyvore fixtures used in
this audit remain explicitly labelled development fixtures, not personal clothes.

The existing CompatibilityEngine can be injected once evaluated artifacts exist.
The same adapter evaluates each automatic proposal and the manual outfit. Only
consistent evaluated results with a common method_reference are used for ranking;
errors or missing methods fall back to unscored proposals. No trained compatibility
artifact is configured now. No Groq call, training, new BO1 access or dataset write.

---

## Automatic visual attributes - latest update

Color, pattern, silhouette and length now have automatic local detection via the
existing offline CLIP checkpoint. Category-conditioned closed-vocabulary text
ranking selects one value per supported attribute. No installation or download.
It is an estimate, not a calibrated attribute classifier or a physical measurement;
foreground is not segmented. Shoes/bags do not receive clothing cut/length labels.
Unsupported categories have no fabricated attribute output. User corrections remain
optional and override detection. Images and attributes remain local; Groq is not called.

The identify endpoint returns detected_attributes. Analyze independently resolves
these attributes server-side with a bounded hash/category cache. Assessment v2
records automatic_visual_estimate separately from user_confirmed evidence. No
confirmed labels are silently assigned to automatic predictions.

Comparison now gives actual price savings, remaining budget, image-match evidence,
specific detected differences and bounded outfit counts. A budget preference can
select the cheaper budget-feasible option; a hard budget exclusion takes precedence.
The color-novelty preference selects a new detected color against an already
represented color. These are explicit criterion-specific preferences, never a global
BUY verdict, calibrated score or modification of the Decision Engine.

Real local inference on the two existing black blazer photos returned:
1. noir / uni / droite / moyenne
2. noir / uni / droite / courte
These are model outputs, not cut/length ground truth. The browser regression was
rerun without manually entering candidate or owned color; noir was detected,
passed to the assessment and displayed. All 22 browser records completed (the
same 3 style-label scenarios remain partial/unverified). Zero Groq calls; source
hashes unchanged. TypeScript and Vite passed. Attribute unit tests use explicit
synthetic feature tensors and API detector injection.

---


## Purchase enrichment v1 - latest validation, 17 October 2026

The existing graph and six tools are preserved. POST /bo4/analyze now adds
`purchase_assessment`; POST /bo4/compare reuses the same analysis function twice,
requires local mode, identical wardrobe/budget, and never manufactures a winner.
No training, package installation, model download, retailer fetch or Groq call.

- **Added value:** closed user-confirmed color/pattern/cut/length fields. Compare
  only within a comparable category. Incomplete fields remain unknown. Same-photo
  conflicting declarations are flagged. SHA identity is image identity only.
- **Outfit ideas:** category-coverage templates (dress + footwear, or top + bottom
  + footwear, plus candidate). These are shopping exploration, not BO2 styling or
  evaluated compatibility rules. Unknown candidate category produces no ideas.
  Exclude self/duplicate image hashes, deterministic order, maximum six distinct
  compositions. The displayed count is a bounded set of ideas, not versatility
  accuracy or total possible looks. Real photos, selection/replacement by another
  composition, and device-local saving are functional; uploads remain temporary.
- **Two purchases:** identical budget/wardrobe and methods, exact Decimal monetary
  difference. Hard-budget exclusions are stated; priorities change the next action,
  not numerical weights. No overall score, winner or unsupported BUY. Both unknown
  prices and empty wardrobes are supported. Changes to A/B invalidate comparison.
- **Privacy:** no developer toggle or diagnostic HTML remains. Set
  `$env:BO4_FARAH_DEBUG='1'` before launching API for allowlisted terminal counts,
  decision enums and bounded numeric cosines; default off. No requests, messages,
  paths, identifiers, image bytes, embeddings or credentials are logged there.
  API observations remain available for internal tests. Groq projections unchanged.

### Executed evidence

383 Python tests passed, one opt-in test skipped. TypeScript, both frontend
contract suites and Vite build passed. Existing browser matrix: 26 records,
including all five real Polyvore examples, stale URL/response isolation, upload
and network recovery, wishlist and duplicate-click handling. New browser matrix:
22 records covering actual outfit cards, comparison, missing data and 390px layout.
Not every scientific scenario passed: see the **43-row** machine-readable matrix
`evaluation/bo4_farah_purchase_acceptance_results.json`, which explicitly marks
unverified/partial/unit-only cases. Local profiles and generated uploads retained.

The richer outfit browser fixture deliberately uses real Polyvore images as a
labelled development snapshot; these are NOT user possessions. The application
never inserts dataset clothes into a personal wardrobe automatically. Two real
user-authorized black blazer photos are used for purchase comparisons. No verified
beige blazer/cut/formality labels are available; those visual claims remain blocked.

Real offline CLIP: 512 dimensions, norm 0.9999999999999999-1.0. Black-blazer pair:
0.9675510689625464; identical image: 1.0. On the existing 41-image exploratory set,
100 same-category pairs span 0.55498-0.94239, and 720 cross-category pairs span
0.48984-0.86965. Their overlap prevents a duplicate/compatibility interpretation.
Mean pairwise context and cosine-to-mean give equivalent rankings for fixed unit
context vectors; switching between them is not a validated improvement. No score
rescaling, thresholds or representative accuracy claims. Actual source ranks for
the five FITB demonstrations remain 1,1,2,3,1, not an independent benchmark metric.

Screenshots (local, private): `evaluation/bo4_farah_purchase_ideas_desktop.png`,
`bo4_farah_purchase_comparison_desktop.png`, `bo4_farah_purchase_mobile.png`.
Rendering was checked with Edge DOM/image/geometry assertions. No JavaScript
exception was recorded. One favicon request returned a network error; that shared
resource was left unchanged under the strict BO4 boundary. Private screenshots
were not transmitted to a remote visual model for aesthetic inspection.

### Run locally (PowerShell, repository root)

```powershell
& ai/agents/bo4_farah_smart_shopping/bo4_farah_agent_venv/Scripts/python.exe -B -m uvicorn ai.agents.bo4_farah_smart_shopping.bo4_farah_api:app --host 127.0.0.1 --port 8764 --no-access-log
# Existing frontend service: http://127.0.0.1:8443/shopping
# If absent, from frontend/: npm run dev -- --host 127.0.0.1 --port 8443
```

Keep the explicit server Groq flag and per-request consent for manual cloud tests;
none is enabled automatically by the new comparison. Unit tests never call Groq.
Real browser audit command: venv Python `-B -m
ai.agents.bo4_farah_smart_shopping.tests.bo4_farah_purchase_browser`.

### Separate cleanup proposal - no cleanup performed

Essential: API/contracts, existing agent/graph/six tools, vision adapter, scoring,
real-data adapters, BO4 React page/services/components. Tests/evaluation and the
16 existing documents are separate support material. Browser profiles, generated
build assets, __pycache__, temporary upload copies and model cache are generated,
not application source. Keep secrets, user photos, browser profiles, virtualenv,
605 MB weights and 139 MB Parquet out of commits. Private env is Git-ignored;
new browser profiles currently appear untracked, so never stage the full BO4 tree.
Do not delete uploads, source data, virtualenv or model cache. No module is proven
unused: CLI/tests and lazy imports mean a textual import search alone is not
proof. Any future removal requires an explicit reference/call-site audit and user
approval. No files were consolidated, renamed or deleted during this phase.

---


## Intégrité du produit et parcours shopping — validation du 17 octobre 2026

Dernier correctif fonctionnel, après les validations historiques ci-dessous.
Le défaut a été reproduit dans Edge avec une vraie photo du blazer noir et un
lien Kiabi **de test**, sans visiter la boutique : la photo et le prix 150 TND
restaient affichés. Le même scénario corrigé retire photo et prix immédiatement.

| Problème confirmé | Cause | Correction vérifiée |
|---|---|---|
| Nouveau lien associé à l'ancienne photo | URL/photo/prix/classification dans des états indépendants | Un seul état produit typé, révisions et epochs d'image ; tout changement d'URL retire l'ancien candidat |
| Prix et suggestion hérités au remplacement | Seule une partie des champs était réinitialisée | Nouveau fichier = nouveau brouillon, ancien prix/titre/catégorie/confirmation réinitialisés |
| Réponses asynchrones périmées possibles | Pas de garde de révision sur la réponse finale | Réponses de classification et d'analyse rejetées si le candidat ou le formulaire ont changé |
| Un lien saisi pouvait sembler importé | Pas de confirmation photo/lien explicite | Lien toujours non importé ; réutilisation ancienne photo seulement volontaire et confirmation ensuite obligatoire |
| API acceptait URL + ancien upload sans association déclarée | Aucun contrôle de confirmation de lien | HTTP 409 `product_link_unconfirmed` ; lien invalide 422 ; provenance manuelle et empreinte image renvoyées |
| Nom automatique « manteau » pris pour une identité | Suggestion affichée comme titre principal | Titre facultatif fourni par l'utilisateur ; proposition visuelle secondaire à vérifier |
| Sélection de tenue héritée d'un ancien candidat | Sélection non réinitialisée au remplacement | Aucune présélection lors d'ajout ; remise à zéro au changement de candidat ; boutons explicites « Essayer avec cette tenue » |
| Résultat disproportionné | Plusieurs comparaisons ouvertes et textes répétitifs | Résumé court ; comparaison principale accessible à la demande, autres photos repliées ; diagnostics dans l'espace développeur |

Le budget est une information utilisateur indépendante du produit ; il reste
disponible au changement d'article. Le prix, le titre, la photo et la catégorie
du produit précédent ne restent jamais associés silencieusement au nouveau lien.
« Annuler ce lien » et « Réutiliser volontairement ma photo précédente » sont des
actions explicites ; elles invalident l'ancienne analyse et nécessitent une
nouvelle confirmation. La confirmation reste une déclaration utilisateur,
**jamais une vérification marchande**. Aucun téléchargement de lien n'existe.

Les catégories HTTP sont maintenant la même liste fermée que les choix React.
La provenance distingue la catégorie suggérée et celle confirmée, le prix saisi
et un prix marchand vérifié (toujours absent). L'empreinte et la référence de la
photo renvoyées par l'API sont comparées à celles du candidat envoyé. La politique
de décision, les six outils et le graphe existants restent conservés.

### Résultats réellement exécutés

- **361 tests Python réussis, 1 ignoré** (intégration réelle opt-in) ; tests ASGI
  d'API, contrats frontend et reducer d'intégrité produit réussis.
- TypeScript et build Vite réussis ; aucun changement de dépendance/configuration
  partagée. L'outDir BO4 n'est pas vidé : anciens artefacts conservés.
- Edge : 25 scénarios demandés + un scénario supplémentaire de réponse d'analyse
  tardive. Tous les chemins fonctionnels vérifiables passent ; scénario 11
  **partiel** faute de vraie paire noir/beige annotée ; scénario 12 validé par
  l'évaluation API réelle isolée blazer/chaussure, pas par une fausse garde-robe
  Polyvore personnelle. Les autres scénarios sont vérifiés dans le navigateur.
- Les réponses tardives A puis B utilisent les vraies réponses de classification
  locale, volontairement retardées et libérées dans l'ordre inverse. Une vraie
  réponse d'analyse ancienne a aussi été retenue puis libérée après changement
  d'URL ; elle ne réapparaît pas dans l'interface.
- Prix modifié et budget modifié : résultats retirés ; remplacement de photo :
  prix et confirmation remis à zéro ; bouton d'analyse protégé contre les clics
  répétés. Les erreurs d'upload et de connexion sont injectées dans Edge, puis
  suivies d'une vraie reprise locale réussie.
- Deux photos personnelles réelles de blazers, images identiques, garde-robe
  vide et multiple, tenue explicitement sélectionnée puis retirée : testées.
  220/150 TND : dépassement 70 et skip ; 110/180 : reste 70 sans buy.
- Les cinq cas Polyvore chargent 8/10/8/8/7 images et produisent les classements
  locaux. Aucun mélange avec les possessions ou des offres commerciales.
- Wishlist : vraie référence courante écrite dans le stockage local du navigateur
  et retrouvée après rechargement. Les photos restent temporaires ; il ne s'agit
  pas d'un catalogue marchand persistant.
- Rendu mesuré à 1440 px : produit 609 × 748 px, résultat 457 × 711 px. À 390 px :
  pas de débordement horizontal. La comparaison côte à côte a été ouverte et les
  dimensions visibles des deux vraies images vérifiées.
- Zéro appel Groq réel, zéro requête marchande. Tests unitaires avec faux client ;
  navigateur avec garde bloquant tout POST Groq et indisponibilité simulée au cas
  22. Cette garde ne modifie pas l'application. L'autorisation serveur initiale
  est restaurée pour les tests manuels, avec consentement explicite toujours requis.

Preuves reproductibles :

```text
evaluation/bo4_farah_product_integrity_results.json   # attendu/réel/statut par scénario
evaluation/bo4_farah_quality_results.json            # mesures CLIP réellement recalculées
evaluation/bo4_farah_product_integrity_before.png
evaluation/bo4_farah_product_integrity_after.png
evaluation/bo4_farah_shopping_integrity_desktop.png
evaluation/bo4_farah_shopping_integrity_mobile.png
evaluation/bo4_farah_product_comparison.png
evaluation/bo4_farah_polyvore_integrity.png
```

Les 41 images donnent toujours des plages de cosinus qui se recouvrent largement :
100 paires de même catégorie 0,554983–0,942393 ; 720 paires intercatégories
0,489843–0,869651. Les deux blazers donnent 0,967551 et la même image 1,0.
Rangs sources des cinq exemples : 1/1/2/3/1. Aucun de ces nombres n'est une
probabilité, une accuracy indépendante ou une preuve de redondance commerciale.
Pas de vérité terrain fiable noir/beige, formel/sportswear, coupe ou matière :
ne pas présenter ces capacités comme résolues. Les labels exacts « manteau » et
« veste » proposés par le modèle restent approximatifs pour les blazers.

### Fichiers de cette intervention

```text
frontend/src/pages/bo4_farah_ShoppingPage.tsx
frontend/src/pages/bo4_farah_ShoppingPage.css
frontend/src/components/bo4_farah_AnalysisPanel.tsx
frontend/src/components/bo4_farah_PolyvoreExplorer.tsx
frontend/src/services/bo4_farah_shopping_api.ts
frontend/src/services/bo4_farah_product_state.ts                      # nouveau
ai/agents/bo4_farah_smart_shopping/bo4_farah_api.py
ai/agents/bo4_farah_smart_shopping/bo4_farah_api_schemas.py
ai/agents/bo4_farah_smart_shopping/bo4_farah_advice.py
ai/agents/bo4_farah_smart_shopping/scoring/bo4_farah_clip_context_baseline.py
ai/agents/bo4_farah_smart_shopping/tests/bo4_farah_test_api.py
ai/agents/bo4_farah_smart_shopping/tests/bo4_farah_test_clip_context_baseline.py
ai/agents/bo4_farah_smart_shopping/tests/bo4_farah_frontend_contract_tests.cjs
ai/agents/bo4_farah_smart_shopping/tests/bo4_farah_product_state_tests.cjs # nouveau
ai/agents/bo4_farah_smart_shopping/tests/bo4_farah_product_browser.py    # nouveau
ai/agents/bo4_farah_smart_shopping/tests/bo4_farah_frontend_smoke.py     # délègue au test maintenu
ai/agents/bo4_farah_smart_shopping/bo4_farah_docs/bo4_farah_FRONTEND_API_GUIDE.md
```

S'ajoutent les résultats/captures ci-dessus et les sorties générées du build.
Les profils Edge de test sont conservés sous `bo4_farah_browser_integrity_*` :
données locales privées, à ne pas committer. Aucun nettoyage automatique des
fichiers préexistants, renommage, déplacement de données, commit ou push.
`App.tsx` était déjà modifié avant cette intervention et n'a pas été touché.

Commandes depuis la racine, après démarrage des serveurs localhost existants :

```powershell
$python = '.\ai\agents\bo4_farah_smart_shopping\bo4_farah_agent_venv\Scripts\python.exe'
node ai/agents/bo4_farah_smart_shopping/tests/bo4_farah_product_state_tests.cjs
node ai/agents/bo4_farah_smart_shopping/tests/bo4_farah_frontend_contract_tests.cjs
& $python -B -m ai.agents.bo4_farah_smart_shopping.tests.bo4_farah_frontend_smoke
& $python -B -m pytest -p no:cacheprovider -o 'python_files=bo4_farah_test_*.py' ai/agents/bo4_farah_smart_shopping/tests/ -q
```

## Identification automatique locale des photos

À la sélection d'une photo produit ou d'un vêtement personnel, le mécanisme
d'upload existant est réutilisé, puis `POST /bo4/images/{token}/identify` propose
un type d'article et préremplit sa catégorie. La photo est immédiatement affichée.
Les corrections manuelles ont priorité sur une réponse automatique tardive ;
une réponse correspondant à une ancienne photo ne remplace pas la nouvelle.
Si l'identification échoue, la photo et le sélecteur manuel restent disponibles.

Le CLIP local déjà présent classe la photo parmi 24 descriptions textuelles
fixées, dont une option hors habillement. Il s'agit d'une classification
zero-shot à vocabulaire fermé, pas d'une détection d'objets ou d'un modèle mode
évalué. Aucun entraînement, téléchargement ni envoi d'image à Groq. Aucun
pourcentage de confiance : `confidence=null`. Les vecteurs textuels sont calculés
une fois et conservés en mémoire. La photo est supposée montrer un article principal.

Vérification sur les deux vraies photos de blazers autorisées : les deux catégories
proposées sont `outerwear`. Les types proposés sont respectivement « manteau »
et « veste », et non « blazer » : **le type précis reste approximatif**. Ne pas
présenter ces suggestions comme des identités produits, marques ou labels validés.
Le comportement sur des objets inconnus n'est pas garanti par la simple présence
d'une option hors habillement. Prix, matière et autres attributs ne sont pas inventés.

Régression après cet ajout : **353 tests réussis, 1 ignoré** ; TypeScript et build
Vite réussis. Tests unitaires d'API et de features synthétiques injectées, sans
appel Groq. Le test navigateur attend maintenant la fin de l'identification avant
de soumettre ou de réajouter une image et vérifie le préremplissage des deux photos.

## Audit fonctionnel du 17 octobre 2026

Cette section décrit la dernière validation locale et remplace les descriptions
historiques de score circulaire et de panneau de résultats ci-dessous. Aucun
fichier partagé, autre BO, dataset source ou moteur de décision n'a été modifié
pendant cet audit. `App.tsx` était déjà modifié avant cette intervention.

### Causes et corrections

- Le panneau répétait l'explication complète, affichait les statuts internes et
  donnait au cosinus un poids visuel de score global. Remplacement par « Votre
  avis shopping », trois indicateurs, un conseil court, une comparaison des photos
  côte à côte et des diagnostics fermés par défaut. Aucun seuil de proximité
  ajouté : une catégorie comparable ne prouve pas un doublon.
- Ajout d'une preuve indépendante d'image identique par SHA256. Elle concerne
  seulement les octets des photos, jamais l'identité physique du produit.
- Protection du contexte exploratoire contre un candidat réintroduit sous un
  autre identifiant avec les mêmes octets. Les cinq exemples existants ne
  présentaient pas cette fuite ; il s'agit d'une protection pour les uploads.
- Le parcours technique local exécutait la politique dans la finalisation mais
  n'appelait pas explicitement Decision Tool. Il l'appelle maintenant après les
  mesures. La politique et ses recommandations restent inchangées.
- Navigation Polyvore distincte des contrôles d'achat, propositions sélectionnables,
  erreurs d'images explicites et vérification des cinq cas dans Edge.
- Déduplication des ajouts à la garde-robe par contenu, réutilisation des uploads
  déjà terminés après un échec partiel, protection contre soumissions simultanées,
  retrait du produit indépendant des vêtements et invalidation des anciens résultats.
- JPEG/JFIF, PNG et WEBP : validation réelle Pillow côté serveur, reconnaissance
  JPEG par octets côté upload, aucune inférence d'attribut depuis le nom du fichier.
- Les exceptions de connexion et de traitement Groq ne sont plus classées comme
  une panne distante générique. Le code expurgé et le statut HTTP sont conservés
  pour les diagnostics. Le bouton de continuation locale désactive explicitement
  l'assistant en ligne ; il faut ensuite relancer l'analyse. Aucun fallback cloud
  silencieux et aucune requête Groq dans cette validation.

### Observations visuelles réelles

Modèle local officiel CLIP ViT-B/32, révision
`3d74acf9a28c67741b2f4f2ea7635f0aaf6f0268`, CPU, 512 dimensions ; normes observées
de 0,9999999999999999 à 1. Les images et index contrôlés conservent leurs SHA256.

| Mesure descriptive | Résultat observé |
|---|---|
| Même image | cosinus 1,0 ; identité produit non vérifiée |
| Deux photos de blazers noirs déclarées par l'utilisatrice | 0,9675510689625464 |
| 100 paires parmi 41 images Polyvore, même catégorie observée | minimum 0,554983 ; maximum 0,942393 ; moyenne 0,757092 |
| 720 paires parmi ces images, catégories différentes | minimum 0,489843 ; maximum 0,869651 ; moyenne 0,677419 |
| Rang de la réponse source, cas Polyvore 0 à 4 | 1, 1, 2, 3, 1 |
| Alternative exploratoire maximum des ressemblances individuelles | rangs sources 1, 1, 3, 2, 1 |

Ces distributions descriptives se recouvrent ; elles ne constituent ni une mesure
de précision ni une calibration des doublons. Les catégories sont celles observées
dans les métadonnées, sans regroupement inventé pour l'étude. Les variantes de
style, coupe et matière ne sont pas annotées. Le fond d'image peut contribuer aux
embeddings, mais son effet causal n'a pas été isolé ici.

Pour un contexte fixe d'embeddings unitaires, classer par moyenne des cosinus
individuels ou cosinus à la moyenne donne le même ordre : le facteur lié à la
norme du contexte est commun aux candidats. Cette normalisation peut augmenter
les valeurs affichées, sans prouver une meilleure compatibilité. Le maximum
individuel change certains rangs, sans résolution démontrée du problème.
La réponse source est consultée après les scores, jamais fournie à Groq.

### Matrice de validation

| Scénario | Attendu | Résultat et statut |
|---|---|---|
| 1. Image identique | preuve sur la photo uniquement | Conforme dans API et navigateur, pas d'identité produit revendiquée |
| 2. Deux blazers réels | calcul et comparaison sans classification inventée | Conforme, cosinus 0,967551 ; proximité déclarée par l'utilisatrice, pas de label évalué |
| 3. Produits de même catégorie différents | pas de doublon déduit de la catégorie | Mesures non constantes sur 100 paires ; validation couleur/coupe **partielle**, labels absents |
| 4. Catégories différentes | aucune redondance mesurée | Conforme ; vrai blazer et vraie chaussure comparés dans un test isolé, aucune possession utilisateur attribuée à Polyvore |
| 5. Blazer, jeans et sneakers | contexte complet au style vérifié | **Non vérifié** : combinaison exacte et styles non confirmés localement |
| 6. Formel et sportswear | analyse sans supposer un score inférieur | **Non vérifié** : labels de style fiables absents ; pas de tenue fabriquée |
| 7. 220 TND, budget 150 | dépassement de 70 et skip | Conforme, différence −70 ; API avec vraies images |
| 8. 110 TND, budget 180 | reste 70, sans buy | Conforme dans API et navigateur, décision insuffisante conservée |
| 9. Prix, catégorie, garde-robe absents | demandes ciblées | Conforme : guidage explicite sur les champs manquants, aucun score inventé |
| 10. Polyvore | cinq cas, photos, sélection, classement | Conforme dans Edge : 8/10/8/8/7 photos affichées, 41 images distinctes au total |
| 11. Groq indisponible | parcours local utilisable | Conforme avec client simulé et autorisation serveur simulée ; disponibilité réelle du cloud **non testée** |
| 12. Upload/API en erreur | message lisible et saisies conservées | Conforme : octets invalides refusés 422 ; erreur d'upload simulée dans Edge, aperçu et montants conservés |

La première reproduction navigateur a révélé une ancienne assertion exigeant un
titre exact devenu obsolète. Elle a été corrigée pour vérifier le comportement
actuel. Une première version de la nouvelle preuve SHA utilisait une chaîne au
lieu de Path ; les tests API l'ont détectée et la correction a été retestée.
Le dossier temporaire Windows de l'évaluateur a été remplacé par un dossier BO4
explicitement borné, puis le seul temporaire défaillant a été nettoyé.

### Preuves et commandes

- Suite BO4 : **348 passed, 1 skipped** ; le test réel est ignoré par défaut.
- Intégration CLIP hors ligne activée séparément : **1 passed**.
- Contrats frontend mockés : succès ; TypeScript : succès ; build Vite : succès.
- Edge/CDP : upload/remplacement/retrait, Enter/Espace, même input partagé,
  déduplication, budget, vraies photos de blazers, image identique, cinq cas
  Polyvore, sélection, chargement des images, erreurs, reprise et largeur mobile
  390 px sans débordement horizontal : succès. Aucun appel Groq réel.
- `evaluation/bo4_farah_quality_results.json` contient les scores, variantes,
  empreintes des photos de blazers et la matrice reproductible, sans vecteurs ni
  images brutes. Les captures sont locales dans
  `evaluation/bo4_farah_shopping_after.png` et
  `evaluation/bo4_farah_shopping_mobile_after.png` ; ne pas les publier sans accord.
  Aucune capture « avant » exploitable n'a été conservée : ne pas en inventer.

Depuis la racine du projet, PowerShell :

```powershell
$python = '.\ai\agents\bo4_farah_smart_shopping\bo4_farah_agent_venv\Scripts\python.exe'
& $python -B -m pytest -p no:cacheprovider -o 'python_files=bo4_farah_test_*.py' ai/agents/bo4_farah_smart_shopping/tests/ -q
& $python -B -m ai.agents.bo4_farah_smart_shopping.evaluation.bo4_farah_quality_evaluation
& $python -B -m ai.agents.bo4_farah_smart_shopping.tests.bo4_farah_frontend_smoke
```

Le dernier outil nécessite Edge et les deux serveurs localhost existants. Il
bloque les requêtes HTTPS du navigateur, utilise une panne cloud simulée et ne
supprime que ses uploads synthétiques et son propre profil temporaire. Les
uploads réels préexistants restent intacts. Les nouvelles copies de test réelles
sont soumises au TTL normal du service d'images.

### Inventaire et proposition de nettoyage — aucune suppression automatique

Fichiers applicatifs et de test modifiés pendant cette intervention :

```text
ai/agents/bo4_farah_smart_shopping/
  bo4_farah_advice.py
  bo4_farah_api.py
  bo4_farah_graph.py
  bo4_farah_groq_client.py
  bo4_farah_run_real_data.py
  scoring/bo4_farah_clip_context_baseline.py
  tests/bo4_farah_test_api.py
  tests/bo4_farah_test_clip_context_baseline.py
  tests/bo4_farah_test_groq_integration.py
  tests/bo4_farah_frontend_contract_tests.cjs
  tests/bo4_farah_frontend_smoke.py
frontend/src/
  pages/bo4_farah_ShoppingPage.tsx
  pages/bo4_farah_ShoppingPage.css
  components/bo4_farah_AnalysisPanel.tsx
  components/bo4_farah_PolyvoreExplorer.tsx
  services/bo4_farah_shopping_api.ts
```

Ajouts : `evaluation/bo4_farah_quality_evaluation.py`,
`evaluation/bo4_farah_quality_results.json`,
`evaluation/bo4_farah_shopping_after.png`,
`evaluation/bo4_farah_shopping_mobile_after.png`. Les sorties standard de Vite
ont été régénérées dans le répertoire BO4 de build existant, jamais dans un autre BO.

Déplacements autorisés, même nom de fichier, racine BO4 vers `bo4_farah_docs/` :

```text
bo4_farah_AGENT_GUIDE.md
bo4_farah_ANNOTATION_PROTOCOL.md
bo4_farah_DATASET_PROVENANCE.md
bo4_farah_DATASET_RESEARCH.md
bo4_farah_DATA_PIPELINE.md
bo4_farah_EXPERIMENT_PLAN.md
bo4_farah_FRONTEND_API_GUIDE.md
bo4_farah_GROQ_INTEGRATION_GUIDE.md
bo4_farah_IMAGE_ACQUISITION_PLAN.md
bo4_farah_PARQUET_VALIDATION_REPORT.md
bo4_farah_POLYVORE_AUDIT.md
bo4_farah_README.md
bo4_farah_REAL_DATA_INTEGRATION_PLAN.md
bo4_farah_REAL_DATA_READINESS.md
bo4_farah_SCORING_DESIGN.md
bo4_farah_TAXONOMY.md
```

Tous les SHA256 étaient inchangés au déplacement. Seul ce guide a ensuite été
complété avec l'audit. Aucun lien Markdown relatif cassé n'a été trouvé.

Inventaire initial, tailles décimales arrondies :

| Groupe | Rôle / constat | Proposition |
|---|---|---|
| Agent, graphe, schémas, outils, API, image service, scoring, adaptateurs data/vision | Application essentielle, imports réels | Conserver |
| tests et evaluation | Régression, mesures reproductibles, preuves locales | Conserver le code ; choisir séparément les artefacts publiables |
| 16 Markdown BO4 | Recherche, protocoles et guides | Regroupés dans `bo4_farah_docs/` à la demande explicite ; SHA inchangés au déplacement |
| Cache Hugging Face, 609 Mo | Poids nécessaires à l'inférence hors ligne | Ne pas supprimer pour cet usage, ne pas committer |
| Données, 364 Mo | Parquet 139 Mo, métadonnées 105 Mo, archive ABO 87 Mo et échantillons | Conserver localement, droits et diffusion à vérifier, ne pas ajouter en masse à Git |
| venv BO4, 38 Mo recensés hors paquets système | Environnement isolé existant | Conserver ; ne pas committer |
| Cache pip, 5 Mo ; __pycache__ ; builds frontend | Artefacts régénérables | Suppression éventuelle après accord ; pas de suppression ici |
| Images uploadées, fichier privé env, captures navigateur | Données personnelles/secrets potentiels | Ne jamais committer ni publier ; suppression seulement explicite ou procédure TTL documentée |
| Anciens fichiers hashés du build | Vite conserve les fichiers précédents avec outDir externe | Nettoyage futur du build seulement, jamais du code source |

L'analyse AST des 52 modules Python BO4 ne trouve que deux modules applicatifs
sans import statique entrant : `bo4_farah_run_clip_fitb.py` et
`evaluation/bo4_farah_quality_evaluation.py`. Ce sont des points d'entrée CLI
utilisés : **aucun module n'est donc prouvé inutilisé ou supprimable**. Les
adaptateurs partagés/BO4 et les deux baselines ont des responsabilités distinctes,
ce n'est pas une preuve de duplication supprimable. Les imports dynamiques et
commandes CLI empêchent de conclure à l'inutilité sur ce seul critère.

Le fichier privé env est ignoré par Git, mais le Parquet n'est pas ignoré dans
l'état inspecté. Éviter `git add .` ; proposer des exclusions locales approuvées
avant un futur commit, sans modifier la configuration Git partagée ici.

Limites restantes : pas de modèle entraîné de compatibilité, pas de vérité
terrain de redondance commerciale, pas de seuil validé, pas d'attribution fiable
des différences de couleur/coupe/matière. Pour Colab, il reste à confirmer les
droits, les partitions sans fuite, les labels et le protocole indépendant déjà
documentés. Aucun entraînement, téléchargement, intégration Qdrant, changement
de politique ou appel cloud réel n'a été effectué.

`frontend/src/App.tsx` conserve le shell, la sidebar, les autres pages et le routage manuel `history.pushState`. Seule la fonction Smart Shopping est extraite et son rendu remplacé par `bo4_farah_ShoppingPage`. Les composants UI communs sont passés en lecture seule. `index.css`, `main.tsx`, `vite.config.ts`, `package.json`, les données des autres BO et le backend partagé restent inchangés.

La nouvelle page réutilise les classes `shopping-search`, `shopping-layout`, `product-showcase`, `evaluation`, `score`, `shopping-bottom`, `compatible`, `budget` et les breakpoints existants. Les ajouts CSS sont limités au conteneur `.bo4-shopping`. Aucun produit, prix, possession, compatibilité ou pourcentage fictif initial. Les données apparaissent seulement après saisie ou analyse. Le bouton Try It On ouvre le module partagé existant, explicitement identifié comme démonstration ; la wishlist utilise la persistance locale existante, sans prétendre être un service marchand.

## Démarrage local uniquement

Deux terminaux PowerShell depuis la racine. Le port BO4 8764 était libre au contrôle ; les commandes échouent si un serveur occupe déjà les ports. Les serveurs lancés pour les vérifications sont limités à `127.0.0.1`, Groq désactivé.

API :

```powershell
$env:BO4_FARAH_CORS_ORIGINS="http://127.0.0.1:8443,http://localhost:8443"
$env:BO4_FARAH_ALLOW_GROQ_API="0"
& ai/agents/bo4_farah_smart_shopping/bo4_farah_agent_venv/Scripts/python.exe -B -m uvicorn ai.agents.bo4_farah_smart_shopping.bo4_farah_api:app --host 127.0.0.1 --port 8764 --no-access-log
```

Frontend :

```powershell
$env:HOST="127.0.0.1"
$env:PORT="8443"
$env:VITE_BO4_FARAH_API_URL="http://127.0.0.1:8764"
Set-Location frontend
npm run dev
```

Ouvrir `http://127.0.0.1:8443/shopping`. Le `HOST` explicite neutralise le défaut partagé `0.0.0.0`, sans modifier Vite. Pour un autre ordinateur visitant `http://192.168.12.100:8443/shopping`, localhost désignerait cet autre ordinateur : une écoute sur l'interface réseau et l'URL API adaptée sont nécessaires. Elles n'ont pas été activées. Après autorisation uniquement, configurer l'adresse de cette interface dans `--host` et `HOST`, l'origine frontend exacte dans `BO4_FARAH_CORS_ORIGINS`, et la même adresse API/port dans `VITE_BO4_FARAH_API_URL`. Pas de CORS `*`. Cette API pilote ne possède pas d'authentification multi-utilisateur : ne pas l'exposer publiquement.

FastAPI 0.135.2 et python-multipart 0.0.32 ont été installés avec autorisation exclusivement dans le venv. FastAPI latest introduisait un conflit OpenTelemetry avec les dépendances héritées : la version compatible retenue et OpenTelemetry API 1.41.0 ont résolu ce conflit. Uvicorn était déjà installé ; `pip check` passe. Aucun package frontend installé.

## Analyse personnelle

Choisir une photo de produit et, volontairement, jusqu'à douze photos de possessions. Déclarer les catégories comparables et les montants exacts en TND. Les catégories sont fournies par l'utilisateur, pas prédites. Les montants sont des chaînes décimales ; aucun prix n'est extrait du lien marchand. Lien saisi != lien vérifié ; le connecteur marchand est absent, aucune URL distante n'est téléchargée.

Le mode par défaut exécute les outils locaux dans l'agent existant avec un pilote technique, sans autonomie LLM. CLIP réel est chargé hors ligne depuis le cache BO4, uniquement lorsqu'une comparaison appelle l'encodeur. Cosinus brut avec références personnelles fournies, catégories identiques ; absence de catégorie/comparaison -> statut explicite. La compatibilité entraînée est absente : `not_evaluated`, score null. Le RAG est indisponible. Le moteur de décision existant reste inchangé : dépassement établi -> `skip`, sinon `insufficient_information`.

Groq : la case utilisateur exige un consentement explicite. Le serveur refuse tout appel tant que `BO4_FARAH_ALLOW_GROQ_API` ne vaut pas `1`. Activer ce flag uniquement après autorisation d'appels réels, redémarrer l'API, puis cocher le consentement. La clé reste dans `bo4_farah.env` privé, contrôlé par Git et chargé côté Python. Aucun secret `VITE_`. Les messages minimisés déjà implémentés sont réutilisés : intention, montants, catégorie, effectif de garde-robe, observations expurgées ; ni images, ni embeddings, ni chemins, ni fichiers de dataset. Tracing cloud désactivé. Une erreur fournisseur devient une erreur HTTP explicite ; aucune décision positive fabriquée. Six tours maximum, timeout/retries configurés dans BO4 ; le frontend peut interrompre l'attente sans annuler un calcul déjà commencé côté serveur.

## Dataset Explorer

Les cinq cas proviennent de l'index FITB existant, contrôlé par l'adaptateur réel. Vrais articles visibles, position masquée, quatre candidats et images servies par références opaques. Aucun chemin Windows ou répertoire exposé. Le classement appelle la baseline CLIP existante avec un filtre de question ajouté, sans modifier sa formule. La réponse source est retournée uniquement après analyse locale et reste dans un panneau séparé ; aucune requête Groq dans ce mode. Ces vêtements restent des références de validation, jamais des possessions personnelles ni des offres marchandes. Aucune accuracy généralisable affichée.

## Endpoints

| Route | Contrat |
|---|---|
| `GET /bo4/health` | État API et activation explicite Groq |
| `GET /bo4/tools` | Statuts réels, sans charger de modèle ni appeler Groq |
| `POST /bo4/images` | Corps binaire image, Content-Type JPEG/PNG/WEBP ; pas de multipart spoulé hors BO4 |
| `GET /bo4/images/{id}` | Image contrôlée uniquement ; jamais cache HF, env, index ou chemin arbitraire |
| `DELETE /bo4/images/{id}` | Supprimer un upload, jamais un fichier Polyvore |
| `POST /bo4/analyze` | `candidate.image_id`, catégorie optionnelle, `wardrobe` optionnelle, prix/budget décimaux, TND, provider et consentement |
| `GET /bo4/polyvore/cases` | Cinq cas publics minimisés sans réponse source |
| `POST /bo4/polyvore/cases/{0..4}/fitb` | Classement local CLIP et réponse source séparée |

Validation 422, upload trop grand 413, référence inconnue/expirée 404, intégrité 409, accès cloud/origine refusé 403, fournisseur 502/timeout 504, modèle indisponible 503. OpenAPI local : `/docs`.

## Images et suppression

Uploads <=8 MiB et <=16 millions de pixels, octets réellement vérifiés puis décodés par Pillow, formats et Content-Type concordants, SHA256 contrôlé. Noms aléatoires `bo4_farah_*`, écritures exclusives, quota de stockage 256 MiB, chemins résolus dans BO4. Les noms fournis par le navigateur ne servent jamais de chemins. Aucune extraction ni modification des datasets. Les uploads sont conservés uniquement dans `bo4_farah_image_uploads`, inaccessibles après 24 heures. Le retrait/remplacement depuis la page supprime les uploads correspondants ; quitter la page ne garantit pas leur suppression immédiate. Les références wishlist expirent aussi.

Pour supprimer explicitement les uploads expirés, sans toucher aux datasets :

```powershell
& ai/agents/bo4_farah_smart_shopping/bo4_farah_agent_venv/Scripts/python.exe -B -c "from ai.agents.bo4_farah_smart_shopping.bo4_farah_image_service import ImageStore; from ai.agents.bo4_farah_smart_shopping.data.bo4_farah_dataset_validator import BO4_ROOT; print(ImageStore(BO4_ROOT/'bo4_farah_image_uploads').cleanup_expired())"
```

CORS est une restriction d'origine, pas une authentification. Les identifiants aléatoires d'uploads sont des références privées : ne pas les partager. Aucun log de corps de requête ni clé. Aucun fichier de cache exposé par HTTP.

## Vérifications

```powershell
& ai/agents/bo4_farah_smart_shopping/bo4_farah_agent_venv/Scripts/python.exe -B -m pytest -p no:cacheprovider -o "python_files=bo4_farah_test_*.py" ai/agents/bo4_farah_smart_shopping/tests/ -q
& frontend/node_modules/.bin/tsc.cmd --noEmit -p frontend/tsconfig.json --ignoreDeprecations 5.0
Set-Location frontend
node node_modules/vite/bin/vite.js build --outDir ../ai/agents/bo4_farah_smart_shopping/bo4_farah_frontend_build
```

Le tsconfig partagé contient `ignoreDeprecations:6.0`, refusé par le TypeScript installé ; la vérification passe avec un override CLI, aucun fichier commun modifié. Le build Vite conserve sa configuration existante et produit ses artefacts générés dans BO4.

Avec les deux serveurs localhost démarrés, test Edge local (navigateur déjà installé, fixtures synthétiques pour les uploads, vraies images Polyvore et vrai CLIP pour FITB) :

```powershell
& ai/agents/bo4_farah_smart_shopping/bo4_farah_agent_venv/Scripts/python.exe -B -m ai.agents.bo4_farah_smart_shopping.tests.bo4_farah_frontend_smoke
```

Ce test bloque les chargements HTTPS de la page, désactive extensions et trafic de fond, utilise un profil BO4 temporaire puis le nettoie. Aucun screenshot ni image brute transmis ailleurs. Le contrôle visuel est structurel : mêmes classes/layout/sidebar et navigation, pas une comparaison pixel à pixel de l'ancienne page remplie de démonstrations. Le workflow navigateur upload/aperçu/API/loading/résultat et le classement réel Polyvore sont effectivement exécutés. Aucun test Groq réel effectué pour cette étape.

Fichiers frontend ajoutés : page et CSS `bo4_farah_ShoppingPage`, composants `bo4_farah_AnalysisPanel` et `bo4_farah_PolyvoreExplorer`, service `bo4_farah_shopping_api`. Python ajoutés : `bo4_farah_api.py`, `bo4_farah_api_schemas.py`, `bo4_farah_image_service.py`, tests API et smoke frontend, ce guide. La baseline existante reçoit uniquement un filtre optionnel par question. Aucun second agent, graphe ou moteur de décision.


## Authenticated application adapter: prepared, not mounted

Audit of the current checked-out application:
- `frontend/src/App.tsx`: `fromPath()` maps `/shopping` to the existing
  `BO4FarahShoppingPage`. No routing or App.tsx change is needed for this adapter.
  The displayed profile name is static; it is not proof of authentication.
- BO4 wardrobe: `bo4_farah_ShoppingPage.tsx` uses localStorage key
  `bo4_farah_wardrobe_v1`. Shared wardrobe uses another browser-local store.
  Neither is an authoritative authenticated server-side ownership repository.
- `bo4_farah_shopping_api.ts`: POST `/bo4/analyze`, base from
  `VITE_BO4_FARAH_API_URL`; no Authorization header or cross-origin cookie opt-in.
- `backend/app/main.py`: health/database-health endpoints; no public session
  verifier/current-user dependency was found in the inspected source.
- Existing `ImageStore` checks opaque IDs, expiry, image bytes and hashes, but has
  no authenticated owner association. Possession of an image ID is not an ACL.

BO4-only implementation:
- `bo4_farah_application_adapter.py`: `BO4ApplicationAdapter.handle(context, body)`
  accepts the unchanged `AnalyzeInput` shape. An owner_id is forbidden. It derives
  the subject from `BO4ApplicationService.authenticate_context`, resolves image
  references through `AuthorizedImageResolver`, and invokes the existing service.
- Required image resolver methods: `candidate(principal, image_id)`,
  `owned(principal, image_id)`, `public_image_id(principal, product_id)`.
  Each checks ACLs before returning canonical local data. Public IDs are 32-digit
  hexadecimal image IDs, compatible with the current frontend, never local paths.
- Browser wardrobe/context IDs are selection requests, not ownership evidence.
  The service uses the entire authoritative snapshot for automatic proposals.
  Candidate price/attributes remain user declarations; wardrobe corrections must
  be persisted through an authorized repository update, not silently trusted here.
- Output reuses `assess`, `build_advice`, `shopping_summary` and existing tool
  evidence. It projects required `Analysis` fields, budget, evidence, proposals and
  raw relative rankings, without serializing internal requests/tool payloads.
- `bo4_farah_application_lifecycle.py`: startup/shutdown and optional FastAPI
  lifespan; local Qdrant requires workers=1. Startup is idempotent; shutdown closes
  the owned client. A shared server client is required for multi-worker hosting.

Minimum team-approved integration work (NOT applied):
1. Supply a trusted `AccessProvider` from the real authentication subsystem.
   Verify token/session validity, expiry/revocation and issuer/audience where
   applicable; return `BO4Principal(subject)` only after verification. Refuse
   anonymous access. The subject is server-derived, not a form field or profile
   label. `authorize_candidate` must validate access to the actual image, not
   merely a client-supplied product ID.
2. Supply an owner-scoped image repository/resolver with stable article-to-image
   mappings, authorized preview IDs, local paths and integrity validation. Bind
   upload ownership when the authenticated upload is accepted. Protect GET,
   DELETE, identify, compare and Studio routes too; protecting analyze alone is
   insufficient. Never expose the current unauthenticated demo upload routes as
   a private production image store.
3. Supply `WardrobeProvider.read(subject)` from an authorized BO4 repository or
   the existing private BO4 JSON format. No BO1 access is implemented. Explicitly
   import consenting users' real clothes if migrating browser data; do not treat
   sample or Polyvore records as possessions.
4. In the hosting application's lifespan, initialize one persistent
   `BO4ApplicationService` and `BO4ApplicationAdapter`; call service.close() on
   shutdown. The existing service can use load_trained=True. Keep local storage
   at BO4 `bo4_farah_storage/.cache/bo4_farah_qdrant_visual/` and keep source images
   available. Pass actual deployment worker count into the lifecycle guard.
5. Replace/delegate the current POST `/bo4/analyze` handler to the adapter, rather
   than mounting a second conflicting route. A synchronous FastAPI handler runs
   blocking CLIP/Qdrant work in its thread pool. A conceptual hosting handler is:

   ```python
   @app.post('/bo4/analyze')
   def analyze(body: AnalyzeInput, request: Request):
       # request is interpreted/verified by AccessProvider, not by the LLM.
       return app.state.bo4_adapter.handle(request, body)
   ```

   `BO4ApplicationLifecycle.lifespan` populates `app.state.bo4_service` and closes
   it; the hosting lifespan additionally constructs/stores `bo4_adapter` from
   that service and the trusted image resolver. Do not overwrite another BO's
   lifespan: compose startup/shutdown in the team's existing lifecycle.
6. Configure the frontend API base to that authenticated handler and attach the
   established authentication transport. For cookies across origins, explicitly
   configure credentialed fetch, exact CORS origins and CSRF protection according
   to the chosen session policy. For Bearer authentication, attach only an
   appropriately managed user token. Never send Groq credentials to React.
   No App.tsx, shared navigation or shared CSS redesign is required.
7. Expose authorized server wardrobe/preview data so response image IDs can be
   rendered even when automatic proposals use items not present in browser state.
   Budget and declared price retain their current exact TND semantics.
8. Test with two actual signed-in accounts. Existing tests use clearly simulated
   authentication/ACL adapters, not a real application session. No real accounts,
   possessions or identity mappings were invented. Groq remains explicit opt-in
   with server permission plus per-request consent; no real call was run.

HTTP errors projected without private exception bodies:
401 authentication_required; 403 bo4_access_denied / Groq consent or server gate;
404 unknown_or_expired_image; 409 product_link_unconfirmed;
422 validation_error / bo4_mapping_invalid / invalid_product_link;
502 model provider error; 504 model:provider_timeout;
503 bo4_service_unavailable or allowlisted Groq configuration code.
Merchant links are validated only; no merchant metadata or image is downloaded.

Targeted offline tests:
```powershell
& ai/agents/bo4_farah_smart_shopping/bo4_farah_agent_venv/Scripts/python.exe -B -m pytest -p no:cacheprovider ai/agents/bo4_farah_smart_shopping/tests/bo4_farah_test_application_adapter.py -q
```
The test-only FastAPI app exercises the current wire contract and HTTP errors.
It is not a mounted production route. The frontend and shared backend remain
unchanged until the team approves and supplies the missing authentication/ACL
and ownership interfaces above.


## Group approval sheet: exact activation targets (read-only audit)

Decision: GO for BO4 adapter preparation; NO-GO for claiming a real authenticated
shopping session until authentication and ownership services are provided.
No database schema introspection or real user/session lookup was performed.
`backend/app/database/database.py:get_db()` yields an SQLAlchemy AsyncSession:
it is a database transaction/session, NOT an authenticated browser session.
No user model, login/token verifier, auth dependency or owner/image repository
was found in the inspected backend sources. No such functions are invented here.

Existing reusable interfaces:
- `get_db`: reuse in the future authorized repositories; no change needed merely
  for BO4. Do not assume a users/wardrobe table exists from the presence of SQL.
- `BO4ApplicationService`, `BO4ApplicationAdapter`, `AuthorizedImageResolver`,
  `AccessProvider`, `WardrobeProvider`, `BO4ApplicationLifecycle`: reuse unchanged.
- `ImageStore`: reuse decoding, file integrity/TTL and controlled paths AFTER an
  owner ACL check. It does not establish ownership, and a token is not a login.
- `LocalWardrobeProvider`: valid private read-only BO4 data source once a verified
  subject-to-record mapping exists. Browser localStorage is not that mapping.

Exact existing files requiring approval for edits:

| File | Minimum expected change | Required? |
| --- | --- | --- |
| `backend/app/main.py` | Compose BO4 startup/shutdown into lifespan; initialize the service/adapter once; expose/delegate POST `/bo4/analyze` to `adapter.handle` using the real verified session context. Do not overwrite another BO lifespan. | Yes if the shared backend hosts BO4 |
| `backend/app/core/config.py` | Add ONLY the settings required by the chosen real session verifier (issuer/audience/key reference or opaque-session backend); no hardcoded secrets. | Conditional on team auth design |
| `backend/app/database/database.py` | Reuse get_db; review current echo=True and disable SQL parameter logging before real authentication/private-record queries. No ownership schema is inferred from the engine. | Logging configuration review; no BO4 database-session rewrite |
| `frontend/src/services/bo4_farah_shopping_api.ts` | Keep request schema; route to the authenticated API; attach the chosen session transport; handle 401/session expiry distinctly from 403; never send owner_id or Groq key. | Yes, later explicit authorization |
| `frontend/src/pages/bo4_farah_ShoppingPage.tsx` | Load the authorized server wardrobe and previews; retain local selections only as draft UI; require a signed-in session and avoid showing one account's cached clothes after logout/account switch. | Yes, later explicit authorization |
| `ai/agents/bo4_farah_smart_shopping/bo4_farah_api.py` | If retaining the standalone API, inject the trusted service/adapter and protect all private image, compare, outfit and Studio routes. Remove the demo `request-user` ownership fallback from authenticated flows. Do not register a second `/bo4/analyze`. | Yes if standalone API remains in the path |
| `ai/agents/bo4_farah_smart_shopping/bo4_farah_image_service.py` | Extend via an authorized image repository to associate uploads with verified owners and enforce ACL on read/delete/identify. Preserve byte validation and integrity checks. | Image ACL wiring required; storage implementation may remain unchanged behind a wrapper |
| Deployment/Vite environment actually used by the team | Point VITE_BO4_FARAH_API_URL at the authorized host; exact CORS/credential policy; one worker for local Qdrant. No IP-wide listener change. | Configuration only after deployment decision |

`frontend/src/App.tsx` already mounts the BO4 page for `/shopping`: no route,
sidebar or shared CSS change is required. `frontend/src/main.tsx` needs no BO4
change; only a team-chosen global auth provider could justify a separate edit.
`backend/app/api/__init__.py` and `services/__init__.py` currently contain no
usable auth/ownership implementation: do not cite them as existing services.
User/wardrobe/image models, migrations and session-verifier source paths cannot
be listed as existing files because they are absent. The group must supply its
canonical implementations and approve their filenames/schema before creation;
BO4 will not create shared models or a second authentication system.

Sequence to approve:
1. Define the authoritative user subject, real session verification interface,
   expiration/revocation behavior and candidate/image ACL policy. For JWT verify
   signature, issuer, audience and expiry; for opaque sessions verify server-side
   state. Do not accept React profile names, request.user_id or unsigned claims.
2. Supply owner-scoped wardrobe/image repositories. Resolve opaque image IDs to
   stable article IDs and BO4-local authorized files. Apply an owner check on
   upload, preview, identify, delete, compare, manual outfit and Studio, not just
   analyze. Image references from another owner must fail before decoding/CLIP.
3. Wire one service/adapter to lifespan. For local Qdrant use one worker and its
   file lock; for multiple workers inject a dedicated authorized server client.
   After a verified login or wardrobe update call sync_wardrobe(session_context)
   explicitly. Reopening the index after restart needs no re-indexing.
4. Delegate the existing analyze contract. The owner comes only from AccessProvider;
   prices are user declarations; normal optional fields may remain absent. Return
   only the adapter projection, not internal requests or local filesystem paths.
5. Configure the existing frontend authentication transport. A cookie deployment
   needs exact credentialed CORS and CSRF handling where applicable; a Bearer
   deployment needs the established user-token mechanism. No auth transport is
   selected or silently enabled by BO4. Keep localhost ports 8443/8764 unless the
   group separately approves a deployment change.
6. Validate real sessions and ACLs, then test `/shopping` in the actual browser.
   The ASGI checks below cannot prove browser SameSite/Secure cookie behavior,
   reverse-proxy routing, CSS rendering or actual human fashion suitability.

Prepared real-application acceptance tests:
`tests/bo4_farah_test_real_application_contract.py` is disabled by default.
The team supplies an ignored private BO4-prefixed Python factory module inside
BO4, returning a dict with exactly:
- app: real ASGI app with real auth and ownership repositories already wired;
- request_a: an existing user's real AnalyzeInput request, provider='local',
  cloud_consent=False, using an A-private candidate image and real selected items;
- headers_a / headers_b: authentication headers (Authorization or Cookie, and
  CSRF header if required) for TWO EXISTING distinct sessions. Load credentials
  from the approved private session store at runtime; never commit/print them;
- owned_image_ids_a: authoritative set of A's opaque wardrobe image IDs;
- private_image_b: B-private image ID unavailable to A.
The factory must not create accounts or populate invented wardrobes, and must
not trigger Groq, external uploads or downloads. No factory has been supplied.

Only after the group provides that infrastructure, explicitly run:

```powershell
$env:BO4_FARAH_RUN_REAL_APP_CONTRACT="1"
$env:BO4_FARAH_REAL_APP_FACTORY="ai.agents.bo4_farah_smart_shopping.bo4_farah_real_application_fixture:load_case"
& ai/agents/bo4_farah_smart_shopping/bo4_farah_agent_venv/Scripts/python.exe -B -m pytest -p no:cacheprovider ai/agents/bo4_farah_smart_shopping/tests/bo4_farah_test_real_application_contract.py -q
```

The fixture module name above is an integration target, NOT an existing file.
Tests check a valid real session, anonymous rejection, cross-owner candidate and
context rejection, forbidden owner override, authorized result IDs and private
image preview ACL. They do not delete images or create users. Analysis remains
local and cannot request Groq in this acceptance suite. If the opt-in flag is
absent all six tests are reported skipped, never passed. Actual session validity,
expiry/revocation and browser recovery must additionally be exercised with the
team's chosen auth implementation and supervised real-account testing.
