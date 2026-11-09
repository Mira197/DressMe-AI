# Avancée du 11 octobre : catalogue de vraies photos

Le planner permet maintenant de choisir entre le catalogue original (8 vêtements, 12 combinaisons) et une capsule de produits du dataset (8 vêtements, 10 combinaisons). Aucun téléchargement n'est lancé pendant le parcours utilisateur : les photos sont servies depuis le cache local existant.

## Comportement ajouté

- Le sélecteur « Garde-robe utilisée » change les pièces affichées et les tenues candidates. Les exclusions sont remises à zéro au changement de catalogue.
- Les jobs acceptent `catalog_id = demo | products`, avec `demo` par défaut pour préserver les anciens clients.
- La garde-robe et les tenues sont enregistrées avec le job dans une transaction. Le résultat utilise cette copie, même si le catalogue est ensuite modifié.
- Les anciens jobs sans snapshot continuent à utiliser le catalogue original. Ouvrir un historique restaure le bon catalogue dans le formulaire et les résultats.
- Seules les huit photos explicitement référencées sont servies par l'API. Leur empreinte SHA-256 est vérifiée ; une photo manquante ou modifiée donne une erreur explicite. Les URLs incluent l'empreinte attendue pour éviter une substitution silencieuse dans l'historique.
- Un catalogue dont les photos manquent apparaît indisponible. Aucune valeur de chemin de fichier n'est acceptée depuis la demande utilisateur.

## Vérifications

Le contrôle du catalogue a donné 67 tests Python réussis, dont huit nouveaux tests : choix et photos, trois modes, exclusions propres au catalogue, indépendance du snapshot après modification, erreurs de photos et anciens jobs. Le contrôle après ajout de la checklist persistante donne 79 tests réussis. Les nouvelles fonctions ajoutées ensuite portent le total à 100 : voir [leur validation](fonctionnalites-planner.md). TypeScript et build Vite passent.

Les huit vraies photos ont été vérifiées dans le navigateur : elles se chargent correctement. Le changement de catalogue remet les exclusions à zéro. Un ancien plan restaure le catalogue original. Capture : `artifacts/planner-products-catalog.jpg`.

Le test réel des trois modes est terminé avec succès, sans repli d'agent. Il a été lancé avec :

```powershell
.\.venv\Scripts\python.exe -m scripts.smoke_e2e --catalog-id products --require-ai --output artifacts/e2e_products_11_octobre.json
```

Le rapport `artifacts/e2e_products_11_octobre.json` indique `status: complete`. Chaque parcours contient une exécution n8n, une décision finale valide des deux agents, des passages RAG et des scores CLIP calculés sur les photos. Aucune alerte ni utilisation du mode secours n'a été relevée.

| Parcours | Durée mesurée sur ce PC | Résultat |
|---|---:|---|
| Événement | 252,800 s | Trois propositions ; sélection d'une alternative sauvegardée |
| Semaine | 214,093 s | Trois activités couvertes |
| Valise | 216,117 s | Trois activités couvertes avec trois pièces ; solution optimale |

Ces durées portent sur un seul essai par mode, avec météo manuelle à 22 °C et préférences décontracté/minimaliste. Elles ne constituent pas une moyenne de performance. Les annotations du catalogue déterminent les tenues admissibles ; l'optimalité de la valise concerne ces contraintes et ces candidates.

La capture `artifacts/planner-products-result.jpg` montre les propositions, les photos réelles, le détail du score et le choix enregistré.

Après redémarrage du backend, les trois demandes ont été relues depuis PostgreSQL. Leurs catalogues, résultats (dont la sélection manuelle), demandes et traces sont identiques aux valeurs avant redémarrage. Preuve : `artifacts/persistence_products_11_octobre.json`. Les photos restent dans le cache local : le snapshot conserve les métadonnées et empreintes, sans archiver les fichiers image.

## Checklist de valise persistante

La préparation des pièces est maintenant enregistrée dans PostgreSQL avec le job, au lieu de dépendre uniquement du stockage du navigateur. L'API `PUT /api/planner/jobs/{id}/packing/items/{item_id}` reçoit `{ "packed": true }` ou `{ "packed": false }`. Elle modifie une pièce à la fois, fusionne les changements concurrents et refuse une pièce absente de la valise ou un plan non réalisable/non terminé. Les booléens doivent être réels, pas des chaînes de caractères.

L'interface confirme l'enregistrement avant de changer la coche. Pendant cette demande, les commandes susceptibles de changer de plan sont désactivées. En cas de panne, une alerte apparaît et le dernier état confirmé reste affiché. La checklist est séparée des résultats du solveur : elle ne change ni les tenues, ni le nombre de pièces, ni l'optimalité.

Douze nouveaux cas portent sur la checklist. Un test réel depuis React a coché le haut jaune dans la valise produits, confirmé sa sauvegarde, puis tenté de le décocher avec le backend arrêté : l'erreur a été affichée et l'état confirmé conservé. Après redémarrage, PostgreSQL conserve la pièce cochée et le résultat du solveur identique. Preuve : `artifacts/checklist_11_octobre.json` ; capture finale : `artifacts/planner-checklist-persisted.jpg`.

Les anciennes coches conservées uniquement dans le navigateur ne sont pas importées automatiquement. Pour les anciens plans, la checklist serveur commence vide ; les pièces restent disponibles pour être cochées. Dans un autre navigateur, ouvrir le plan depuis l'historique après chargement/rechargement de la page ; il n'y a pas de synchronisation en direct entre onglets. Cette V1 conserve un seul worker API.

## Limites

Les photos, les catégories et les titres proviennent du dataset. Les noms français, styles, occasions et plages de température sont des annotations de prototype à relire. Les tailles sont inconnues. Ces dix combinaisons ne sont pas des tenues validées par un dataset de compatibilité. Les résultats des expériences de classification du 10 octobre ne sont pas une mesure de qualité de cette nouvelle capsule.

Les images restent ignorées par Git et les conditions de redistribution de leur source sont à vérifier avant publication. La préparation reproductible est `python -m scripts.prepare_product_catalog` après téléchargement de l'échantillon produits.

Le [guide détaillé](GUIDE-LECTURE-ET-TESTS.md), chapitre 15, explique les commandes et les tests manuels.
