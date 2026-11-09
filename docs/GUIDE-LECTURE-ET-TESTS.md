# DressMe : comprendre le travail et tester sur ton PC

Guide préparé le 10 octobre 2026, pour reprendre tranquillement demain. Le suivi est prévu jeudi 15 octobre 2026.

**Mise à jour du 11 octobre :** une deuxième garde-robe avec huit vrais produits et dix combinaisons est intégrée. Le sélecteur, la conservation des anciens plans et la commande de test sont expliqués au chapitre 15. Le dernier contrôle Python comporte 126 tests réussis. Valise Plan B est expliquée au chapitre 19. La checklist persistante est expliquée au chapitre 16 et les nouvelles fonctions au chapitre 17.

Les trois parcours ont aussi réussi avec cette garde-robe et tous les services IA, sans secours : événement 252,800 s, semaine 214,093 s, valise 216,117 s. Les résultats et la sélection ont été conservés après redémarrage du backend. Détails et limites : [avancée du 11 octobre](avancee-11-octobre.md).

## 1. Ce que tu dois retenir avant tout

Nous avons construit une première version de **ton BO6 / DSO6 : Life & Style Planner**. Elle répond à trois questions :

1. **Événement :** « Quelles tenues de ma garde-robe porter pour cette activité ? »
2. **Semaine :** « Comment répartir les tenues entre mes activités en limitant les répétitions ? »
3. **Valise :** « Quelles pièces emporter pour couvrir mon voyage avec une limite de bagage ? »

Cette V1 fonctionne localement sur ton PC. Elle utilise de vrais modèles préentraînés et de vrais calculs Python. Elle utilise encore une garde-robe de démonstration : **8 vêtements et 12 combinaisons**. Elle n'est pas encore raccordée au travail des autres membres du groupe.

Tu n'as pas à réinstaller les modèles demain. Le démarrage quotidien est expliqué au chapitre 5. Commence par lire les chapitres 1 à 4, puis fais les tests manuels du chapitre 6.

## 2. D'où nous sommes partis et ce qui a été ajouté

Le dépôt partagé `Mira197/DressMe-AI` contenait une structure de projet : dossiers backend, frontend, IA et scripts. Il contenait aussi une interface React de prototype et du code CLIP/RAG à reprendre. Nous avons travaillé sur la branche locale **`feature/bo6-planner`**. Les modifications n'ont pas été poussées sur GitHub.

Nous avons ajouté :

- Une page React « Planifier mes tenues » avec les trois modes, les formulaires, les résultats, les scores, les conseils retrouvés et l'historique.
- Une API FastAPI qui valide les demandes, crée les calculs asynchrones et enregistre les résultats.
- Une garde-robe et des combinaisons de démonstration cohérentes, avec des identifiants stables.
- Le classement des tenues, la pénalité de répétition et l'optimisation de valise.
- Un workflow n8n qui enchaîne deux agents internes à BO6.
- Le modèle local Qwen, les embeddings E5, les recherches Qdrant et les embeddings CLIP réellement calculés.
- Des tests automatiques, des évaluations, des prompts versionnés et des rapports.
- Une recherche de datasets et des expériences sur de vraies photos externes.

Nous avons aussi corrigé la configuration TypeScript qui empêchait la vérification du frontend. **Les autres pages de l'application gardent leurs données de prototype.** Leur présence dans le menu ne signifie pas qu'elles sont déjà raccordées à une IA ou à la base.

## 3. Le rôle de chaque composant

| Composant | Son rôle concret | Exemple |
|---|---|---|
| React / Vite | Afficher les formulaires et les résultats dans le navigateur | Tu choisis « Ma valise » et saisis trois activités |
| FastAPI | Recevoir et vérifier les demandes ; exposer les résultats | Refuser une date invalide ou un vêtement inconnu |
| PostgreSQL | Conserver les demandes, résultats, traces et sélections | Retrouver une tenue choisie après redémarrage |
| n8n | Enchaîner les étapes du workflow | Contexte, puis planification |
| Ollama | Exécuter le LLM sur le PC | Héberger `qwen2.5:3b` |
| Qwen2.5:3b | Produire les décisions d'outil et les explications en français | Appeler l'outil autorisé puis résumer son résultat |
| E5 multilingual-small | Transformer les textes en vecteurs | Encoder une question et des fiches métier |
| Qdrant | Retrouver des passages dont les vecteurs sont proches | Chercher des conseils pour un dîner ou un voyage |
| CLIP | Comparer le contenu visuel des photos avec des descriptions | Mesurer une similarité avec une description de style en anglais |
| OR-Tools CP-SAT | Résoudre les contraintes de semaine et de valise | Couvrir toutes les activités avec au maximum cinq pièces |
| Docker Desktop | Faire fonctionner les quatre services dans des conteneurs | PostgreSQL, Qdrant, Ollama et n8n |

### Ce qui se passe quand tu cliques sur le bouton

```text
Tu remplis le formulaire React
          ↓
FastAPI vérifie les données et crée un job dans PostgreSQL
          ↓
FastAPI appelle le webhook n8n avec l'identifiant du job
          ↓
n8n appelle l'étape Agent Contexte dans FastAPI
          ↓
Contexte : Qwen → outil météo + recherche RAG → explication
          ↓
n8n appelle l'étape Agent Planification dans FastAPI
          ↓
Planification : Qwen → CLIP + classement / CP-SAT → explication
          ↓
Le résultat est enregistré dans PostgreSQL
          ↓
React consulte régulièrement le job et affiche le résultat
```

Un **job** est une demande de calcul, identifiée par un UUID. La réponse initiale arrive vite ; le résultat vient ensuite. C'est pour cela que l'écran affiche une progression.

Les deux agents sont implémentés en Python dans FastAPI ; n8n orchestre leurs appels. Nous n'avons pas créé six agents correspondant aux six étudiants. Ces deux agents concernent uniquement ton BO6.

### Comment les agents sont contrôlés

