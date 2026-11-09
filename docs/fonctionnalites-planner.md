# Nouvelles fonctions du planner — 11 octobre 2026

## Calendrier

Une semaine terminée affiche sept jours à partir de la première activité, avec au maximum deux activités par jour. Les cartes montrent les vêtements de la tenue choisie. Cliquer une activité rejoint ses propositions détaillées. Choisir une autre tenue actualise immédiatement le calendrier et le nombre de tenues distinctes/réutilisations.

La variété regroupe les tenues qui ont exactement les mêmes identifiants de hauts, bas et robes. Chaussures, couches et accessoires sont ignorés pour ce regroupement, mais restent présents dans les tenues et les contraintes météo. Chaque utilisation de la même base après la première coûte 15 points au calcul hebdomadaire. Deux variantes avec/sans sac n'évitent donc plus cette pénalité. Les anciens plans ne sont pas recalculés automatiquement : le calendrier affiche leur variété selon la nouvelle définition, mais leurs scores et leur solveur restent historiques. Une sélection manuelle reste admissible mais ne conserve pas une affirmation d'optimalité.

## Suivi du calcul et preuves

Les nouveaux jobs enregistrent l'avancement de la demande, météo, RAG, planification, CLIP et optimisation. Les décisions et incidents des agents sont enregistrés au fur et à mesure, puis consultables dans « Preuves techniques de ce plan ». Le navigateur les actualise avec le suivi du job, sans pourcentage ni estimation de fin inventés.

L'écran distingue modèle configuré, prompt utilisé, décisions JSON validées, appels d'outils tracés, réponses invalides, secours et désactivation. Il affiche l'exécution n8n, les références retrouvées, le modèle CLIP et le statut du solveur. Les temps affichés sont la somme des latences des décisions validées, hors autres traitements ; ce n'est pas la durée totale.

Les anciens jobs utilisent uniquement les preuves disponibles : le modèle LLM n'est pas attribué rétroactivement s'il n'était pas enregistré. Un calcul métier terminé ne signifie pas que l'agent LLM a fonctionné : l'état de secours/désactivation reste visible.

## Ajustements vérifiés

Une demande impossible peut contenir jusqu'à trois ajustements. Les contre-calculs restent en Python, sans nouveau LLM, avec un budget de diagnostic limité à cinq secondes (hors coût d'une opération déjà engagée). Les propositions portent sur :

- une limite de valise suffisante, présentée comme minimum uniquement si CP-SAT le prouve ;
- la réintégration d'une ou plusieurs pièces explicitement exclues, si cela permet de couvrir **toutes** les activités avec les autres contraintes inchangées.

Le diagnostic ne change ni météo, ni occasion, ni activité extérieure. Il n'affirme pas avoir trouvé tous les ajustements possibles. Certains blocages demandent d'autres vêtements et ne produisent donc aucune suggestion. Un statut `UNKNOWN` ne devient pas une impossibilité prouvée.

« Appliquer au formulaire » restaure la demande concernée avec l'ajustement choisi. Le plan initial reste dans l'historique et aucun nouveau calcul n'est lancé automatiquement. Vérifier le formulaire puis cliquer « Composer ma valise » ou le bouton correspondant.

## Export

« Fiche à imprimer / PDF » ouvre un document HTML indépendant qui reprend les tenues **sélectionnées et sauvegardées**, dates, villes, météo/provenance, références des conseils et limites. Pour un voyage, la fiche ajoute les pièces et les coches de préparation.

Dans cette fiche, utiliser Ctrl+P puis imprimer ou choisir « Enregistrer au format PDF ». Le backend ne génère pas automatiquement un fichier PDF. Une demande non terminée ou sans tenues n'est pas exportée en fiche imprimable.

« Télécharger les preuves JSON » exporte le job, sa demande, son catalogue, ses résultats, étapes, traces et checklist. Il ne contient ni les secrets de configuration ni les vecteurs de modèles. Ce fichier peut contenir les villes, dates et vêtements saisis : le relire avant partage.

