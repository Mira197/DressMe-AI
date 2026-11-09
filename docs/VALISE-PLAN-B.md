# Valise Plan B — BO6

Une seule valise est préparée avant le départ. Après observation de la météo, on choisit une tenue parmi celles prévues pour le scénario concerné. Les vêtements et tenues restent des candidats existants : aucune génération de tenue, reconnaissance de vêtement ou modification des autres BO/DSO n'est ajoutée.

## Utilisation

1. Ouvrir http://localhost:8543/planner et choisir « Ma valise ».
2. Renseigner les activités, la météo principale et le nombre maximal de pièces.
3. Cocher « Valise Plan B — prévoir l’imprévu ».
4. Ajuster les simulations « Temps plus froid » et « Temps pluvieux » pour **chaque activité**. Les exemples initiaux sont 8 °C / pluie 0 % / vent 20 km/h, et 20 °C / pluie 80 % / vent 25 km/h. Ce sont des valeurs de démonstration, pas des prévisions.
5. Lancer « Composer ma valise » et attendre le résultat. Les étapes montrent les services réellement utilisés.
6. Lire la comparaison : valise minimale pour le seul scénario principal, puis valise commune aux trois scénarios. Seule la liste de la valise commune est à préparer/cocher.
7. Examiner les deux scénarios alternatifs. Le menu « Tenue de secours » permet de changer un choix parmi les tenues admissibles contenues dans la valise. Le choix est sauvegardé ; il ne conserve pas une affirmation d'optimalité.
8. La fiche imprimable reprend les trois scénarios et les choix sauvegardés. L'export JSON conserve météo, résultats, comparaisons, solver et traces. « Modifier ce plan » conserve aussi les simulations dans une nouvelle version.

## Démonstration reproductible

Choisir « Démonstration originale », trois activités sur trois jours (université, travail, dîner), toutes à l'intérieur. Météo principale manuelle : 22 °C, pluie 10 %, vent 10 km/h. Garder les simulations par défaut et une limite de 8 pièces. Les métadonnées et photos de cette garde-robe sont des fixtures de démonstration ; elles ne constituent pas des annotations visuellement vérifiées.

Dans les tests métier sans CLIP, la valise principale utilise 3 pièces et la valise commune 6, pour couvrir les neuf couples activité/scénario. Le résultat réel avec CLIP peut départager les tenues autrement ; les contraintes et les minima restent vérifiés par le solveur.

Pour montrer un blocage, activer « Activité à l’extérieur » pour une activité. Le scénario pluvieux a une probabilité hypothétique de pluie de 80 % ; aucun candidat actuel n'est annoté imperméable. Le résultat doit indiquer le blocage, sans valise commune ni protection inventée. Une comparaison principale réalisable ne devient pas une solution aux trois scénarios.

Avec une limite de 3 pièces et des activités intérieures, le scénario froid peut rendre la valise commune impossible. Le diagnostic peut proposer une limite suffisante, vérifiée sur **tous** les scénarios. Appliquer la suggestion prépare une nouvelle version ; le calcul ne démarre qu'après validation du formulaire.

## Règles et limites

- Deux simulations manuelles complètes sont ajoutées au scénario principal. Elles ne possèdent aucune probabilité de réalisation ; le champ « pluie % » décrit la météo supposée dans le scénario.
- La température de chaque scénario doit être comprise dans la plage de confort annotée de la tenue, même pour les activités intérieures. Cette contrainte supplémentaire est propre au mode Plan B. Le mode valise ordinaire garde son comportement précédent.
- Les occasions, exclusions, disponibilités et protections météo restent vérifiées. Ces annotations sont des heuristiques indicatives, pas des garanties de sécurité ou de confort réel.
- CP-SAT impose une tenue par activité/scénario et une seule union de pièces sous la limite. Il minimise d'abord les pièces distinctes, puis maximise la somme des scores des trois scénarios à nombre de pièces fixé. Les scénarios ont le même poids dans cette somme ; ce poids n'est pas une probabilité.
- La comparaison principale est calculée avec les mêmes filtres Plan B. Ce n'est donc pas une comparaison de performance avec le mode valise ordinaire, dont les contraintes thermiques sont différentes.
- « Couverture » est un nombre de couples activité/scénario admissibles, jamais une chance de réussite dans la météo réelle. La valise principale peut couvrir certains autres scénarios avec les pièces présentes ; ce nombre est calculé par vérification des candidats.
- `OPTIMAL` signifie minimum de pièces et départage par score prouvés pour les candidats et scénarios listés. `FEASIBLE` signifie solution trouvée sans preuve complète d'optimalité ; `UNKNOWN` signifie calcul non abouti. Aucun résultat partiel n'est présenté comme une valise commune.
- La comparaison principale dispose d'au plus une seconde par étape d'optimisation ; la valise commune utilise le délai habituel de cinq secondes par étape. Les diagnostics restent bornés séparément. Le LLM, RAG et CLIP dominent souvent la durée sur ce PC.
- RAG reste interrogé pour le contexte principal ; CLIP utilise les photos avec les occasions et styles de chaque activité. Les scores visuels sont réutilisés entre scénarios, car ce traitement ne modélise pas la météo. Les scores météo sont recalculés par scénario.
- Pas d'API météo d'ensemble dans cette V1, pas d'apprentissage d'un modèle météo, pas de gestion de lavage. Les simulations sont manuelles et identifiées comme telles. Toute connexion future aux prévisions d'ensemble demandera une validation supplémentaire.