Chaque agent a un outil autorisé, une réponse JSON validée, trois étapes au maximum et une tentative de correction au maximum. La génération limite également les actions et les identifiants de citations autorisés. Les prompts v1 et v2 sont conservés dans `prompts/`.

Le LLM interprète et explique. **Les scores, les contraintes et l'optimisation sont calculés par Python**, pas inventés dans une réponse du modèle. Si le LLM est indisponible, les outils peuvent produire un résultat de secours avec un avertissement. Ce résultat ne constitue pas une réussite du test IA strict.

## 4. Comment fonctionnent les trois parcours et l'IA

### Événement : filtrer, puis classer

Le serveur élimine d'abord les tenues avec des vêtements inconnus, indisponibles ou exclus, ou avec une occasion incompatible. Les contraintes extérieures ajoutent des vérifications de température, pluie et vent.

Les tenues restantes reçoivent un score :

```text
Score = 0,35 × occasion
      + 0,30 × météo
      + 0,20 × préférences
      + 0,15 × similarité visuelle CLIP
```

Chaque composante est ramenée à une échelle de 0 à 100. Exemple : occasion 100, météo 97, préférences 100 et CLIP 65 donnent **93,85 / 100**, affiché autour de 94.

Ces poids constituent une première règle documentée, pas un modèle de classement entraîné. L'occasion est actuellement binaire : une tenue admissible correspond à un usage annoté. Les températures de confort sont des hypothèses de démonstration. Si CLIP manque, le score visuel est absent et les autres poids sont redistribués sur les 85 % disponibles.

L'événement affiche jusqu'à trois propositions. Si aucune tenue ne passe les filtres, le résultat indique les contraintes bloquantes.

### Semaine : maximiser les scores en limitant la répétition

Le programme accepte au maximum sept jours et deux activités par jour. Il utilise les mêmes filtres et scores, puis cherche une affectation de tenues qui maximise :

```text
Somme des scores − 15 points par réutilisation de la même base (haut, bas ou robe) après la première
```

Il peut quand même répéter une tenue si c'est la meilleure solution sous les contraintes. La pénalité porte sur la même base de pièces principales : les identifiants des hauts, bas et robes, indépendamment de l'identifiant de tenue. Ajouter un sac, changer les chaussures ou une couche ne suffit pas à créer une nouvelle base. Chaque vêtement peut être réutilisé ; le lavage n'est pas modélisé.

Tu peux enregistrer une alternative proposée. Le résultat devient « réalisable » : ton choix reste admissible, mais l'optimalité de la solution initiale ne s'applique plus à cette sélection manuelle.

### Valise : minimiser les pièces, puis maximiser les scores

Le solveur choisit une tenue admissible pour chaque activité, respecte le nombre maximal de pièces et minimise d'abord le nombre de vêtements distincts. À nombre de pièces égal, il cherche le meilleur score total.

Une chemise utilisée trois fois ne compte qu'une fois dans la valise. Chaussures et accessoires comptent aussi comme pièces. Le lavage n'est pas encore modélisé.

« Optimale » signifie optimale **parmi les tenues candidates et les contraintes fournies**. Cela ne signifie pas meilleure tenue possible dans tout le monde de la mode.

### Météo

Open-Meteo est interrogé pour la ville et la date. La V1 utilise des valeurs journalières, notamment le maximum de température ressentie ; elle ne fournit pas une météo précise à l'heure de ton activité.

Si la destination est ambiguë, la date hors prévisions ou le service indisponible, une saisie manuelle est demandée. La météo manuelle est affichée comme telle. Par exemple, « Tunis » a donné un résultat ambigu lors de notre contrôle ; une ville doit parfois être précisée.

### RAG : retrouver des fiches métier avant d'expliquer

RAG signifie ici : rechercher des passages pertinents, puis les fournir au LLM. Nous avons préparé 20 fiches courtes en français sur occasions, météo, variété et valise, dans `data/knowledge/planner_cards.json`.

E5 encode les questions avec le préfixe `query:` et les passages avec `passage:`. Il produit des vecteurs de **384 dimensions**. Qdrant conserve ces vecteurs et retrouve cinq passages par activité. L'interface montre leurs identifiants et leur provenance.

Deux découpages sont comparés : fenêtres de 250 tokens avec chevauchement de 40 ; paragraphes de 250 tokens maximum sans chevauchement. Un token est une unité de texte du tokenizer, pas nécessairement un mot. Les fiches actuelles sont courtes : elles ne permettent pas réellement de tester l'intérêt du chevauchement sur de longs documents.

Les fiches demandent une relecture par votre groupe. Le RAG n'entraîne pas le modèle et ne transforme pas automatiquement un conseil retrouvé en contrainte du solveur.

### CLIP : mesurer une similarité image / texte

Le modèle `openai/clip-vit-base-patch32` transforme photos et descriptions en vecteurs de **512 dimensions**. Les vecteurs des pièces d'une tenue sont agrégés, puis comparés à une description de l'occasion et du style en anglais.

Les vecteurs CLIP restent séparés des vecteurs E5 : leurs espaces ne sont pas interchangeables. Un score CLIP est une similarité ; ce n'est pas une probabilité que la tenue te plaise. Il ne prouve pas non plus que deux pièces sont compatibles.

Les photos originales du prototype sont parfois des scènes ou des illustrations qui ne correspondent pas précisément à leur étiquette. Nous avons donc ajouté des tests sur des datasets de vraies photos, sans remplacer automatiquement les images de l'application.

## 5. Demain : démarrage quotidien sur ton PC

### A. Ouvrir Docker Desktop

Attends que Docker Desktop soit démarré. Le stockage Docker a été déplacé vers **F:** avec ton accord ; garde ce disque accessible. Ne recommence pas le transfert et ne supprime pas ses fichiers.

### B. Terminal PowerShell 1 : services et backend

```powershell
Set-Location -LiteralPath 'C:\Users\Lenovo\Documents\DressMeAI'
docker compose up -d
docker compose ps
.\scripts\start-backend.ps1
```

Le backend doit afficher qu'il écoute sur le port **8000**. Laisse ce terminal ouvert. La commande backend reste en cours : c'est normal.

