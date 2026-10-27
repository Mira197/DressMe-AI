# Phase 7A — architecture et roadmap de la galerie immersive BO1

Conception proposée, à valider avant implémentation. L'[audit technique](bo1_aya_3D_GALLERY_AUDIT.md) décrit les versions et contrats réellement présents. Aucun composant ci-dessous n'est créé en 7A.

## Expérience et intégration

Ajouter ultérieurement un mode **Galerie immersive 3D** dans la page BO1 existante. Classic View, AI Gallery et ses quatre modes, Wardrobe DNA/X-Ray, Scanner et Radar restent accessibles. Aucun remplacement de galerie ni changement de route globale.

La scène présente une petite salle crème avec cadres bordeaux et accents rose poudré, éclairage simple et présentoirs bas. Les véritables photos BO1 apparaissent sur des plans texturés, dans des cadres géométriques simples. Le ratio de chaque photo est préservé (effet « contenir »), sans étirement ni détourage inventé ; le fond photographique peut rester visible. Les images sont traitées comme couleurs sRGB ; un matériau photo peu dépendant de l'éclairage évite de dénaturer les couleurs, tandis que les cadres reçoivent la lumière de la scène.

Ce sont des **photographies présentées dans un espace 3D**, pas des reconstitutions du volume, du tissu, du dos ou de la coupe du vêtement. Aucune génération de modèle fidèle à partir d'une photo et aucune nouvelle inférence CLIP.

Caméra perspective avec orbitation bornée, zoom limité et recentrage. Cliquer un présentoir ou son bouton HTML le sélectionne et met à jour le panneau HTML ; une commande explicite « Centrer sur cette pièce » déclenche le focus caméra. Pas de déplacement automatique permanent ni de caméra libre obligatoire. « Ouvrir le passeport » appelle le callback parent existant. Dans le passeport, Visual Fingerprint et « Demander à Aya » conservent leur fonctionnement actuel. Aucune requête Groq n'est déclenchée par un survol, une sélection ou le montage de la scène.

## Composants proposés et responsabilités

| Fichier BO1 futur | Responsabilité |
|---|---|
| `bo1_aya_ImmersiveWardrobe3D.tsx` | Conteneur, liste HTML, panneau de détail, état de chargement, pagination visuelle, frontière d'erreur et import différé de la scène |
| `bo1_aya_ImmersiveScene.tsx` | Un seul Canvas, environnement géométrique simple, lumières, composition des présentoirs visibles |
| `bo1_aya_3DGarmentDisplay.tsx` | Cadre et photo réels, aspect ratio, interaction de pointeur ; aucun état métier autonome |
| `bo1_aya_3DCameraController.tsx` | Contrôles bornés, focus demandé, pause, réduction de mouvement et nettoyage des événements |
| `bo1_aya_3DFallback.tsx` | Repli HTML/CSS avec les mêmes données et callbacks, raison de l'indisponibilité et retour aux vues existantes |
| `bo1_aya_immersiveLayout.ts` | Placement déterministe, bornes de page/caméra ; aucune donnée ni similarité inventée |
| `bo1_aya_ImmersiveWardrobe3D.css` | Styles locaux, focus, palette, responsive et réduction de mouvement |

Un helper de textures BO1 et un fichier de tests seront ajoutés seulement si le code de gestion des ressources justifie cette séparation. Aucun composant partagé n'est à modifier. Drei sera utilisé pour les contrôles réellement nécessaires ; pas de téléchargement implicite de HDR, polices, modèles glTF ou environnement distant via un preset.

### Props et sources d'état

Contrat conceptuel du conteneur :

```ts
type ImmersiveWardrobeProps = {
  garments: readonly BO1AyaGarment[]
  selectedId: string | null
  onSelect: (garmentId: string | null) => void
  onOpenPassport: (garmentId: string) => void
  onReturnToClassic: () => void
  loading: boolean
  error: string | null
  paused: boolean
}
```

- `garments` vient de `useBO1AyaWardrobe` ; aucune seconde liste persistée ou requête métier dans chaque mesh. Les positions et caches de textures ne sont que des données de présentation.
- La page possède l'unique sélection de présentation 3D (`selectedId`, contrôlée) pour la scène **et** le panneau. Chaque mesh reçoit un booléen dérivé ; pas de sélection locale concurrente par mesh/caméra/panneau.
- **`selectedPassportId` existant reste l'unique état d'ouverture du passeport.** Le focus d'un cadre est distinct de l'ouverture d'une modale : utiliser cet ID pour chaque survol ouvrirait le passeport à tort. La sélection de présentation n'est donc pas un deuxième passeport. Le callback d'ouverture synchronise la pièce sélectionnée et appelle le setter du passeport existant, sans nouveau composant modal parallèle.
- Le passeport d'un voisin réutilise ce même callback. Si le voisin existe dans la liste active mais hors de la page 3D affichée, la page visuelle peut être repositionnée sur lui. Si l'ID n'est plus actif, ne pas synthétiser de carte et laisser la revalidation du détail signaler l'indisponibilité.
- `ayaTarget` reste le contexte explicite du chat, fixé par « Demander à Aya », pas par la seule navigation 3D. La scène n'écrit pas directement dans cette cible et ne réimplémente pas les outils ou confirmations.