## Connexion BO1/BO2

L'adaptateur et les schémas d'échange sont prêts ; le branchement aux véritables services attend leurs URLs/exports. Voir [le contrat et les commandes](BO1-BO2-CONTRAT.md). Une synchronisation validée ajoute un troisième catalogue, avec photos locales encodables par CLIP. Les tests actuels utilisent des services simulés, clairement distingués des services du groupe.

## Validation du 11 octobre

Les 105 tests Python passent. TypeScript et le build Vite sont validés. Les tests couvrent aussi les diagnostics vérifiés, l'avancement consultable avant fin du job, l'échappement de la fiche imprimable, les exports, l'adaptateur et les photos BO1.

Dans le navigateur : calendrier actualisé après changement de tenue, répétition identique signalée, fiche imprimable avec dix photos chargées, suivi pendant une exécution IA, puis bouton d'ajustement passant la limite de une à trois pièces sans lancer de demande.

Un nouveau test IA réel a donné une demande de valise impossible à une pièce, avec suggestion de trois pièces minimum. Il a terminé en **246,725 secondes**, avec n8n, les deux agents, RAG et CLIP, sans secours. Toutes les étapes et leurs transitions ont été observées via l'API. Un seul scénario est mesuré ; ce n'est pas une moyenne de performance. Rapport : `artifacts/diagnostic_ai_11_octobre.json`.

Vérifications d'interface consignées dans `artifacts/planner_features_ui_11_octobre.json`. Captures : `artifacts/planner-week-calendar.jpg`, `artifacts/planner-live-progress.jpg`, `artifacts/planner-verified-diagnostic.jpg`, `artifacts/planner-print-view.jpg`, `artifacts/planner-agent-evidence.jpg`.

Commandes de contrôle depuis la racine :

```powershell
.\.venv\Scripts\python.exe -m pytest -q
npm.cmd --prefix frontend run typecheck
npm.cmd --prefix frontend run build
```


## Variété et modifications BO6

La nouvelle définition de variété ci-dessus est utilisée par CP-SAT et le calendrier. Le résultat hebdomadaire conserve `variety` avec la définition `main_garment_ids_v1`, le nombre de bases distinctes, les réutilisations et la pénalité. Une sélection manuelle recalcule cette statistique sans rétablir l'optimalité.

« Modifier ce plan » ouvre un brouillon et lance, après validation du formulaire, `POST /api/planner/jobs/{id}/revisions`. La route accepte le même contrat que la création, impose le même mode/catalogue, conserve le snapshot du parent et enregistre un lien parent/original, un numéro et l'état de référence. Elle rejette un parent encore en cours. Résultats, traces et checklist sont recalculés séparément ; l'original est conservé. « Appliquer au formulaire » sur un diagnostic prépare également une version liée au plan impossible.

Voir le chapitre 18 du [guide](GUIDE-LECTURE-ET-TESTS.md) pour la procédure et les limites. Le contrôle Python couvre maintenant 105 tests, dont cinq nouveaux sur variété et versions.


Un recalcul lancé depuis React a été vérifié avec les services réels : version 2 du planning produits, modification d'une activité de Tunis à Paris, **301,433 secondes**, deux agents sans secours ni réponse invalide, RAG et CLIP présents. CP-SAT retourne une solution optimale avec trois bases distinctes et aucune réutilisation, contre une seule base dans la sélection manuelle du parent. Deux sélections changent. Le parent reste identique, et les deux versions survivent à un redémarrage réel du backend, avec relecture depuis PostgreSQL. Rapport : `artifacts/revision_e2e_11_octobre.json` ; capture : `artifacts/planner-revision-comparison.png`. La météo de ce test reste manuelle à 22 °C : ce scénario valide les versions, pas des prévisions réelles pour Paris. Ce temps est celui d'un seul scénario.