Si le backend est déjà lancé sur le port 8000, utilise l'instance existante ou arrête ton ancienne instance avec Ctrl+C avant de relancer. Ne lance pas deux backends.

### C. Terminal PowerShell 2 : frontend

```powershell
Set-Location -LiteralPath 'C:\Users\Lenovo\Documents\DressMeAI'
.\scripts\start-frontend.ps1
```

Ouvre **http://localhost:8543/planner**. Laisse ce terminal ouvert aussi. Si Vite annonce un autre port parce que 8543 est occupé, vérifie si une instance DressMe existe déjà.

### D. Terminal PowerShell 3 : contrôles et tests

```powershell
Set-Location -LiteralPath 'C:\Users\Lenovo\Documents\DressMeAI'
Invoke-RestMethod 'http://localhost:8000/health'
Invoke-RestMethod 'http://localhost:8000/db-health'
docker compose exec -T ollama ollama list
```

Résultats attendus : `status = healthy`, `executor = n8n`, `ai_enabled = True` ; base `connected` ; modèle `qwen2.5:3b` présent. `/health` indique la configuration du backend : il ne prouve pas à lui seul que tous les modèles fonctionnent.

| Adresse | Pour quoi faire |
|---|---|
| http://localhost:8543/planner | Utiliser ton BO6 |
| http://localhost:8000/docs | Tester l'API avec Swagger |
| http://localhost:5678 | Voir n8n et ses exécutions |
| http://localhost:6333/dashboard | Voir les collections Qdrant |

Le workflow n8n est déjà importé et publié. Tu n'as pas à le réimporter chaque matin. L'éditeur peut te demander de créer ton compte propriétaire local lors de la première ouverture ; le workflow publié a déjà fonctionné sans que nous remplissions ce compte à ta place.

### Si PowerShell bloque les scripts .ps1

Tu peux lancer les commandes équivalentes, sans modifier la politique d'exécution de Windows :

```powershell
# Terminal backend, depuis la racine du projet
.\.venv\Scripts\python.exe -m uvicorn backend.app.main:app --host 0.0.0.0 --port 8000 --workers 1
```

```powershell
# Terminal frontend
Set-Location -LiteralPath 'C:\Users\Lenovo\Documents\DressMeAI\frontend'
npm.cmd run dev -- --port 8543
```

## 6. Tests manuels à faire en premier

Sur ce PC, les demandes IA complètes mesurées ont pris environ **six à sept minutes chacune**. Lance une seule demande à la fois au début et garde le PC disponible. Une explication courte ne signifie pas un calcul instantané : plusieurs appels au LLM sont nécessaires.

### Test 1 : ouvrir les résultats existants

Dans « Vos derniers plans », ouvre les plans intitulés `Test BO6 event 1`, `Test BO6 week 1` et `Test BO6 packing 1`. Choisis les plans terminés récents. Il existe aussi des essais plus anciens échoués ou partiels qui servent au diagnostic.

Observe les propositions, la météo manuelle identifiée, les scores et les cinq sources documentaires. Cela permet de comprendre l'interface sans attendre un nouveau calcul.

### Test 2 : un nouvel événement

1. Choisis « Un événement ».
2. Saisis une date proche, par exemple demain, une activité « Cours », ville Tunis, occasion Université.
3. Coche « Saisir la météo » : 22 °C, pluie 10 %, vent 10 km/h. Ces valeurs sont une fixture de test, pas une prévision réelle.
4. Choisis Décontracté et Minimaliste.
5. Clique « Trouver mes tenues » et attends.
6. Vérifie : jusqu'à trois tenues, détail du score, météo signalée comme manuelle et sources retrouvées.
7. Choisis une autre proposition, recharge la page et vérifie que ta sélection est conservée.

La sauvegarde de la tenue choisie est dans PostgreSQL. Si tu changes le choix, le statut « réalisable » est attendu.

### Test 3 : semaine de trois activités

Choisis « Ma semaine », ajoute Université, Travail et Dîner sur trois jours consécutifs. Saisis la météo manuelle pour chaque activité et lance le calcul.

Vérifie qu'une tenue est affectée à chaque activité et observe les répétitions. Les différences d'occasion et la pénalité peuvent conduire à des tenues différentes. Tu peux choisir une alternative admissible et enregistrer ce choix.

### Test 4 : voyage et checklist

Choisis « Ma valise », ajoute les mêmes trois activités et fixe cinq pièces maximum. Vérifie le nombre de pièces et la couverture des trois activités. L'essai enregistré a obtenu trois pièces : chemise, pantalon et baskets.

Coche une pièce de la checklist, attends « Checklist enregistrée sur ce PC », recharge et rouvre ce plan. Depuis la mise à jour du 11 octobre, les coches sont enregistrées dans PostgreSQL avec le plan. Un autre navigateur connecté au même backend les retrouve après chargement de l'historique ; la synchronisation entre onglets n'est pas automatique. Voir le chapitre 16 pour les tests et la transition des anciennes coches locales.

### Test 5 : une demande impossible

Refais une demande de valise avec une pièce maximum. Le résultat attendu est une impossibilité expliquée, car une tenue complète nécessite davantage de pièces. Autre test : exclure les baskets ; ce sont les seules chaussures de la garde-robe de démo, donc aucune tenue complète ne convient.

Le job peut être `completed` alors que son résultat est `infeasible`. Ce n'est pas une panne : le calcul a réussi à établir que les contraintes sont impossibles.

### Test 6 : vraie météo

Dans le troisième terminal :

```powershell
.\.venv\Scripts\python.exe -m scripts.check_weather --city 'Caluire-et-Cuire' --output artifacts/weather_demain.json
```

La date par défaut est demain. `ready` signifie qu'une prévision a été obtenue ; `needs_input` signifie qu'une saisie manuelle est requise. La météo varie d'un jour à l'autre, ne cherche pas à retrouver exactement les chiffres de notre ancien test.

## 7. Tests automatiques et évaluations

