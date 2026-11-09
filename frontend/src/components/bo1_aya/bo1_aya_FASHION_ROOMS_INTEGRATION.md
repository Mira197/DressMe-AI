# My Fashion Rooms — intégration BO1

## Périmètre

Le prototype HTML/CSS/JS et son plan d’origine sont conservés intacts. La section « Mes collections » est accessible sous le libellé « My Fashion Rooms ». Aucune autre refonte de navigation : Mon dressing, les options Galerie/Immersion/Insights, l’ajout et l’instance de chat restent en place.

Le CSS du prototype a été transposé sous le préfixe `.bo1-rooms`, avec un nom de keyframes propre au BO1. Les portants, la coiffeuse, les niches et les vitrines restent des décors illustratifs. Seules les photographies des articles actifs associés à un classement serveur consommé apparaissent comme produits.

## Correspondance

- Wardrobe : Knit & Tops, Denim & Bottoms, Dress Avenue, Outerwear Lab, Sport Corner.
- Beauty : Perfume Bar, Makeup Artist Studio, Skincare Spa, Nail Bar, Hair Accessories.
- Sneaker : Sneaker Station, Shoe Gallery.
- Accessories : Bag Boutique, Jewelry Box, Watch & Shades.

Les univers Wardrobe Studio et Vanity Lounge ne sont pas changés. Aucun classement automatique ne découle de la navigation ou d’un clic sur une étagère.

## Réutilisation et sécurité

- Même `useBO1AyaFashionUniverse` et sept méthodes API Fashion ; cache 60 secondes, concurrence maximale de trois lectures, abort et invalidation existants inchangés.
- `bo1_aya_FashionUniverse.tsx` conserve la préparation/reprise et les confirmations structurées. Pas de nouvelle route ni de logique de décision.
- Les quatre rooms ne chargent pas de données par elles-mêmes. Le changement de room ou de mode ne lance pas de classification ni de nouvelle lecture Fashion.
- Les galeries exigent une correspondance exacte garment_id, status consumed, un corner/univers cohérent et une date de confirmation ; elles sont limitées à la liste visible du serveur et dédupliquées par ID.
- Une panne totale est une erreur, une panne partielle conserve uniquement les résultats vérifiés et indique leur caractère incomplet. Aucun faux état vide tant que les lectures sont incomplètes.
- La confirmation relit le classement serveur avant affichage du nouvel article. Le choix corrigé utilise toujours les identifiants backend et un acquittement explicite.
- Les correctifs `sha256:` et projection sans `score` sont inchangés.
- Le Digital Garment Passport reçoit le classement issu du même cache et le revérifie avant affichage. Ses actions existantes restent utilisées, sans deuxième fiche.
- Aya reste la même instance montée. Le bouton de room ouvre le chat sans inventer un contexte de collection non pris en charge. Depuis une fiche, le contexte article existant reste utilisé.
- Le chat flottant est masqué pendant le parcours de rangement visible et les validations en attente.
- Un refus ne supprime pas l’article ; aucune erreur Fashion ne relance un ajout.

## Fichiers

Créés dans ce dossier :

- bo1_aya_FashionRooms.tsx
- bo1_aya_FashionRoomStage.tsx
- bo1_aya_fashionRoomsPolicy.ts
- bo1_aya_FashionRooms.css
- bo1_aya_FashionRooms.test.mjs
- bo1_aya_FashionRooms.browser.cjs
- bo1_aya_FASHION_ROOMS_INTEGRATION.md

Adaptés dans ce dossier : bo1_aya_FashionUniverse.tsx, bo1_aya_DigitalGarmentPassport.tsx, bo1_aya_WardrobeNavigation.tsx, bo1_aya_FashionUniverse.test.mjs, bo1_aya_WardrobeExperience.test.mjs.

Adapté dans pages : bo1_aya_WardrobePage.tsx (callbacks existants d’ajout/Aya, transmission du classement au passeport).

