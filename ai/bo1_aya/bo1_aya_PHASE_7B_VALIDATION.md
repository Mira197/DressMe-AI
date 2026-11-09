# Phase 7B — fondation WebGL BO1

Date : 21 octobre 2026. Implémentation frontend uniquement, hors deux manifestes npm expressément autorisés. Les documents 7A ont été lus avant modification. Aucune lecture du `.env`, exécution Groq, modification backend ou accès aux bases métier réelles pendant cette phase.

## Installation contrôlée

Versions exactes installées et verrouillées :

| Dépendance | Version | Compatibilité vérifiée sur les métadonnées npm |
|---|---|---|
| `three` | 0.186.1 | Respecte les plages Three de Fiber et Drei |
| `@react-three/fiber` | 9.8.2 | Peers React / React DOM `>=19 <19.4`, Three `>=0.156` |
| `@react-three/drei` | 10.7.9 | Peers React / React DOM `^19`, Fiber `^9.0.0`, Three `>=0.159` |
| `@types/three` (développement) | 0.186.0 | Déclarations de Three nécessaires au frontend TypeScript strict |

Une résolution `npm install --dry-run` a précédé l'installation. Installation avec versions exactes, sans `--force` ni `--legacy-peer-deps`, scripts d'installation désactivés et sans campagne npm audit. Les peers natifs/Expo optionnels de Fiber n'ont pas été demandés. `npm ls` sur l'arbre React/React DOM/Three/Fiber/Drei/types se termine avec le code 0.

61 entrées de packages ont été ajoutées au lockfile (les quatre dépendances directes et leurs dépendances/peers transitifs). Comparaison des chemins et versions du lockfile avant/après : **aucune version préexistante modifiée, aucun package préexistant supprimé**. React et React DOM restent à 19.3.0, TypeScript à 5.9.3 et Vite à 8.3.3. Les seuls nouveaux packages directs sont ceux autorisés. Les deux indicateurs `devOptional` retirés par npm dans le lockfile reflètent la nouvelle utilisation transitive ; ce ne sont pas des mises à niveau de versions.

## Fonctionnement livré

Dans `/wardrobe`, le nouveau bouton **Immersive 3D** ajoute un quatrième mode de page. Classic View, AI Gallery avec ses quatre modes et Wardrobe DNA/X-Ray gardent leurs composants existants.

La fondation expose **la première pièce de la liste BO1 existante**, sans nouvel état de sélection des vêtements ni seconde liste métier. La galerie multi-pièces reste une phase ultérieure. Un seul passeport est conservé dans la page, commandé par `selectedPassportId` ; le bouton HTML l'ouvre par le mécanisme déjà présent. Aucun nouveau flux Aya ou Visual Fingerprint n'est développé ici.

La scène utilise un véritable Canvas React Three Fiber avec caméra perspective, OrbitControls de Drei importé de manière ciblée, lumière ambiante et directionnelle, sol circulaire et présentoir composé de volumes. La photographie réelle est appliquée sur un plan dans le cadre, en conservant son ratio. La scène ne reconstruit pas le volume réel du vêtement à partir de la photo.

- Distance caméra entre 3,8 et 8 unités ; azimut borné à ±60°, angle polaire limité, pan et damping désactivés. Les boutons HTML permettent tourner, rapprocher, éloigner et réinitialiser au clavier.
- Brève rotation d'entrée de 2° environ sur 450 ms ; désactivable et supprimée lorsque `prefers-reduced-motion` est actif. Le mode `frameloop="demand"` n'entretient pas d'animation permanente.
- La scène et les contrôles se mettent en pause lorsque l'onglet est masqué ou que le passeport est ouvert.
- Le panneau HTML présente les sept attributs, les inconnus et la provenance avec les helpers français BO1. Il reste disponible si le renderer échoue. Les UUID ne sont pas affichés dans ces libellés.
- Dressing vide : espace et panneau vides explicitement, sans vêtement artificiel. Photo absente ou refusée par CORS : repère géométrique neutre et message explicite, sans image de substitution inventée.