Pendant l'ouverture d'un passeport, `paused` désactive les contrôles et animations de la scène : le clavier, Échap et le focus appartiennent à la modale. À sa fermeture, restituer le focus à un déclencheur HTML encore monté ; si une pagination a retiré l'ancien déclencheur, utiliser le bouton de sélection de la pièce courante ou le titre de la galerie. Le retour vers Classic utilise le mode de page existant, sans navigation globale.

### États de chargement et requêtes obsolètes

Deux états indépendants : les données métier (`loading/error/empty/ready`) et le renderer (`idle/loading/ready/unsupported/context-lost/error`). Un problème GPU ou de texture n'efface pas les données ni la sélection de passeport.

Chaque chargement de texture est lié à une clé incluant le vêtement, `image_url`, `updated_at` et la qualité. Un changement de page, de pièce, de révision ou un démontage invalide le chargement en cours. Annuler le fetch quand possible et, même si le décodage se termine, vérifier la génération avant d'attacher la texture ; libérer une ressource périmée immédiatement. Une photo 404 produit un présentoir « photo indisponible », pas un vêtement fictif.

Les refresh concurrents de `useBO1AyaWardrobe` devront être protégés par un numéro de requête/annulation avant d'intégrer la vue 3D ; la version actuelle du hook n'a pas cette protection. Le client de liste pourra recevoir un `AbortSignal` optionnel **côté frontend BO1**, sans modifier la route backend. À disparition effective d'une pièce, retirer le présentoir, invalider son focus et appliquer les règles existantes du passeport et du contexte Aya.

## WebGL, photos privées et stratégie de repli

