# BO6 — réduction du temps d’attente

## Validation terminée le 14 octobre

Les trois parcours ont été exécutés avec **n8n, Ollama/Qwen, E5/Qdrant, CLIP et PostgreSQL réels**, sans secours ni réponse invalide. Les 150 tests Python passent (37,49 s), ainsi que TypeScript et le build frontend.

| Parcours | Avant | Après v6 | Réduction observée |
|---|---:|---:|---:|
| Événement | 179,483 s | 126,149 s | 29,72 % |
| Semaine | 246,909 s | 161,265 s | 34,69 % |
| Valise | 209,398 s | 165,228 s | 21,09 % |

Les demandes et catalogues sont identiques. Les contraintes, scores, propositions, sélections calculées, variété et pièces de valise sont identiques à la référence. Les sélections manuelles restent sauvegardables. Les résumés complets correspondent aux formulations factuelles autorisées et distinguent correctement la météo manuelle.

**Limites de la comparaison :** une seule observation par mode, sans répétition ni randomisation ; référence collectée avant un redémarrage Windows. E5 et CLIP ont été préchargés dans le processus avant la mesure v6 et Ollama était déjà chargé ; ses compteurs confirment l’absence de chargement initial significatif. La météo est manuelle, donc ce test ne mesure pas la latence réseau Open-Meteo. Les passages RAG peuvent changer ; Recall@5 n’a pas été réévalué ici. Les nouveaux résumés sont factuels et contrôlés, pas des descriptions stylistiques libres. Le mode Plan B v6 est couvert par les tests avec fixtures ; il n’est pas inclus dans ces trois chronométrages réels.

## Services rétablis et plans préservés

Le redémarrage Windows effectué par l’utilisateur a débloqué WSL. Le port 55432 se trouvait ensuite dans une plage réservée par Windows. PostgreSQL utilise maintenant **127.0.0.1:15432**, configurable via `POSTGRES_PORT` et le port de `DATABASE_URL` dans `.env`. Le conteneur a été recréé avec **le même volume**, sans suppression de données. Les 27 plans déjà présents, dont les exemples tunisiens, ont été relus par l’API.

L’interface de cette session est **http://localhost:8443/planner**, l’API **http://localhost:8000/docs**. Le lanceur frontend conserve son défaut 8543 ; utiliser `scripts/start-frontend.ps1 -Port 8443` pour retrouver le port ouvert dans le navigateur. Dans « Vos derniers plans », « Afficher tous mes plans » permet de retrouver les démonstrations après les nombreux essais techniques.

## Rapports et erreurs conservés

- Référence réelle : `artifacts/latency-before.json`.
- Résultats v6 : `artifacts/latency-after-v6.json`.
- Comparaison et contrôles : `artifacts/latency-comparison-v6.json` (statut `passed`).
- État de reprise : `artifacts/latency-validation-status.json`.
- Contrôle visuel : `artifacts/planner-performance-v6.png`.
- Les alias `latency-after.json` et `latency-comparison.json` contiennent la dernière version validée ; les anciens rapports interrompus sont conservés avec le suffixe `-interrupted`.

L’essai de chauffe v4 (`artifacts/latency-warmup.json`, 327,444 s, modèles initialement froids) a inventé une prévision pour une météo manuelle, des accessoires et une phrase tronquée. La v5 a encore produit « tenue légère » / « activités courtes » sans preuve, puis « trois pièces » dans un planning hebdomadaire qui ne donnait pas ce compteur. Les essais sont conservés dans `artifacts/latency-warmup-v5.json`, `artifacts/latency-v5-observed.json` et `artifacts/latency-v5-week-observed.json` ; ils ne sont pas présentés comme des résultats validés.

La v6 impose une sélection parmi des formulations factuelles calculées par Python, avec validation après réception. Le modèle choisit réellement sa formulation et sa décision finale, mais ne peut plus improviser une description de vêtement. Les noms, photos et explications détaillées de chaque tenue restent fournis par le moteur. La bibliothèque `prompts/README.md` décrit ces itérations.

