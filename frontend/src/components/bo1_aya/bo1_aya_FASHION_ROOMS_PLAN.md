# My Fashion Rooms — audit et maquette à valider

Statut : proposition uniquement. Aucun composant de l’application existante n’a été modifié. Le prototype HTML/CSS/JS voisin fonctionne indépendamment, sans API, secret, stockage ou classification. Les compositions CSS sont des décors conceptuels, pas des photos d’articles. Les interactions de confirmation et les actions métier sont volontairement non exécutables.

## Audit constaté

- `bo1_aya_FashionUniverse.tsx` orchestre actuellement la lecture des classements, la sélection d’un corner et le panneau de proposition. Il est maintenu monté par WardrobePage ; ses effets préparent une confirmation après une analyse demandée, sans approbation automatique.
- `bo1_aya_useFashionUniverse.ts` porte la logique à conserver : session Fashion distincte, cache 60 secondes par identifiant/révision, au plus trois lectures concurrentes, invalidation après décision, AbortController et jetons anti-réponse obsolète, restauration des demandes, lecture du statut après erreur avant reprise.
- `bo1_aya_fashionUniversePolicy.ts` vérifie les quinze identifiants et la version `sha256:`. Sa projection de décision exclut explicitement `score` et utilise `decision`, pas `action`.
- `bo1_aya_FashionReviewPanel.tsx` affiche les avertissements, impose un acquittement et un choix structuré, désactive l’approbation expirée. Ces gardes ne seront pas remplacées par une simple navigation ou un chat.
- `bo1_aya_DigitalGarmentPassport.tsx` fournit déjà lecture authentifiée, gestion des erreurs, dialogue et focus clavier, recherche similaire et actions contextuelles. Il reste la seule fiche article.
- WardrobePage possède déjà l’assistant flottant, le masquage pendant les dialogues, l’ajout unifié et les cibles de rangement. La proposition ne revient pas sur la refonte précédente et ne restaure aucun fichier historique.

## Contrats existants réutilisés

Préfixe `/api/bo1-aya/garments/{garment_id}/fashion` :

| Méthode | Suffixe | Rôle |
|---|---|---|
| POST | `/classify` | Article existant, session serveur liée, proposition |
| GET | `/proposals/{analysis_id}?session_id=…` | Relire la proposition et les choix |
| POST | `/confirmations` | Préparer la confirmation avec analysis_id/session_id |
| GET | `/confirmations/{confirmation_id}?session_id=…` | État autoritatif |
| POST | `/confirmations/{confirmation_id}/decision` | Décision structurée |
| POST | `/confirmations/{confirmation_id}/recover` | Reprise contrôlée |
| GET | `/confirmed` | Classement confirmé ou null |

Le routeur `bo1_aya_fashion_api.py` vérifie la propriété et utilise le runner existant. `FashionReviewDecision` interdit les champs supplémentaires ; une approbation requiert universe/corner exacts et `acknowledge_duplicates=true`. Les UUID restent internes. Aucun nouveau contrat backend n’est nécessaire pour organiser les rooms.

## Correspondance exhaustive, sans changement de taxonomie

| Room | Corner backend | Libellé de présentation |
|---|---|---|
| Wardrobe | Knit & Tops | Tops & Knitwear |
| Wardrobe | Denim & Bottoms | Jeans & Bottoms |
| Wardrobe | Dress Avenue | Dresses |
| Wardrobe | Outerwear Lab | Jackets & Coats |
| Wardrobe | Sport Corner | Sportswear |
| Beauty | Perfume Bar | Parfums |
| Beauty | Makeup Artist Studio | Maquillage |
| Beauty | Skincare Spa | Soins |
| Beauty | Nail Bar | Manucure |
| Beauty | Hair Accessories | Accessoires cheveux |
| Sneaker | Sneaker Station | Sneakers |
| Sneaker | Shoe Gallery | Chaussures |
| Accessories | Bag Boutique | Sacs |
| Accessories | Jewelry Box | Bijoux |
| Accessories | Watch & Shades | Montres & lunettes |

Les sept premiers corners conservent `Wardrobe Studio`, les huit autres `Vanity Lounge`, même quand ils apparaissent dans des rooms différentes. Sportswear n’est compté qu’une fois dans Wardrobe. Un éventuel raccourci Sneaker renverrait à cette collection, sans copie ni double comptage. Aucun sous-classement « running », « boots » ou « heels » ne sera déduit sans attribut métier vérifié.

## Maquettes disponibles

Ouvrir `bo1_aya_FashionRoomsPrototype.html` dans Chrome, sans démarrer BO1.