Tu peux exécuter les tests rapides avant les calculs IA. Les scripts ci-dessous sont lancés depuis la racine, sauf le bloc frontend. Ne lance pas les évaluations des agents en même temps qu'un calcul dans l'interface : ils partagent le modèle Ollama et les temps seraient difficiles à interpréter.

### Tests Python

```powershell
.\.venv\Scripts\python.exe -m pytest -q
```

Le dernier contrôle a donné **105 tests réussis**, après les dernières fonctions du planner et l'adaptateur BO1/BO2. Ils couvrent notamment filtres, identifiants, répétitions, valise, météo, API, contrôle des agents, disponibilité des photos et snapshots. Ils utilisent des cas contrôlés ; ils ne remplacent pas le test complet avec les services réels.

### Vérification du frontend

```powershell
Set-Location -LiteralPath 'C:\Users\Lenovo\Documents\DressMeAI\frontend'
npm.cmd run typecheck
npm.cmd run build
Set-Location -LiteralPath 'C:\Users\Lenovo\Documents\DressMeAI'
```

`typecheck` vérifie les types TypeScript. `build` vérifie la compilation. Ces commandes ne lancent pas le serveur frontend.

### Évaluations IA

```powershell
.\.venv\Scripts\python.exe -m scripts.evaluate_rag
.\.venv\Scripts\python.exe -m scripts.evaluate_ranking
.\.venv\Scripts\python.exe -m scripts.evaluate_agents
```

- RAG : vingt questions annotées, comparaison des deux découpages. Qdrant doit fonctionner.
- Ranking : dix scénarios, comparaison avec et sans CLIP.
- Agents : huit appels, comparaison des premières décisions d'outil avec les prompts v1 et v2. Ollama doit fonctionner. Ce n'est pas une mesure de la qualité de toutes les explications finales.

Ces commandes écrivent leurs rapports dans `artifacts/`. Une nouvelle exécution remplace les fichiers de même nom ; garde une copie des anciens rapports si tu souhaites comparer les dates.

### Test complet et strict des trois modes

Backend, frontend si tu veux observer l'historique, et quatre services démarrés :

```powershell
.\.venv\Scripts\python.exe -m scripts.smoke_e2e --require-ai --output artifacts/e2e_demain.json
```

Ce script appelle directement l'API, crée événement, semaine et valise, attend les résultats et vérifie une sélection sauvegardée. Il exige n8n, les deux agents sans secours, des sources RAG et des scores CLIP. Il ne pilote pas le navigateur : les tests manuels vérifient l'interface React.

Prévois environ vingt minutes sur cette machine pour les trois modes, avec variation selon la charge. Le rapport doit finir avec `status: complete`. Les jobs créés apparaissent dans l'historique.

### Tests sur les datasets déjà téléchargés

```powershell
.\.venv\Scripts\python.exe -m scripts.evaluate_public_datasets --source products --cached-only
.\.venv\Scripts\python.exe -m scripts.evaluate_public_datasets --source fashionpedia --cached-only
.\.venv\Scripts\python.exe -m scripts.test_dataset_planner
```

Les deux premières commandes réutilisent les échantillons et le modèle en cache. Elles ne nécessitent pas n8n, PostgreSQL ou Qdrant. La dernière teste les fonctions BO6 et CLIP avec huit vrais produits, treize combinaisons définies pour le test, et cinq scénarios.

Les photos externes sont dans `.cache/public-datasets/`. Le script de test les injecte dans les fournisseurs du moteur, sans remplacer la garde-robe affichée dans l'application.

## 8. Tester l'API sans passer par React

Le moyen le plus simple est Swagger : http://localhost:8000/docs. Ouvre `POST /api/planner/jobs`, clique « Try it out », saisis une demande, puis utilise l'identifiant retourné avec `GET /api/planner/jobs/{job_id}`.

Voici aussi un exemple PowerShell complet. Il construit une date de demain, plutôt qu'une date figée :

```powershell
Set-Location -LiteralPath 'C:\Users\Lenovo\Documents\DressMeAI'
$dateTest = (Get-Date).AddDays(1).ToString('yyyy-MM-dd')
$demande = @{
    mode = 'event'
    events = @(@{
        id = 'cours-demain'
        title = 'Cours du matin'
        date = $dateTest
        city = 'Tunis'
        occasion = 'university'
        outdoor = $false
        manual_weather = @{
            temperature_c = 22
            rain_probability = 10
            wind_kph = 10
        }
    })
    preferred_styles = @('casual', 'minimal')
    excluded_item_ids = @()
    max_pieces = 5
} | ConvertTo-Json -Depth 6

$jobTest = Invoke-RestMethod -Method Post `
    -Uri 'http://localhost:8000/api/planner/jobs' `
    -ContentType 'application/json' -Body $demande
$jobTest.id
```

Consulte ensuite le résultat, plusieurs minutes plus tard :

```powershell
$resultatTest = Invoke-RestMethod -Uri ('http://localhost:8000/api/planner/jobs/' + $jobTest.id)
$resultatTest.status
$resultatTest.phase
$resultatTest.result | ConvertTo-Json -Depth 12
$resultatTest.trace | ConvertTo-Json -Depth 10
```

Tu peux répéter les quatre dernières commandes pendant l'attente. Le catalogue est accessible ainsi :

```powershell
Invoke-RestMethod 'http://localhost:8000/api/planner/catalog'
```

### Lire les statuts

| Statut du job | Signification |
|---|---|
| `queued` | Demande créée, attente de traitement |
| `running` | Contexte ou planification en cours |
| `completed` | Calcul terminé ; consulter le statut du résultat |
| `needs_input` | Information manquante, souvent météo ; compléter puis relancer |
| `failed` | Échec technique ; lire `error`, les traces et les journaux |

| Statut du résultat | Signification |
|---|---|
| `optimal` | Optimalité établie pour ce problème et ces candidats |
| `feasible` | Solution admissible, sans garantie d'optimalité applicable |
| `infeasible` | Les contraintes ne permettent pas de solution |
| `unknown` | Le solveur n'a pas établi de solution ou d'impossibilité dans le délai |