L’inspection **hors ligne** `artifacts/latency-prompt-payloads-v6.json` compare uniquement la construction des messages et schémas JSON, sur des faits enregistrés, avec des réponses contrôlées et **sans inférence LLM**. Le volume en caractères baisse de 22,28–24,55 % pour Contexte et 52,41–58,20 % pour Planification. Ces pourcentages ne sont pas des tokens exacts ni des mesures de vitesse.

## Changements

Les prompts Contexte v6 / Planification v6 conservent deux agents, quatre décisions LLM en parcours normal, les outils Python, RAG, CLIP et n8n. Les deux appels initiaux sélectionnent l’outil autorisé ; les deux appels finaux expliquent les faits. Aucune réponse générée ni aucun résultat de plan n’est mis en cache pour simuler un gain.

L’agent Planification reçoit les documents au moment de l’explication, plutôt que lors du choix d’un outil déjà imposé par le mode. Les messages sont sérialisés sans espaces inutiles. La réponse finale doit reprendre exactement une formulation factuelle autorisée par le schéma ; le client rejette les autres réponses, avec une seule correction possible. Les traces et l’interface identifient explicitement ce mode contrôlé. Au retour d’outil, chaque agent reçoit les faits nécessaires à sa tâche : les météos et passages retrouvés pour Contexte ; les compteurs calculés, contraintes, variété et couverture pour Planification. Le résumé global ne décrit plus des vêtements dont le LLM ne connaît que les identifiants. La demande et les tenues complètes restent enregistrées et affichées par Python/React. Les instructions v2/v3 restent versionnées pour la comparaison et le retour arrière.

## Mesures

Dans un nouveau résultat, ouvrir **Preuves techniques de ce plan → Où passe le temps ?**. Les cinq durées sont : modèle de langage, météo, RAG, CLIP, classement/optimisation. Les tentatives invalides ou échouées sont comptées. Les étapes parentes ne sont pas additionnées aux étapes enfants. L’attente en file, le transport n8n et la sauvegarde sont exclus de ces cinq compteurs ; ils restent inclus dans la durée totale mesurée par le script de bout en bout.

Les traces `llm_attempt` conservent les compteurs numériques retournés par Ollama : chargement, lecture du prompt, génération et tokens. Les durées Ollama sont en **nanosecondes** ; `latency_seconds` est en secondes et couvre l’appel HTTP. Ces durées sont imbriquées : ne pas les additionner. Les anciens plans ne reçoivent pas de mesures inventées.

## Reproduire

Avec le backend démarré, la commande suivante vérifie les trois parcours et conserve les résultats :

```powershell
.venv\Scripts\python.exe -m scripts.smoke_e2e --catalog-id products --require-ai --output artifacts/latency-new-run.json
```

Pour une comparaison contrôlée, utiliser le même ordinateur, modèle, catalogue et les mêmes demandes. Éviter les autres calculs lourds ; distinguer le premier chargement des modèles et les exécutions suivantes. Les rapports actuels sont des observations locales, pas un benchmark statistique.

Dans le terminal backend, `PLANNER_COMPACT_PROMPTS=false` restaure les prompts et messages v2/v3. Après redémarrage sans calcul en cours :

```powershell
.venv\Scripts\python.exe -m scripts.smoke_e2e --catalog-id products --require-ai --output artifacts/latency-reference-new.json
```

Revenir à `PLANNER_COMPACT_PROMPTS=true`, redémarrer le backend sans calcul en cours, puis rejouer **exactement** les demandes de référence :

```powershell
.venv\Scripts\python.exe -m scripts.smoke_e2e --catalog-id products --require-ai --baseline artifacts/latency-reference-new.json --output artifacts/latency-compact-new.json
.venv\Scripts\python.exe -m scripts.compare_latency artifacts/latency-reference-new.json artifacts/latency-compact-new.json --output artifacts/latency-comparison-new.json
```

Comparer les contraintes, scores, sélections et pièces, puis relire les explications et sources. Le script distingue ces contrôles : une identité des calculs métier ne prouve pas, à elle seule, une identité de qualité linguistique ou de pertinence RAG. La météo est manuelle dans ce test pour stabiliser les entrées ; la latence réseau Open-Meteo n’y est donc pas évaluée. Pour conclure à un gain robuste, répéter et alterner les profils après échauffement, puis comparer médiane et dispersion.
