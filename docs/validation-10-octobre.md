# Validation locale du 10 octobre 2026

## Résultat

Les trois parcours ont terminé avec FastAPI, PostgreSQL, le workflow n8n publié, Qwen2.5:3b dans Ollama, E5/Qdrant et CLIP réels. Le contrôle strict `scripts/smoke_e2e.py --require-ai` exige les deux agents, une exécution n8n identifiée, des passages RAG et des scores visuels calculés, sans repli IA.

| Parcours | Temps total mesuré | Résultat |
|---|---:|---|
| Événement | 376,561 s | Trois propositions ; sélection enregistrée |
| Semaine | 420,082 s | Trois activités couvertes |
| Valise | 342,243 s | Trois activités couvertes avec trois vêtements sur cinq autorisés |

Ces essais utilisent une météo manuelle explicitement signalée. Un appel Open-Meteo distinct a retrouvé les prévisions pour Caluire-et-Cuire ; « Tunis » a déclenché une demande de précision parce que le géocodage était ambigu. Les rapports sont dans `artifacts/e2e_report.json`, `weather_forecast_check.json` et `weather_check.json`.

Après arrêt puis redémarrage du backend, les deux jobs contrôlés étaient intégralement identiques, y compris les résultats et la sélection enregistrée : `artifacts/persistence_check.json`. Le rechargement de React conserve aussi la tenue choisie.

## Évaluations réellement exécutées

| Évaluation | Résultat | Portée |
|---|---|---|
| RAG, fenêtres 250 tokens / chevauchement 40 | Recall@5 : 0,975 | 20 questions annotées de démonstration |
| RAG, paragraphes ≤250 tokens | Recall@5 : 1,000 | Même jeu ; cinq passages retrouvés |
| Classement sans CLIP | Recall@3 : 0,8333 ; NDCG@3 : 0,8704 | Dix scénarios |
| Classement avec CLIP | Recall@3 : 0,8667 ; NDCG@3 : 0,8939 | Aucun changement du premier choix |
| Agent Contexte v1 / v2 | Décision valide : 100 % / 100 % ; moyenne 25,030 / 23,309 s | Deux cas par version |
| Agent Planification v1 / v2 | Décision valide : 100 % / 100 % ; moyenne 41,227 / 29,112 s | Deux cas par version |

Les huit appels de comparaison des prompts évaluent seulement la première décision d'outil, avec les mêmes paramètres et un enum d'action non contraint. Le runtime ajoute une grammaire JSON limitant l'action à l'étape et les citations aux fiches retrouvées. La petite taille du jeu et les variations de latence ne permettent pas de conclure à une amélioration générale des prompts.

Les fiches et annotations restent à relire par le groupe. Les fiches courtes produisent 20 chunks en fenêtres et 40 par paragraphes : ce corpus n'exerce pas réellement le chevauchement des longues fenêtres. Les photos existantes sont des illustrations parfois composées de scènes ; les calculs CLIP sont réels, mais leur pertinence pour chaque vêtement reste à valider avec de vraies photos annotées.

Rapports : `artifacts/rag_evaluation.json`, `ranking_evaluation.json`, `agent_evaluation.json`, `ai_preparation.json`. E5 produit 384 dimensions et CLIP 512 ; les vecteurs sont séparés.

## Vérifications de code et d'interface

- 59 tests métier, API, persistance, erreurs et contrôle des agents réussis.
- TypeScript et build Vite réussis.
- Interface vérifiée pour événement, semaine, valise, sélection, checklist, sources, scores et impossibilité de valise.
- Captures IA : `artifacts/planner-event-ai.jpg` et `artifacts/planner-packing-ai.jpg`. Les captures suffixées `development` concernent le mode de développement sans IA et ne constituent pas des preuves du workflow IA.

## Environnement et limites pour le suivi

Docker et le cache Hugging Face global ont été déplacés vers `F:\DressMeInfrastructure` avec accord de l'utilisateur, en conservant les données des autres projets. Les chemins initiaux pointent vers F par jonctions NTFS. Le cache des nouveaux modèles DressMe est `F:\DressMeInfrastructure\AI\dressme-models`. Environ 100 Gio ont été libérés sur C lors de la vérification après transfert.

Le modèle Ollama fonctionne sur CPU. Prévoir environ six à sept minutes pour une nouvelle demande complète sur cette machine. Pour une présentation de cinq minutes, ouvrir les résultats déjà enregistrés et montrer les traces ; lancer une nouvelle demande avant le passage. Le backend reste accessible sur le port 8000 et React sur 8543.

Après préparation des modèles, `HF_HUB_OFFLINE=true` et `TRANSFORMERS_OFFLINE=true` évitent les nouvelles vérifications distantes des caches. Open-Meteo utilise toujours le réseau. Ces options doivent être désactivées pour télécharger un modèle manquant.

La clé Qdrant présente auparavant dans le fichier d'exemple a été remplacée par un placeholder. Son propriétaire doit la révoquer si elle est encore active ; le remplacement ne l'efface pas de l'historique Git.