Les traces contiennent les décisions JSON, les outils, les versions de prompts, les erreurs et les latences. Elles ne sont pas une transcription du raisonnement interne du modèle.

## 9. Résultats déjà mesurés et ce qu'ils prouvent

| Contrôle | Résultat observé |
|---|---|
| Python | 105 tests réussis au dernier contrôle du 11 octobre ; 79 après la checklist ; 67 après le catalogue ; 59 lors de la validation initiale |
| Frontend | TypeScript et build réussis |
| Parcours complet événement | 376,561 s, avec IA et n8n |
| Parcours complet semaine | 420,082 s, avec IA et n8n |
| Parcours complet valise | 342,243 s, trois pièces pour trois activités sous un plafond de cinq |
| PostgreSQL | Deux jobs terminés identiques après redémarrage, sélection comprise |
| RAG fenêtres / paragraphes | Recall@5 : 97,5 % / 100 %, sur vingt questions de démo |
| Ranking sans / avec CLIP | Recall@3 : 83,33 % / 86,67 %, sur dix scénarios ; aucun changement du premier choix |
| Prompts agents | Huit décisions d'outil valides, deux cas par rôle et version |
| Dataset produits | 54/58 bonnes catégories, soit 93,10 % |
| Recherche par titre des produits | Produit exact parmi les cinq premiers : 93,10 %, galerie de 58 produits |
| Fashionpedia | 36/64 bonnes catégories, soit 56,25 %, sur des recadrages annotés |
| BO6 avec vraies photos | Cinq scénarios réussis |

**Recall@5** mesure combien de références pertinentes sont retrouvées parmi les cinq passages, selon les annotations du jeu. Ce n'est pas une note de qualité globale du RAG. **Macro F1** équilibre les classes dans une mesure de classification. Les métriques détaillées et matrices de confusion sont dans les rapports datasets.

Les jeux de test restent petits. Les questions RAG et les scénarios de ranking sont synthétiques et demandent une relecture humaine. La comparaison des prompts ne suffit pas à affirmer que v2 est généralement meilleure.

Fashion Product Images est plus facile pour cette expérience : photos de produits et peu de catégories ciblées. Fashionpedia comporte des vêtements portés, des superpositions et des recadrages contenant d'autres pièces. Les classes ne sont pas entièrement identiques, donc les deux taux ne sont pas une comparaison scientifique contrôlée.

Polyvore a été étudié comme piste pour la compatibilité de tenues, mais **n'a pas encore été testé**. Aucune métrique Polyvore n'est revendiquée.

## 10. Où lire et où modifier le code

| Chemin depuis la racine | Contenu |
|---|---|
| `frontend/src/PlannerPage.tsx` | Formulaires, requêtes, progression, résultats et sélections |
| `frontend/src/PlannerPage.css` | Présentation de la page BO6 |
| `backend/app/planner/schemas.py` | Contrats et validation des entrées |
| `backend/app/planner/catalog.py` | Huit vêtements, douze tenues et interfaces de fournisseurs |
| `backend/app/planner/engine.py` | Filtres, scores, semaine et valise CP-SAT |
| `backend/app/planner/weather.py` | Open-Meteo et demande de météo manuelle |
| `backend/app/planner/agents.py` | Appels Ollama, contrôle JSON et boucles d'agents |
| `backend/app/planner/pipeline.py` | Liaison agents, outils, RAG, CLIP et sauvegarde |
| `backend/app/planner/api.py` | Routes publiques et internes |
| `backend/app/planner/store.py` | Stockage des jobs et résultats |
| `ai/rag/` | Embeddings, découpages, index et recherche |
| `ai/vision/` | CLIP et scores visuels |
| `prompts/` | Prompts Contexte et Planification v1/v2 |
| `data/knowledge/planner_cards.json` | Fiches RAG originales |
| `workflows/bo6-planner.json` | Workflow n8n exporté |
| `compose.yaml` | Les quatre services Docker |
| `tests/` | Tests automatiques Python |
| `scripts/` | Démarrage, préparation et évaluations |
| `artifacts/` | Rapports mesurés et captures |

Pour comprendre le code, lis dans cet ordre : `schemas.py`, `catalog.py`, `engine.py`, puis `pipeline.py`, `agents.py` et `api.py`. Tu peux ensuite regarder la page React.

BO1 devra fournir la garde-robe et BO2 les tenues candidates. Les interfaces `WardrobeProvider` et `OutfitProvider` préparent cette intégration. Les données externes doivent conserver des identifiants de vêtements ; une tenue référence une liste de ces identifiants.

## 11. Installation et préparation : seulement si nécessaire

Ces étapes ont déjà été exécutées sur ton PC. Ne supprime pas `.venv`, `.env` ou les caches pour suivre le guide depuis zéro.

### Dépendances manquantes

```powershell
# Depuis la racine, seulement si Python manque des packages
.\.venv\Scripts\python.exe -m pip install -r requirements-ai.txt
```

```powershell
# Seulement si les dépendances frontend manquent
Set-Location -LiteralPath 'C:\Users\Lenovo\Documents\DressMeAI\frontend'
npm.cmd ci
Set-Location -LiteralPath 'C:\Users\Lenovo\Documents\DressMeAI'
```

### Modèle Ollama absent

```powershell
docker compose exec -T ollama ollama pull qwen2.5:3b
```

### Index RAG absent ou fiches modifiées

```powershell
.\.venv\Scripts\python.exe -m scripts.prepare_ai --rag-only
```

Qdrant doit être démarré. Cette commande réindexe le corpus DressMe ; elle ne sert pas à chaque démarrage. Si tu modifies les fiches, relis-les et relance aussi l'évaluation RAG.

### Préparer à nouveau les photos CLIP de démonstration

```powershell
.\.venv\Scripts\python.exe -m scripts.prepare_ai --clip-only
```

### Workflow n8n absent ou modifié

```powershell
.\scripts\install-workflow.ps1
```

Le script attend que n8n soit prêt, importe le workflow, le publie et redémarre le service n8n DressMe. Ne l'exécute pas pendant une demande active ou après avoir modifié le workflow uniquement dans l'éditeur sans exporter tes modifications.