1. Accueil : quatre grandes compositions distinctes (portant, miroir/coiffeuse, sneaker wall, vitrine).
2. Entrer dans chacune des quatre rooms : collections et identité visuelle propres.
3. Choisir une collection : aperçu de l’état vide.
4. Facultativement choisir une photo locale via le contrôle en bas : galerie d’aperçu dans la collection sélectionnée. Elle n’est jamais présentée comme un article enregistré ni confirmé.
5. Cliquer sur cette photo : maquette de fiche article. Les actions métier sont désactivées.
6. « Voir la maquette de suggestion de rangement » : choix parmi quinze corners, avertissements et acquittement illustratifs, bouton d’envoi désactivé.

Ni compteurs fictifs ni scores inventés. Le prototype indique explicitement que les données ne sont pas chargées. Le futur état vide réel ne sera affiché qu’après lecture complète réussie ; des lectures partielles donneront des nombres explicitement partiels, une panne totale un état d’erreur.

Navigation interne sans nouvelles routes. La future intégration retiendra room/corner/position au retour de la fiche ; focus sur le titre à l’entrée et restauration du focus au retour. CSS responsive, focus visible, réduction des animations. Le prototype vise la validation visuelle, pas la validation de ces garanties React.

## Rendu et assets

CSS local : lumière, perspective douce, portants et niches abstraits, pas de WebGL ni de faux détourage. Les véritables images serveur seront affichées intégralement avec `object-fit: contain`, chargement différé et repli image indisponible. Aucune image locale privée n’est intégrée ni copiée au dépôt. Des couvertures photographiques nécessitent des ressources dont les droits sont établis ; aucune n’a été téléchargée. Les dessins CSS actuels peuvent rester comme couvertures éditoriales déclarées.

## Fichiers proposés pour l’intégration future (pas créés à ce stade)

Dans `frontend/src/components/bo1_aya/` :
- Créer `bo1_aya_fashionRoomsPolicy.ts` et `bo1_aya_fashionRoomsPolicy.test.mjs` : correspondance exhaustive et comptage unique.
- Créer `bo1_aya_FashionRooms.tsx`, `bo1_aya_FashionRoomCard.tsx`, `bo1_aya_FashionRoomInterior.tsx`, `bo1_aya_FashionRooms.css`, `bo1_aya_FashionRooms.test.mjs` : accueil, navigation et galeries.
- Modifier `bo1_aya_FashionUniverse.tsx` : brancher la présentation rooms en conservant le hook et l’orchestration de confirmation.
- Modifier `bo1_aya_FashionReviewPanel.tsx` : présentation contextuelle, détails techniques repliables ; aucune modification du payload.
- Modifier `bo1_aya_DigitalGarmentPassport.tsx` : collection confirmée optionnelle passée par le parent, sans doublonner sa lecture métier.
- Modifier `bo1_aya_FashionUniverse.test.mjs` et `bo1_aya_passport.test.mjs` : attentes de présentation et non-régression.

Dans `frontend/src/pages/` : modifier uniquement `bo1_aya_WardrobePage.tsx` pour transmettre la collection vérifiée et ouvrir le parcours existant. Aucun changement de hook, service, type, backend ou fichier partagé prévu. Si l’exécution révèle un besoin supplémentaire, le documenter avant extension.

## Plan après validation

1. Politique de correspondance 5/5/2/3 et tests d’exhaustivité/absence de doublons.
2. Accueil rooms et navigation persistante, cache et erreurs inchangés.
3. Galeries sur classements `consumed` uniquement ; fiche existante et actions réellement disponibles.
4. Rangement contextuel, Top-2 avancé, avertissements visibles ; aucune sauvegarde sans décision explicite.
5. Tests de contrat/API simulées : cache, concurrence, réponses tardives, panne partielle/totale, mauvais propriétaire, refus, expiration, reprise, double clic, ajout non répété, version sha256 et absence de score dans la décision.
6. Tests Chrome desktop/mobile : focus, Escape, retour, photo absente, motion réduite, chevauchements chat/formulaires ; non-régression des autres vues et build/TypeScript.

## Limites et protections

La confirmation reste un classement d’un article déjà enregistré, jamais un nouvel ajout. Un refus conserve l’article. Pas de suppression/fusion automatique, pas de nouveau chatbot, pas d’inférence au simple changement de room. Aucun bouton « View in 3D » sans ressource propre à l’article vérifiée. Les actions Edit/Remove passent par les capacités existantes d’Aya et leurs confirmations, sans inventer un endpoint d’édition.

Le délai d’attente après perte de l’identifiant d’une confirmation reste une limite du contrat actuel : pas de relance aveugle. Une déconnexion après décision exige toujours une lecture autoritative avant toute reprise. Les compteurs ne valent pas preuve de présence d’un vecteur Qdrant.
