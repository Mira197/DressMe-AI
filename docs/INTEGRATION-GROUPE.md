# Intégration du groupe

Recommandation : désigner un dépôt d’intégration commun et un responsable des fusions, puis brancher les fonctionnalités par petits changements. Conserver les services fonctionnels existants pendant les premiers échanges.

## Préparer chaque module

Chaque responsable fournit le dépôt et le commit de référence, son BO/DSO, les commandes de lancement, ports, variables attendues sans secrets, dépendances, endpoints, un exemple réel anonymisé de requête/réponse et les limites connues. Écrire une table des propriétaires des modules et des données.

Créer un point de sauvegarde Git relu avant les fusions : ce dossier contient encore beaucoup de fichiers modifiés ou non suivis. Ne pas ajouter automatiquement tous les fichiers ; exclure secrets, caches, photos personnelles et poids des modèles.

## Commencer par BO1 → BO2 → BO6

Réutiliser `docs/BO1-BO2-CONTRAT.md`, `data/contracts/bo1-wardrobe.schema.json`, `data/contracts/bo2-outfits.schema.json` et `scripts/import_partner_catalog.py`. Vérifier les schémas contre les exemples réels des collègues ; ajouter un adaptateur lorsque leurs noms de champs diffèrent. Conserver leurs identifiants : BO2 doit référencer les identifiants de vêtements BO1.

Première étape : importer deux exports réels et vérifier un événement, une semaine, une réparation et une valise. Ensuite seulement passer aux endpoints HTTP réels. L’adaptateur actuel importe un snapshot ; il ne synchronise pas les disponibilités en direct.

## Préparer l’application commune

Choisir l’identité utilisateur commune et la manière de transmettre son autorisation à chaque service. BO6 est actuellement une V1 pour un utilisateur local : une connexion distante ou un écran de login ne suffisent pas à isoler les plans et catalogues entre utilisateurs. Prévoir cette isolation avant une utilisation partagée.

Décider ensemble des routes, du traitement des erreurs, des dates, unités, formats de photos et occasions. Choisir une seule navigation et une configuration des URLs. Éviter plusieurs copies de la même garde-robe et plusieurs orchestrateurs pour le même parcours. Relier l’orchestrateur global au planner via l’API de jobs asynchrones existante ; un seul composant doit déclencher chaque calcul.

## Travailler avec Codex

Utiliser une branche par connexion et une revue avant fusion. Garder les modifications des services indépendantes. Le fichier `AGENTS.md` du dépôt commun doit préciser les propriétaires, commandes de validation, contrats et conventions ; le faire valider par le groupe.

Prompt conseillé :

> Lis les contrats et les exemples des modules BO1, BO2 et BO6. Compare leurs entrées/sorties et présente les incompatibilités avec les fichiers concernés. Implémente uniquement l’adaptateur BO1/BO2 vers BO6, en conservant les identifiants, les responsabilités des modules et les données existantes. Valide le parcours avec les exemples réels, documente les limites et prépare un changement facile à relire. Demande une décision uniquement si un contrat métier manque.

Critère avant fusion : démarrage documenté, données d’un même utilisateur cohérentes, parcours réel terminé, erreur de service gérée, historique préservé, secrets absents du diff.

Référence Codex : https://developers.openai.com/cookbook/examples/codex/iterating-development-workflows-with-codex