### Mode de développement rapide

Dans un terminal backend dédié, après arrêt du backend normal :

```powershell
.\scripts\start-backend.ps1 -DevelopmentOnly
```

Ce mode utilise SQLite dans `.cache`, les outils Python directs et désactive LLM/RAG/CLIP. Il sert à travailler rapidement sur les formulaires et les règles. Il ne représente pas la démonstration IA complète.

**Pour revenir au mode IA, ferme ce terminal et ouvre un nouveau PowerShell**, puis lance `start-backend.ps1` sans l'option. Les variables du mode développement restent dans la session PowerShell où elles ont été définies. Les plans SQLite de développement ne sont pas ceux de PostgreSQL.

## 12. Dépannage et arrêt

| Problème | Première action |
|---|---|
| `docker` ne répond pas | Démarrer Docker Desktop et attendre ; vérifier que F: est accessible |
| Page inaccessible | Vérifier le terminal Vite et son URL ; ouvrir le port annoncé |
| Port 8000 occupé | Utiliser le backend existant ou arrêter ton ancienne instance avant de relancer |
| API saine mais calcul échoué | Lire `error` et les journaux n8n/backend ; vérifier les modèles et collections |
| Workflow inaccessible/non publié | Vérifier n8n sur 5678 ; réinstaller le workflow si nécessaire |
| `needs_input` météo | Saisir la météo manuellement et créer une nouvelle demande |
| CLIP ou RAG indisponible | Vérifier les modèles en cache ; préparer le composant concerné |
| Calcul long | Sur CPU, six à sept minutes ont été mesurées ; éviter les demandes et évaluations simultanées |
| Résultat sans source ou sans CLIP | Lire les avertissements ; ne pas présenter ce résultat comme IA complète |

Journaux Docker du projet :

```powershell
docker compose ps
docker compose logs --tail 60 n8n
docker compose logs --tail 60 ollama
docker compose logs --tail 60 qdrant
docker compose logs --tail 60 postgres
```

Pour arrêter : Ctrl+C dans les terminaux frontend et backend, puis, depuis la racine :

```powershell
docker compose stop
```

Cette commande arrête les services Compose DressMe et conserve leurs données. Tu les relances avec `docker compose up -d`. Attends de préférence la fin des calculs avant d'arrêter ; une demande interrompue sera marquée échouée au redémarrage, les plans terminés restent sauvegardés.

## 13. Consignes de travail et de présentation

- **Garde F: disponible.** Le disque Docker est dans `F:\DressMeInfrastructure\Docker\disk`. Le cache Hugging Face global a aussi été déplacé ; les anciens chemins pointent vers F par jonctions Windows. Le cache des nouveaux modèles DressMe est `F:\DressMeInfrastructure\AI\dressme-models`.
- **Ne supprime pas les volumes Docker**, ne lance pas `docker system prune --volumes` ou `docker compose down -v` pour résoudre un problème ordinaire. Docker contient aussi d'autres projets.
- **Ne partage pas `.env`.** Il contient les secrets locaux. `.env.example` sert de modèle partageable. L'ancienne clé Qdrant cloud retirée doit être révoquée par son propriétaire si elle était active.
- `HF_HUB_OFFLINE=true` et `TRANSFORMERS_OFFLINE=true` évitent les vérifications distantes des modèles déjà téléchargés. Pour ajouter un modèle manquant, il faut autoriser les téléchargements en remettant ces options à `false`, puis revenir à `true` pour l'inférence en cache. La météo nécessite toujours le réseau si elle n'est pas manuelle.
- Relis les fiches métier, les annotations et les photos avec le groupe. Vérifie les conditions des datasets avant de redistribuer leurs images.
- Ne présente pas les heuristiques de confort comme des mesures médicales ou des vérités universelles. Elles sont des hypothèses à améliorer.
- Explique au professeur : « Nous utilisons des modèles de deep learning préentraînés : CLIP, E5 et Qwen. Le RAG apporte les références ; CP-SAT applique les contraintes. Nous n'avons pas encore entraîné ou fine-tuné un modèle. »
- Le fine-tuning, l'essayage virtuel, le calendrier externe et le lavage sont hors de cette V1. Le système complet du groupe reste à intégrer.
- Pour cinq minutes de présentation, prépare les résultats à l'avance. Lance un calcul avant ton passage si tu veux montrer une exécution en cours, puis présente les plans enregistrés, les sources, les scores et les traces.

Pour vérifier ton travail Git, sans publier :

```powershell
git branch --show-current
git status --short
git diff --stat
```

Branche attendue : `feature/bo6-planner`. Ne fais pas un pull au milieu des modifications locales sans les examiner et les sauvegarder. La publication vers GitHub reste à organiser avec ton groupe.

## 14. Les trois documents complémentaires

- [Validation locale](validation-10-octobre.md) : preuves, latences et limites des évaluations initiales.
- [Datasets et tests](datasets-et-tests.md) : sources, licences annoncées, échantillonnage, erreurs CLIP et commandes reproductibles.
- [Fiche du suivi du 15 octobre](suivi-15-octobre.md) : déroulé court pour le professeur.

Pour demain, ton premier objectif est simple : démarrer les services, ouvrir un ancien plan, comprendre ses scores, puis créer un événement avec météo manuelle. Tu pourras ensuite avancer sur les autres tests et relire le code progressivement.

## 15. Nouveauté du 11 octobre : choisir les vraies photos dans l'application

En haut du planner, « Garde-robe utilisée » propose :

- **Démonstration originale** : huit vêtements et douze tenues, illustrations du prototype.
- **Photos de produits annotées** : huit produits Fashion Product Images et dix combinaisons, avec les vraies photos téléchargées dans le cache local.

Le second catalogue contient un haut jaune, un jean bleu marine, un pantalon noir, une jupe bleu marine, deux robes, un sac noir et des baskets blanches. Les catégories et titres viennent du dataset. Les noms français sont des descriptions courtes ; les styles, occasions et températures des combinaisons sont des hypothèses manuelles, à relire avec le groupe. Les tailles restent inconnues et aucune compatibilité générale n'est revendiquée.