## Contrat et stockage

La route publique reste `POST /api/planner/jobs` avec `mode = packing`. `packing_scenarios` contient exactement deux éléments si Plan B est activé, sinon la liste est absente ou vide. Chaque élément possède `id`, `label`, `weather_by_event`. Ce dernier est une table des IDs d'activités vers `{temperature_c, rain_probability, wind_kph}`. IDs uniques et couverture exacte des activités sont obligatoires ; `primary` est réservé.

Le résultat `plan_b` contient les scénarios, leurs alternatives et météos, la disponibilité des candidats, la valise principale de comparaison, les nombres de couples couverts et les pièces ajoutées/remplacées. Les sélections utilisent la route existante avec un `scenario_id` optionnel (`primary` par défaut). Toutes les options proposées utilisent les pièces de la valise commune ; la checklist reste séparée du calcul.

L'agent Planification utilise `prompts/planning.v3.md` pour Plan B et conserve v2 pour les autres demandes. Une trace `robust_packing` contient le nombre de scénarios, couverture et statut du solveur. Les nouveaux champs sont conservés dans le payload PostgreSQL existant, sans migration destructive.

## Commandes de vérification

Depuis `C:\Users\Lenovo\Documents\DressMeAI`, avec l'environnement installé :

```powershell
.\.venv\Scripts\python.exe -m pytest tests/test_plan_b.py -q
.\.venv\Scripts\python.exe -m pytest -q
npm.cmd --prefix frontend run typecheck
npm.cmd --prefix frontend run build
```

21 nouveaux cas automatisés portent sur l'union exacte des pièces, toutes les activités/scénarios, le minimum et score comparés à une énumération exhaustive, les blocages pluie/froid/occasion/exclusion/disponibilité, la limite impossible, les diagnostics, le délai dépassé, la validation des contrats, les faits fournis au LLM, les sélections, checklist, export/impression, versions, échappement et persistance. Total actuel : 126 tests Python réussis. Ces tests utilisent des services IA désactivés ou des fixtures et ne remplacent pas le contrôle avec les modèles réels.

Après avoir lancé un Plan B dans React, vérifier la dernière demande Plan B **sans en créer ni en modifier** :

```powershell
.\.venv\Scripts\python.exe -m scripts.check_plan_b_e2e
```

Ce contrôle attend jusqu'à dix minutes, exige un résultat réalisable et n8n/RAG/CLIP ainsi que les deux agents sans secours. Il écrit `artifacts/plan_b_e2e_11_octobre.json`. Il ne convient pas au mode `-DevelopmentOnly` ou à un scénario volontairement impossible.


## Contrôle réel — première limite insuffisante

Le premier lancement depuis React avait repris la limite de 5 pièces du formulaire précédent. Il a terminé avec n8n, RAG, CLIP et les agents v2/v3 sans secours ni réponse invalide. Le résultat confirme une valise principale de 3 pièces couvrant 6 des 9 couples activité/scénario, mais aucune valise commune sous 5 pièces. Le diagnostic a prouvé un minimum de 6 pièces pour les trois scénarios. Le bouton « Appliquer au formulaire » a repris les deux simulations, porté la limite à 6 et préparé une nouvelle version liée au plan impossible. Rapport : `artifacts/plan_b_cap_failure_11_octobre.json`.

Avec le catalogue de vrais produits, la simulation à 8 °C n'est pas couverte par les plages annotées actuelles. Cela doit être présenté comme un blocage, sans inventer un manteau. Pour un essai réalisable avec ce catalogue, tester des températures présentes dans ses annotations, par exemple 22 °C / 18 °C / 20 °C, avec des activités intérieures ; une valise commune peut alors avoir le même nombre de pièces que la comparaison principale.


## Contrôle réel — valise commune

La nouvelle version avec limite de 6 pièces a terminé en **340,896 secondes**, avec les deux agents sans secours ni réponse invalide, RAG, CLIP et n8n. CP-SAT prouve une valise commune de 6 pièces pour les 9 couples activité/scénario, contre 3 pièces et 6 couples couverts dans la comparaison principale. Rapport initial : `artifacts/plan_b_e2e_11_octobre.json`. Cette durée concerne un seul scénario de démonstration, pas une moyenne.

Depuis React, la tenue de secours du scénario pluvieux pour le cours a été remplacée par « Chemise et pantalon », puis le sac a été coché. Le résultat est alors réalisable avec sélection manuelle, sans affirmation d'optimalité pour ce choix. La fiche imprimable contient neuf tenues et ses 38 images étaient chargées ; les photos restent les illustrations de la garde-robe de démonstration. Après redémarrage du backend, PostgreSQL conserve intégralement les deux versions, les simulations, la comparaison, le choix de secours et la checklist. Rapport : `artifacts/plan_b_ui_11_octobre.json`. Capture : `artifacts/planner-plan-b-comparison.png`.