## Chargement, erreurs et ressources

Deux imports différés séparent le conteneur immersif puis le module Three/Fiber/Drei. Une frontière d'erreur BO1 couvre le chargement du mode et une seconde le renderer ; elles laissent une alternative HTML utilisable en cas de chunk ou composant indisponible.

Le support WebGL2 est sondé uniquement à l'activation du mode, avec libération du contexte de sonde. L'initialisation réelle reste protégée par la frontière d'erreur ; une perte `webglcontextlost` retire la scène et conserve le panneau 2D. Aucune boucle automatique de recréation n'est lancée. Le bouton de retour Classic reste disponible.

Une seule image est chargée à partir de la route BO1 validée pour le vêtement courant : CORS anonyme, credentials omis, cache HTTP du navigateur réutilisable et URL versionnée par `updated_at`. Le fichier original est transféré puis réduit côté client à 1024 pixels maximum sur son plus grand côté ; cette réduction n'est pas une miniature serveur et ne garantit pas une baisse des octets téléchargés. Le bitmap décodé est fermé après copie ; la texture sRGB et le canvas de support ont un propriétaire explicite et sont libérés à la fermeture. Une complétion tardive après annulation est disposée sans attacher la ressource à une nouvelle scène.

Le rendu utilise un DPR maximal de 1,5, sans ombres temps réel, HDR externe, glTF, modèle de vision ni post-traitement. Géométries/matériaux du graphe et renderer relèvent du démontage R3F ; les textures créées manuellement ont leur propre nettoyage. Les abonnements aux préférences, visibilité et perte de contexte sont retirés au démontage.

Le hook BO1 de garde-robe annule désormais un rafraîchissement dépassé ou démonté, et le client propage son `AbortSignal` à toutes les pages. Le comportement des appels sans signal reste compatible. Cela protège les données de la scène contre un ancien refresh ; aucune route backend ne change.

## Vérifications et mesures

| Vérification finale | Résultat |
|---|---|
| Tests frontend Node BO1 | **119 réussis, 0 échoué, 0 ignoré** |
| TypeScript `npx tsc --noEmit --ignoreDeprecations 5.0` | Réussi, sans modification du tsconfig |
| `npm run build` | Réussi |
| `npm ls` des bibliothèques autorisées et peers React | Code 0 |
| `git diff --check` et contrôle des fichiers non suivis | Réussis : aucun espace terminal ni marqueur de conflit détecté dans les fichiers de cette phase |

Les neuf nouveaux tests immersifs couvrent la sonde WebGL2, les bornes caméra, la propriété/libération des ressources, une complétion d'image tardive, l'échec image, le retrait du listener de contexte, le repli 2D et le dressing vide, le rendu HTML accessible, le ratio de texture, le bitmap/texture disposé et le câblage différé. Le test de pagination supplémentaire vérifie le passage du signal d'annulation. Les textes et panneaux sont également rendus avec React côté serveur sur des fixtures synthétiques ; le test texture utilise Three mais simule le décodage, sans renderer GPU.

**Ces tests ne prouvent pas le rendu réel dans Chrome, l'application des en-têtes CORS d'un serveur démarré ni l'absence de fuite GPU.** Aucun navigateur WebGL n'a été lancé pendant cette intervention. Les tests backend ne sont pas relancés car aucun code backend n'a changé.

Mesures comparables affichées par Vite, en ko décimaux ; les chiffres gzip sont ceux du rapport Vite :

| Ressource | Avant 7B | Après 7B | Gzip après 7B |
|---|---:|---:|---:|
| JavaScript initial | 373,85 ko (112,22 ko gzip) | 378,73 ko | 113,95 ko |
| CSS initial | 71,15 ko (14,84 ko gzip) | 74,20 ko | 15,39 ko |
| Conteneur immersif différé | — | 4,79 ko | 1,99 ko |
| Scène 3D différée | — | 931,75 ko | 247,56 ko |

