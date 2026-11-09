# Phase 7A — audit technique de la galerie immersive BO1

Audit local du 21 octobre 2026. Les constats proviennent du code et des métadonnées de dépendances déjà présentes. Aucun accès réseau, installation, test, build ou lecture du `.env` pendant cette phase. Les résultats de tests 6E restent des résultats antérieurs, pas une validation 3D.

## Inventaire vérifié

| Élément | État constaté et conséquence |
|---|---|
| `frontend/package.json` | React et React DOM `^19.0.0`, TypeScript `^5.7.0`, Vite `^8.0.5` ; aucune dépendance Three/R3F/Drei déclarée |
| Métadonnées installées | React **19.3.0**, React DOM **19.3.0**, TypeScript **5.9.3**, Vite **8.3.3** ; React DOM demande React `^19.3.0` |
| Bibliothèques 3D | `three`, `@react-three/fiber`, `@react-three/drei` absents de `frontend/node_modules` ; aucune entrée correspondante ni `@types/three` trouvée dans le lockfile |
| Utilitaires BO1 | Aucun moteur WebGL, canvas ou boucle `requestAnimationFrame` trouvé dans les composants/services/hooks BO1 examinés. Les helpers existants calculent des groupes et poses CSS |
| Vite | `frontend/vite.config.ts` : plugins React/Tailwind, alias `@`, port par défaut 8443, `strictPort: true`, hôte configurable (défaut `0.0.0.0`). Aucun plugin 3D ni découpage manuel de chunks |
| TypeScript | Cible et bibliothèques ES2020/DOM, JSX `react-jsx`, résolution `bundler`, mode strict. L'option partagée `ignoreDeprecations: "6.0"` explique la surcharge CLI `5.0` utilisée en 6E ; aucune modification du tsconfig n'est proposée |
| Tests frontend | Tests Node BO1 avec transpilation TypeScript ; plusieurs vérifications de politiques et de câblage statique. Aucun environnement navigateur WebGL automatisé identifié dans les dépendances déclarées |

Les versions compatibles exactes des bibliothèques absentes et leurs dépendances transitives **ne peuvent pas être certifiées hors réseau**. Elles devront être vérifiées, choisies et verrouillées après autorisation ; aucune version « latest » ni taille compressée n'est présentée comme mesurée ici.

## Architecture frontend effective

- `bo1_aya_WardrobePage.tsx` appelle `useBO1AyaWardrobe` et détient `items`, le mode `classic | gallery | insights`, `selectedPassportId`, la cible `ayaTarget` et le Spotlight de chat. Elle est le point d'intégration BO1, sans intervention sur le routage global.
- `bo1_aya_AIWardrobeGallery.tsx` possède aujourd'hui `requestedId`, le mode `overview | color | season | category`, le groupe actif et l'ouverture du Radar. Ses cartes déclenchent la sélection ; son panneau appelle `onOpenPassport(selectedId)`.
- `bo1_aya_galleryLayout.ts` groupe les vraies données par catégorie et calcule rotation/profondeur/échelle CSS. `bo1_aya_galleryIntelligence.ts` déduplique les IDs, regroupe couleurs/saisons/catégories et traite `all_seasons`. `bo1_aya_GalleryStage.tsx` rend les cartes du groupe. `bo1_aya_GalleryCard.tsx` est un bouton HTML, avec image différée et `aria-pressed`.
- `bo1_aya_AIWardrobeGallery.css` utilise `perspective`, `translateZ`, `rotateY`, sélection, Spotlight, focus visible et adaptations responsive/réduction de mouvement. Ces transformations ne constituent pas une scène WebGL.
- `bo1_aya_GalleryDetailsPanel.tsx` fournit détails, Try-On, passeport et Radar. Ses textes sont partiellement anglais ; les helpers de passeport 6E permettent des libellés français et le masquage des UUID pour la future interface 3D.
- `bo1_aya_DigitalGarmentPassport.tsx` est monté une seule fois dans la page avec `key={selectedPassportId}`. Il recharge le détail par l'API, vérifie l'ID, ignore une réponse annulée, gère photo absente et erreurs, enferme le focus et ferme avec Échap.
- Le passeport contient `bo1_aya_PassportVisualFingerprint`, qui réutilise le Radar et revalide les candidats. `onOpenPassport` ouvre le passeport d'un voisin par le même état parent.
- `onAskAya(garment)` construit `bo1AyaBuildPassportTarget`, ferme le passeport et ouvre le chat. Le client transmet `selected_garment_id` ; l'API revalide le propriétaire et l'activité à chaque tour. Une sélection 3D ne sera jamais une autorisation.

### Données et photos disponibles sans nouvelle API

Le type `BO1AyaGarment` apporte `metadata.garment_id`, les sept attributs, la provenance, les dates, `indexing_status` et `image_url`. La galerie doit garder ces objets métier comme source, en dérivant seulement des positions/couleurs de présentation. Aucun embedding n'est nécessaire dans le navigateur.