Aucun fichier partagé, App.tsx, package, backend, hook, service ou contrat API modifié. Les modifications non committées préexistantes ont été conservées.

## Validation exécutée

- Frontend BO1 : 191 tests réussis, 0 échoué, 0 ignoré.
- TypeScript : réussi avec `tsc --noEmit --ignoreDeprecations 5.0`. Le tsconfig partagé existant contient une valeur 6.0 incompatible avec le TypeScript installé ; aucun changement de configuration.
- Build Vite : réussi. Avertissement existant sur le chunk de scène 3D de 931,75 kB.
- Routes FastAPI réelles via TestClient : 38 tests réussis (bo1_aya_test_fashion_api.py et bo1_aya_test_api.py), sur SQLite/Qdrant temporaires, CLIP/LLM substitués. Aucun serveur de développement ni modèle réel contacté. Avertissement Pytest sur un ancien cache inaccessible.
- Chrome headless, profil temporaire, API entièrement interceptée : 42 vérifications réussies, 0 échoué. Quatre rooms/hotspots au clavier, modes galerie, retour avec sélection, photos et passeport, cache sans relecture en navigation, erreurs partielles/totales, correction acquittée, échec de décision sans rejeu ni ajout, expiration/reprise/refus, mémoire Aya en cours de requête, ajout Scanner avec double clic (un seul appel d’ajout), article non classé exclu, niche cliquable, 320/390 px, focus et motion réduite, accès aux autres vues et cinq routes voisines.
- Captures desktop/mobile inspectées. Les photos de ces captures sont des fixtures synthétiques explicitement « Photo de test », pas une campagne de reconnaissance.
- Aucun appel Groq ou CLIP réel. Aucun test manuel connecté aux données de développement.
- git diff --check et git status exécutés ; le statut conserve les anciens avertissements d’accès aux répertoires temporaires.

## Rejouer

Depuis frontend :

```powershell
$bo1Tests = Get-ChildItem src -Recurse -File -Filter 'bo1_aya_*.test.mjs' | ForEach-Object FullName
node --test @bo1Tests
.\node_modules\.bin\tsc.cmd --noEmit --ignoreDeprecations 5.0
npm.cmd run build
npm.cmd run preview -- --host 127.0.0.1 --port 8843 --strictPort
```

Dans un second terminal à la racine :

```powershell
node frontend/src/components/bo1_aya/bo1_aya_FashionRooms.browser.cjs
```

Ce script requiert Chrome Windows et Node 24, utilise son propre profil temporaire, bloque les ressources HTTPS externes (notamment la police Google des styles partagés) et intercepte les requêtes BO1. Il ne faut pas démarrer le backend pour ce test.

## Utilisation

Backend à la racine :

```powershell
$env:BO1_ENABLE_DEV_API = "1"
.\ai\bo1_aya\bo1_aya_venv\Scripts\python.exe -m ai.bo1_aya.bo1_aya_api_server
```

Frontend dans un autre terminal :

```powershell
Set-Location .\frontend
npm.cmd run dev -- --host localhost --port 8443
```

Ouvrir http://localhost:8443/wardrobe puis My Fashion Rooms. Un article déjà confirmé apparaît dans sa collection ; un article non classé se range depuis sa fiche ou « Ranger une pièce existante », avec analyse explicitement demandée et confirmation humaine.

## Limites conservées

Le cache peut conserver une modification extérieure jusqu’à son échéance ; le bouton Actualiser et le retour de focus le revalident. La sélection room/collection est conservée tant que la page BO1 reste montée ; un rechargement revient à l’accueil avec relecture serveur. Les images restent rectangulaires, sans faux détourage ou rendu 3D individuel inventé. Les actions de modification passent par les capacités BO1 existantes, pas par un nouvel endpoint d’édition.

La perte de la réponse à une création de confirmation sans identifiant reste une limite API existante : le frontend bloque une relance aveugle et attend l’expiration. Aucun changement backend n’a été tenté pour la contourner.