Choisis ce catalogue, puis teste événement, semaine ou valise avec la météo manuelle décrite au chapitre 6. Le changement de catalogue remet les exclusions à zéro pour éviter de réutiliser des identifiants de l'autre garde-robe. Une demande en cours doit être terminée avant de changer le catalogue de cette demande.

Chaque nouveau job conserve une copie de la garde-robe et de ses combinaisons au moment de sa création. Ouvrir un ancien plan restaure son catalogue. Les anciens plans du 10 octobre restent associés au catalogue original. Les URLs des photos du dataset incluent leur empreinte : une photo modifiée n'est pas affichée silencieusement à la place de celle du plan.

Les images ne sont pas copiées dans Git. Si elles manquent sur un autre PC, préparer d'abord le même échantillon :

```powershell
.\.venv\Scripts\python.exe -m scripts.evaluate_public_datasets --source products --per-class 8
.\.venv\Scripts\python.exe -m scripts.prepare_product_catalog
```

Le téléchargement et l'évaluation nécessitent le modèle CLIP installé. La préparation du catalogue conserve huit IDs sélectionnés explicitement ; elle signale une erreur si l'échantillon ne les contient plus. Ne présente pas les images comme librement redistribuables : les conditions de la source restent à vérifier avant publication.

Pour tester le nouveau catalogue avec toute la chaîne IA :

```powershell
.\.venv\Scripts\python.exe -m scripts.smoke_e2e --catalog-id products --require-ai --output artifacts/e2e_products.json
```

Pour lire l'intégration : `backend/app/planner/catalogs.py`, `data/catalogs/products.json` et `scripts/prepare_product_catalog.py`. Les huit tests ajoutés vérifient les trois modes, les exclusions par catalogue, la protection des photos, les snapshots et la compatibilité des anciens jobs.


## 16. Checklist de valise sauvegardée côté serveur

Une pièce cochée signifie « préparée pour ce voyage ». Cet état est maintenant enregistré dans PostgreSQL et séparé du résultat d'optimisation. Cocher/décocher ne relance ni les modèles IA ni CP-SAT et ne change pas les tenues proposées.

### Test depuis l'interface

1. Ouvre une valise terminée depuis « Vos derniers plans ».
2. Coche une pièce et attends le message « Checklist enregistrée sur ce PC ». Le compteur doit augmenter.
3. Recharge la page : la pièce doit rester cochée. Un redémarrage du backend ne doit pas effacer cet état.
4. Décoche-la et attends la confirmation : le compteur doit diminuer.
5. Si le backend est arrêté, le changement échoue avec une alerte ; l'interface conserve le dernier état confirmé. Redémarre le service puis réessaie.

Le changement ne s'affiche comme enregistré qu'après confirmation de l'API. Pendant la sauvegarde, les commandes de changement de plan sont désactivées. Les anciennes coches `localStorage` ne sont pas importées automatiquement : pour les anciens plans, recoche les pièces que tu as préparées. Aucun vêtement ni résultat de plan n'est supprimé.

### Tests automatiques et API

Depuis la racine du projet :

```powershell
.\.venv\Scripts\python.exe -m pytest tests/test_packing_checklist.py -q
```

Les douze cas testent persistance, idempotence, concurrence entre deux pièces, sélection de tenue sans perte de checklist, pièce inconnue, plan non terminé, mode événement/semaine, valise impossible et booléens stricts. Le contrôle complet actuel comporte 105 tests réussis, après les nouvelles fonctions du chapitre 17.

Exemple API utilisant la dernière valise réalisable de l'historique :

```powershell
$plannerApi = 'http://127.0.0.1:8000/api/planner'
$plannerHistory = Invoke-RestMethod "$plannerApi/jobs"
$packingJob = $plannerHistory.jobs | Where-Object {
    $_.status -eq 'completed' -and $_.request.mode -eq 'packing' -and
    $_.result.status -in 'optimal','feasible'
} | Select-Object -First 1
if (-not $packingJob) { throw 'Calcule une valise avant ce test.' }
$packingPiece = $packingJob.result.packing_item_ids[0]
$packingUrl = "$plannerApi/jobs/$($packingJob.id)/packing/items/$packingPiece"
Invoke-RestMethod $packingUrl -Method Put -ContentType 'application/json' -Body '{"packed":true}'
Invoke-RestMethod "$plannerApi/jobs/$($packingJob.id)" | Select-Object id,packed_item_ids
# Pour décocher la même pièce :
Invoke-RestMethod $packingUrl -Method Put -ContentType 'application/json' -Body '{"packed":false}'
```

Une pièce étrangère à la valise donne 422 ; un plan non terminé, non réalisable ou d'un autre mode donne 409. Les valeurs `true`/`false` doivent être des booléens JSON, pas des chaînes. Les changements distincts sont fusionnés dans cette V1 à un worker. Depuis un autre navigateur, recharge la page puis ouvre le plan : il n'y a pas de synchronisation en direct entre onglets.

Le test réel du 11 octobre a conservé le haut jaune coché après redémarrage du backend ; le conteneur PostgreSQL n'a pas été arrêté, avec résultat du solveur inchangé. Preuve : `artifacts/checklist_11_octobre.json`.


## 17. Calendrier, suivi, preuves, diagnostic et export

Les fonctions ajoutées ensuite sont expliquées dans [le guide des nouvelles fonctions](fonctionnalites-planner.md). Pour les essayer :