`bo1_aya_wardrobeApi.ts` utilise `http://127.0.0.1:8761/api/bo1-aya`. `listGarments()` récupère toutes les pages de 100 éléments ; limiter les présentoirs 3D ne réduira donc pas automatiquement le téléchargement des métadonnées. `getGarment(id, signal)` et le chargement du passeport sont déjà utilisables. `imageUrl(path)` construit l'URL de la photographie autorisée.

Le hook de liste recharge au montage et au focus de la fenêtre, sans mécanisme de génération/annulation de ses rafraîchissements concurrents. Il faudra traiter ce risque **dans les fichiers frontend BO1 autorisés**, pendant l'implémentation, pour empêcher une liste ancienne de réintroduire une sélection disparue. Les protections du passeport et du chat ne règlent pas cette course du hook de liste.

### Risque spécifique aux textures WebGL : CORS

Une photographie affichable dans `<img>` n'est pas nécessairement utilisable comme texture WebGL. La page `http://localhost:8443` et les images `http://127.0.0.1:8761` ont des origines différentes.

Lecture seule de `bo1_aya_api.py` : la route GET `/api/bo1-aya/garments/{garment_id}/image` retourne un `FileResponse` après contrôle de la fiche active ; le middleware CORS autorise précisément `http://localhost:8443`, sans credentials. Cela rend une requête d'image CORS anonyme envisageable **en configuration prévue**. L'en-tête réellement reçu du serveur démarré n'a pas été testé ici. Une page ouverte sur `http://127.0.0.1:8443` ou un hôte réseau n'est pas cette origine autorisée.

La phase 7B devra utiliser un chargement CORS anonyme/`fetch` avec mode CORS, jamais `no-cors`, et un fallback si l'image ou ses en-têtes ne permettent pas la texture. Aucune modification backend ni assouplissement CORS ne sont autorisés par cet audit. Une panne de texture doit laisser accessibles la liste HTML et le passeport.

## Choix technologique

| Critère | A — Three.js directement | B — Three.js + React Three Fiber + Drei ciblé |
|---|---|---|
| Intégration React | Synchroniser manuellement renderer, scène, caméra et effets | Scène déclarative et callbacks React ; renderer React compatible indispensable |
| Maintenance | Contrôle explicite, davantage de code de cycle de vie et de sélection | Moins de code de liaison ; dépendance au cycle de versions du renderer React |
| Interaction | Raycaster et contrôles à câbler et nettoyer | Événements de pointeur R3F et contrôles Drei ; sélection métier toujours dans la page |
| Performance | Contrôle direct des allocations et de la boucle | Comparable à budget identique ; rendu à la demande et références nécessaires pour éviter les mises à jour React par frame |
| Accessibilité | DOM complémentaire à concevoir | Même obligation ; Canvas/Drei ne rendent pas seuls la scène accessible |
| Bundle | Three et modules utilisés, sans renderer React ajouté | Ajoute Fiber et les dépendances effectivement retenues par Drei ; import différé et mesure du bundle nécessaires |
| Risques | Fuites manuelles, doubles montages, désynchronisation DOM/scène | Peers React/Three/Drei incompatibles, caches de textures mal libérés, helpers chargeant des ressources externes |
| Dépendances | `three`, types appropriés si nécessaires | `three`, `@react-three/fiber`, `@react-three/drei` limité aux contrôles utiles, types appropriés si nécessaires |

**Recommandation B**, avec imports ciblés et scène chargée à la demande : elle correspond à l'architecture React du BO1 et facilite la synchronisation des callbacks passeport. Three reste le moteur. A constitue un repli si les peers d'une combinaison raisonnable ne sont pas compatibles avec React 19.3.0 et le tsconfig actuel. Aucun gain FPS, taille KB, consommation GPU ou compatibilité exacte n'est affirmé sans sélection et mesure des versions.

## Autorisation requise avant 7B

L'installation implique normalement une modification de **`frontend/package.json` et `frontend/package-lock.json`**, qui sont partagés. L'isolation BO1 et l'interdiction actuelle de modifier ces fichiers imposent une autorisation explicite et limitée : ajout des bibliothèques 3D retenues et de leurs éventuels types, puis verrouillage des versions, sans mise à niveau générale du frontend.

À autoriser ensemble : consultation des métadonnées des versions candidates, vérification de leurs `peerDependencies` React/React DOM/Three, téléchargement npm et modification ciblée des deux manifestes. `@types/three` ne sera ajouté que si les déclarations nécessaires ne sont pas fournies par la combinaison choisie. Les déclarations JSX R3F devront fonctionner sans éditer le tsconfig partagé.

Cette autorisation n'est pas accordée par la phase 7A. Aucun manifeste ni composant n'est modifié ici. L'[architecture et la roadmap 7B–7E](bo1_aya_3D_GALLERY_ARCHITECTURE.md) précisent le résultat proposé pour validation.