- Détection au moment de l'activation 3D, pas à l'import de la page ; vérifier le contexte requis par la version Three retenue (WebGL2 si elle l'exige), et gérer également l'échec de création réelle du Canvas. Une détection positive n'est pas une garantie de mémoire GPU disponible.
- Charger la scène avec `React.lazy`/import dynamique et `Suspense`, derrière une frontière d'erreur. Aucun import Three/R3F depuis le chemin initial Classic n'est nécessaire. Une erreur de chunk ou d'initialisation mène au repli BO1, sans rechargement global obligatoire.
- Utiliser uniquement les `image_url` BO1 autorisées, construites par le client existant et validées par les helpers de passeport ; requêtes CORS anonymes depuis `http://localhost:8443`. En cas de CORS refusé, proposer le repli 2D, sans contourner la politique du serveur. Un `<img>` qui fonctionne ne valide pas l'upload de texture WebGL.
- Gérer `webglcontextlost` sans boucle de recréation infinie ; informer l'utilisateur, garder les données HTML et proposer le retour 2D. Une restauration éventuelle reconstruit les ressources depuis la sélection courante. Limiter une tentative explicite de réinitialisation avant de garder le repli.
- Photos et textures restent dans des caches mémoire bornés, jamais copiées vers un service externe, journalisées ou stockées dans un cache persistant ajouté pour cette fonction.

## Budget de performance proposé, à mesurer en 7B–7E

Les limites suivantes sont des **points de départ**, pas des performances constatées :

| Profil initial | Présentoirs visibles | Texture maximale | DPR maximal | Effets |
|---|---:|---:|---:|---|
| Économe / mobile | 8 | 512 × 512, ratio conservé | 1 | Éclairage simple, pas d'ombres temps réel ni post-traitement |
| Standard | 12 | 1024 × 1024, ratio conservé | 1,5 | Même base ; qualité supérieure seulement après mesure |
| Repli 2D | 0 mesh | Images HTML existantes | sans objet | Contrôles et passeport disponibles |

Rendu à la demande, pas d'animation d'ambiance permanente. Invalider pendant une manipulation ou une courte transition, puis arrêter ; couper le damping si celui-ci entretient inutilement la boucle. Suspendre lorsque la vue est cachée, l'onglet non visible ou le passeport ouvert. Éviter les mises à jour d'état React à chaque frame ; partager géométries/matériaux de cadre quand approprié.

Pour estimer le seul stockage GPU des textures RGBA8 avec une chaîne de mipmaps complète : `largeur × hauteur × 4 × 4/3`. Huit textures carrées de 512 donnent environ **10,7 Mio**, douze de 1024 environ **64 Mio**. Ce sont des estimations théoriques ; elles excluent les images décodées côté CPU, buffers d'affichage, allocations du navigateur et copies temporaires. Elles ne sont ni une mesure mémoire réelle ni un budget total garanti.

Décoder/charger au plus une image à la fois sur le profil économe, deux sur le standard. Réduire la résolution côté client avant création de la texture puis libérer les buffers sources. L'API actuelle ne fournit pas de miniature : le fichier original peut encore être entièrement transféré et décodé. Une réduction côté client ne réduit pas rétroactivement les octets réseau ; cette limite peut justifier plus tard une demande backend séparée, sans la mettre en œuvre en phase 7.

Les propriétaires de ressources doivent être explicites : la scène possède renderer/contrôles/géométries/matériaux créés, le cache BO1 possède ses textures et compte leurs utilisateurs. À la libération, retirer les listeners, annuler les chargements, arrêter les frames, appeler `dispose()` sur les ressources propriétaires et `close()` sur les `ImageBitmap` détenus. Ne pas disposer deux fois une texture partagée ; ne pas supposer que le cache d'un loader est automatiquement évincé. Tester le montage/démontage répété et le double montage de développement React.

La qualité sera sélectionnable manuellement et abaissable après des mesures locales de frame time ; ne pas se fier seulement au user-agent ou au nombre de cœurs. En 7E, relever temps d'entrée en 3D, frames pendant interaction, requêtes/tailles d'images, draw calls et compteurs de textures/géométries après plusieurs entrées/sorties. Comparer Classic avant/après et mesurer les chunks Vite réels : aucune taille de bibliothèque n'est estimée en KB dans cet audit.

## Accessibilité

La liste HTML synchronisée et les boutons de sélection constituent le parcours accessible principal. Le canvas peut être `aria-hidden` si toute l'information et les actions équivalentes sont effectivement disponibles dans ce DOM. Les images/meshes seuls ne sont pas une alternative accessible.

- Navigation par Tab, activation Entrée/Espace, boutons « Pièce précédente/suivante », « Centrer », « Réinitialiser la vue » et « Ouvrir le passeport ». Aucun geste de glissement, pincement ou survol n'est obligatoire.
- Focus visible et ordre DOM stable ; ne pas capturer les flèches de la page ou le scroll à l'extérieur de la zone contrôlée. Le mouvement de caméra ne déplace pas automatiquement le focus DOM.
- Panneau HTML nommé, libellés français issus des helpers BO1 et texte alternatif décrivant la pièce. IDs techniques, chemins locaux et embeddings restent internes.
- `prefers-reduced-motion` désactive les transitions de caméra et oscillations ; centrer devient immédiat et le repli 2D reste proposé. Une scène décorative n'est jamais nécessaire pour atteindre le passeport ou Aya.
- États de chargement/erreur annoncés avec parcimonie, pas de région live mise à jour à chaque frame ; palette et contraste à vérifier dans Chrome et avec lecteur d'écran.

## Roadmap proposée

| Phase | Périmètre et dépendances | Vérification / critère de sortie |
|---|---|---|
| **7B — fondation** | Après autorisation précise des manifestes/dépendances : versions compatibles verrouillées, import différé, un Canvas et une vraie photo BO1 sur un plan, caméra/lumières simples, repli 2D. Corriger la concurrence des refresh BO1 si nécessaire | TypeScript sans changer tsconfig ; montage/démontage ; absence WebGL ; erreur chunk/CORS/photo ; aucune charge 3D initiale dans Classic ; aucune demande Groq |
| **7C — interaction** | Présentoirs multiples bornés, disposition déterministe, sélection contrôlée, focus caméra explicite, pagination et cache de textures borné | 0/1/plusieurs pièces, suppression et rafraîchissements tardifs, changement rapide de sélection, matériel modeste, ratio d'image et scores métier inchangés |
| **7D — intégration** | Brancher uniquement les callbacks vers le passeport unique, le voisin, Visual Fingerprint et le contexte Aya existant ; pause de la scène pendant la modale | Scène → passeport → voisin → passeport → Aya ; retrait/changement de cible ; fermeture et restitution du focus ; serveur conserve l'autorisation par tour |
| **7E — finition** | Palette et responsive, clavier/lecteur d'écran, réduction de mouvement, context loss, mesures de bundle et de ressources GPU, démonstration Chrome | Tests BO1 et non-régression des quatre modes, TypeScript/build, comparaisons de chargement, cycles répétés sans croissance de ressources, rapport de limites réelles |

Les tests unitaires futurs portent sur placement, plafond de rendu, invalidation des requêtes et propriété des textures. Les appels API sont simulés pour le frontend et la scène minimale est testée avec une image réelle BO1 autorisée seulement dans une démonstration explicitement prévue. Des tests WebGL/Chrome et des mesures GPU nécessitent un navigateur et du matériel disponibles ; la réussite des tests Node ne les remplace pas. Toute dépendance de test navigateur supplémentaire demandera elle aussi une autorisation.

## Limites et décision de fin 7A

Risques à maîtriser : CORS des images, taille des originaux, peers React du renderer, perte de contexte WebGL, textures en cache, sélection disparue, accessibilité du canvas et surcoût du bundle. Aucun d'eux ne nécessite de changer CLIP, Qdrant, les seuils Radar ou les outils LangGraph pour cette architecture.

La phase 7A crée uniquement ce document et l'audit associé. Les versions 3D, la machine cible et les performances WebGL ne sont pas encore validées. Avant 7B, obtenir l'autorisation ciblée d'ajouter les dépendances retenues et de modifier `frontend/package.json`/`frontend/package-lock.json`, puis conserver tous les changements fonctionnels dans les fichiers BO1. Les 19 anciens répertoires temporaires inaccessibles restent intacts.