Le surcoût initial est d'environ 4,88 ko JS (1,73 ko gzip) et 3,05 ko CSS (0,55 ko gzip). Le gros module est séparé : ni le HTML initial ni le JavaScript initial générés ne référencent le chunk `bo1_aya_ImmersiveScene`, et le JavaScript initial ne contient pas `WebGLRenderer`. Le conteneur le charge par import dynamique après la sélection du mode et la détection de support.

Vite émet un avertissement parce que le chunk 3D dépasse 500 ko minifiés. Il n'a pas été masqué ; aucune configuration partagée n'a été changée. Les tailles de bundle ne constituent pas une mesure des FPS ou de la mémoire GPU.

## Fichiers de cette phase

Créés sous `frontend/src/components/bo1_aya/` :

- `bo1_aya_ImmersiveWardrobe3D.tsx`
- `bo1_aya_ImmersiveScene.tsx`
- `bo1_aya_3DFallback.tsx`
- `bo1_aya_immersivePolicy.ts`
- `bo1_aya_immersiveTexture.ts`
- `bo1_aya_ImmersiveWardrobe3D.css`
- `bo1_aya_immersive.test.mjs`

Modifiés :

- `frontend/src/pages/bo1_aya_WardrobePage.tsx`
- `frontend/src/hooks/bo1_aya_useWardrobe.ts`
- `frontend/src/services/bo1_aya_wardrobeApi.ts`
- `frontend/src/services/bo1_aya_wardrobeApi.test.mjs`
- `frontend/package.json`
- `frontend/package-lock.json`

Rapport créé : `ai/bo1_aya/bo1_aya_PHASE_7B_VALIDATION.md`. Aucun fichier Python, composant partagé, routage, `App.tsx`, `data.ts`, `index.css`, tsconfig ou configuration Vite n'est modifié. Les anciens répertoires temporaires inaccessibles sont conservés.

## Démonstration Chrome restant à réaliser

1. Avec l'API BO1 déjà disponible, lancer le frontend par `npm run dev` depuis `frontend`, puis ouvrir **`http://localhost:8443/wardrobe`** (cette origine exacte est celle autorisée par le backend).
2. Dans Network, constater qu'au chargement Classic la scène n'est pas téléchargée. Cliquer **Immersive 3D** : vérifier le cadre, la photographie de la première pièce et le panneau français. La scène n'envoie pas de message à Aya.
3. Tester souris et boutons clavier, les limites de rotation/zoom, Réinitialiser, Tab et le focus visible. Désactiver l'animation puis émuler `prefers-reduced-motion: reduce` dans les outils de développement.
4. Ouvrir le passeport depuis le panneau, le fermer avec Échap, puis revenir à Classic et AI Gallery. Ne pas déclencher de campagne Groq pour ce contrôle.
5. Bloquer uniquement l'URL image dans DevTools : vérifier le repère neutre et son message ; le passeport reste accessible. En cas de CORS refusé, vérifier l'origine et la réponse réseau, sans assouplir les règles serveur.
6. Sur un navigateur sans WebGL2, vérifier l'alternative HTML. Pour simuler une perte de contexte, sélectionner le canvas dans Elements et exécuter dans la console `const bo1gl = $0.getContext('webgl2'); bo1gl?.getExtension('WEBGL_lose_context')?.loseContext();` ; vérifier le message et le retour 2D, sans recréation en boucle.
7. Répéter plusieurs entrées/sorties et observer les allocations/compteurs renderer et la mémoire dans le navigateur. Vérifier la stabilité après libération et le coût des images originales. Ce contrôle est requis avant d'affirmer l'absence de fuite GPU ; il n'est pas remplacé par les tests Node.

La phase s'arrête à un présentoir et une pièce. Ni le dressing multi-pièces interactif de 7C ni une intégration avancée Aya de 7D ne sont commencés.

Contrôle final Git : les 19 avertissements de droits d'accès sur les anciens répertoires temporaires restent présents. `App.tsx` est déjà modifié dans le statut Git avant cette intervention ; son empreinte est restée identique pendant 7B. La comparaison des empreintes confirme exactement les 14 fichiers listés ci-dessus (dont ce rapport), sans autre modification de source ou de configuration partagée.