1. Ouvre une semaine enregistrée : le calendrier montre sept jours, les activités et les tenues choisies. Clique une carte pour voir ses propositions. Change une tenue : le calendrier et les répétitions doivent se mettre à jour.
2. Pendant une nouvelle demande, regarde « Votre plan, étape par étape ». Les étapes proviennent du serveur ; aucune estimation de fin n'est inventée.
3. Déplie « Preuves techniques de ce plan » : décisions des agents, outils, prompts, latences, références RAG, CLIP et solveur. Les anciens jobs indiquent explicitement les informations non enregistrées.
4. Ouvre « Diagnostic BO6 activité 1 » dans l'historique : la limite de une pièce est impossible. « Prévoir au moins 3 pièces » est une proposition vérifiée. Clique « Appliquer au formulaire » : la limite passe à trois ; aucun nouveau job n'est créé avant ton clic sur « Composer ma valise ».
5. Pour un plan avec tenues, clique « Fiche à imprimer / PDF ». La fiche reprend les tenues sélectionnées et la checklist. Utilise Ctrl+P puis « Enregistrer au format PDF » ; l'application ne crée pas automatiquement un fichier PDF.
6. Dans les preuves techniques, télécharge le JSON. Relis ce fichier avant partage : il contient la demande, les villes, les dates, les vêtements et les traces, mais pas les secrets de configuration.

Le test IA réel du diagnostic a terminé en 246,725 secondes, sans secours, avec un minimum de trois pièces prouvé pour ces activités et ces tenues candidates. Rapport : `artifacts/diagnostic_ai_11_octobre.json`. Ce scénario unique ne donne pas une moyenne de performance.

### Brancher les collègues BO1 et BO2

Le [contrat BO1/BO2](BO1-BO2-CONTRAT.md) décrit les schémas JSON, les domaines photo explicitement autorisés et l'import depuis fichiers ou API. Les modèles préentraînés ne sont pas entraînés par cet import. La connexion est testée avec des exports/HTTP simulés ; les véritables sources du groupe restent à fournir.

Après un import réussi, recharge la page : un troisième choix « Garde-robe BO1 / tenues BO2 » apparaît. La synchronisation est manuelle et les fichiers de garde-robe personnelle restent hors Git.

Pour tester uniquement ces ajouts :

```powershell
.\.venv\Scripts\python.exe -m pytest tests/test_planner_features.py tests/test_partner_catalog.py -q
```


## 18. Modifier un plan et conserver ses versions

Tout reste dans BO6 : nous utilisons des vêtements et des tenues existants. Aucun développement de reconnaissance de vêtements, génération de nouvelles combinaisons ou essayage virtuel n'est ajouté.

Dans [le planner](http://localhost:8543/planner) :

1. Ouvre un plan dans « Vos derniers plans ».
2. Clique « Modifier ce plan ». Le formulaire reprend les valeurs et la garde-robe enregistrées.
3. Modifie une date, une ville, une occasion, la météo manuelle, les styles ou les exclusions. Ajoute/retire une activité dans les limites prévues. Pour une valise, modifie aussi la limite de pièces.
4. Clique le bouton de calcul : une nouvelle version est créée, avec un nouvel identifiant. L'original reste consultable dans l'historique.
5. Le bloc « Ce qui change » compare les activités, préférences, exclusions, limite de pièces et sélections avec la version précédente au moment du recalcul. Le lien JSON permet de relire le parent complet.
6. « Annuler et revoir l’original » abandonne le brouillon sans créer de version.

Une version conserve le mode et le snapshot de garde-robe du parent ; pour changer de garde-robe ou de parcours, annule puis démarre un plan indépendant. Une modification relance météo/RAG/CLIP/agents et optimisation : elle peut prendre plusieurs minutes. Les valeurs météo manuelles sont reprises tant que tu ne les changes pas ou ne décoches pas « Saisir la météo ». La checklist d'une nouvelle valise démarre vide. Les choix manuels du parent ne sont pas verrouillés dans le nouveau calcul.

Les versions sont des branches : deux modifications du même parent donnent deux versions portant le même numéro, mais avec des identifiants distincts. Le numéro indique la profondeur depuis l'original, pas un compteur global. Le parent reste modifiable manuellement ; la comparaison enregistrée dans l'enfant garde l'état du parent au moment de la création.

### Vérifications

Depuis la racine du projet :

```powershell
.\.venv\Scripts\python.exe -m pytest tests/test_planner_revisions.py -q
.\.venv\Scripts\python.exe -m pytest -q
npm.cmd --prefix frontend run typecheck
npm.cmd --prefix frontend run build
```

Cinq nouveaux tests couvrent les variantes avec sac et identifiants différents, la pénalité exacte, la conservation du parent/catalogue, les versions suivantes, la persistance après réinitialisation du stockage, les demandes rejetées, la checklist vide et la mise à jour de la variété après sélection manuelle. Total : 105 tests Python réussis. Les tests automatisés sont sans IA réelle ; le contrôle réel est consigné séparément.

Pour observer et vérifier **la dernière version déjà lancée** avec les services IA réels, sans créer ni modifier un plan :

```powershell
.\.venv\Scripts\python.exe -m scripts.check_revision_e2e
```

Cette commande exige n8n, les deux agents sans secours et CLIP. Elle peut attendre jusqu'à dix minutes. Son rapport est `artifacts/revision_e2e_11_octobre.json`. Elle ne convient pas au mode `-DevelopmentOnly`.


Le test réel de version du 11 octobre a terminé en 301,433 secondes, sans secours IA, avec trois bases de tenue distinctes. L'original et la nouvelle version ont été relus après redémarrage du backend avec PostgreSQL. La météo était manuelle ; voir le rapport ci-dessus pour les traces et les limites.


## 19. Valise Plan B

Le planner peut maintenant préparer une seule valise pour le scénario principal et deux simulations météo manuelles. Cette fonction reste dans BO6 : elle répartit les tenues candidates et optimise les pièces à emporter.

Voir [les instructions, la démonstration et les limites de Valise Plan B](VALISE-PLAN-B.md). Dans « Ma valise », cocher « Valise Plan B — prévoir l’imprévu », ajuster les deux simulations pour chaque activité, puis lancer le calcul. Les tenues de secours, leur sélection sauvegardée et les trois scénarios figurent aussi dans la fiche imprimable.

Le dernier contrôle passe maintenant 126 tests Python (21 nouveaux pour Plan B ; les 105 précédents restent valides). Les chapitres précédents donnent les résultats historiques des étapes antérieures.
