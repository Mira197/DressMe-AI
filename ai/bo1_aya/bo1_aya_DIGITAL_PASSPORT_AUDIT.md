# Digital Garment Passport — audit des sources BO1 (phase 6A)

Audit statique du code existant ; aucune base réelle, image privée, collection Qdrant ou API Groq n'a été interrogée. Le passeport n'est **pas implémenté**. Le périmètre est l'API de développement BO1, activée par `BO1_ENABLE_DEV_API=1`, avec son principal et ses stockages propres ; ce principal fixe ne constitue pas une authentification de production.

## Sources de vérité et règles de visibilité

- `bo1_aya_models.Garment` stocke les sept attributs, `attribute_provenance`, `created_at`, `updated_at`, `image_uri`, `indexing_status`, `embedding_sha256`, `version`, `deleted_at` et `deletion_sync_status`. Il ne stocke ni octets d'image, ni embedding CLIP, ni historique des versions. `version` et `updated_at` décrivent l'état courant, pas une chronologie des changements.
- `bo1_aya_garment_repository._owned` exige `user_id` du `AuthenticatedUser`, `garment_id` et `deleted_at IS NULL`. `get_garment` et `list_garments` appliquent cette règle ; une autre propriété, un ID absent et une suppression logique sont indiscernables pour le détail public (404).
- `bo1_aya_wardrobe_service._metadata` reconstruit `GarmentMetadata`. `_public_garment` dans l'API retire `user_id` et retourne `metadata`, `indexing_status`, `updated_at` et `image_url`. `metadata.created_at` et les sept attributs sont donc disponibles. `brand` et `tags` existent dans le contrat Pydantic mais ne sont pas persistés par la table Garment ; ne pas les présenter comme des faits enregistrés.
- La photo API est un **fichier séparé** sous `bo1_aya_images/bo1_aya_{garment_id}.*`, issu de la confirmation d'ajout. La colonne SQLite `image_uri` ne prouve pas son existence et peut être nulle. `image_url` est une route construite même si le fichier manque ; seul GET image tranche (200 ou 404).
- Les valeurs `confirmed`/`predicted` sont une provenance *par attribut*, pas un score de vérité. L'ajout d'image revu par l'humain marque les valeurs non nulles `confirmed` (`BO1DemoMultimodal.save`). `BO1Tools.add_garment` marque sa seule catégorie `predicted`. `BO1Tools.update_garment` retire la provenance des valeurs modifiées : absence de provenance ne signifie **jamais** confirmation. `None`, chaîne vide ou `unknown` signifient inconnu pour Insights ; `not_applicable` est une valeur distincte quand elle est admise. Les suggestions/scores d'analyse d'une image sont dans un brouillon en mémoire, pas dans la fiche persistée.
- `indexing_status` (`pending`, `indexed`, `failed`) est un **état SQLite**, non une preuve de présence actuelle du point Qdrant. Le digest `embedding_sha256` n'est ni un vecteur ni une preuve de disponibilité. Une recherche de voisins récupère le vecteur dans la collection BO1 et filtre par principal ; un résultat reste une similarité cosinus, non une probabilité ou une identité produit.
- Un vêtement supprimé logiquement n'a pas de fiche publique active. Le passeport ne doit pas proposer de « statut supprimé » via une 404, ni exposer `deleted_at` par une route qui révélerait l'existence d'une autre propriété. Pour un passeport déjà ouvert, afficher « fiche indisponible » et revenir au dressing.

## Matrice de disponibilité

Légende : **D** réponse du détail existant ; **E** autre endpoint existant ; **C** calcul sur faits réels ; **X** extension future ; **N** non disponible. « Affichable » suppose que l'API a vérifié le principal et l'activité. Les identifiants restent internes, jamais imprimés dans l'interface.

| Information | État, source/champ exact | Fiabilité et affichage | Validation / confidentialité |
|---|---|---|---|
| ID de la pièce | D `metadata.garment_id` | Identifiant technique fiable, **non affichable** | Vérification du propriétaire à chaque requête ; ID React n'est pas une preuve d'accès |
| Libellé humain | C `color` + `category` (déjà assemblés dans `view()`) | Libellé de présentation, non nom enregistré | Peut être ambigu ; ne cible pas seul une action |
| Catégorie, couleur, style, saison, motif, manches, fermeture | D `metadata.category/color/style/season/pattern/sleeve_length/closure` | Valeurs courantes SQLite, affichables avec provenance | Ne pas transformer `null`/`unknown` en valeur certaine ; `not_applicable` distinct |
| Provenance des sept attributs | D `metadata.attribute_provenance` | `confirmed` ou `predicted` si entrée présente ; absence = non documenté | « confirmé » signifie validé à l'ajout, pas une vérité visuelle absolue |
| Scores, Top-3, marges, incertitude CLIP historiques | N ; présents seulement dans la réponse provisoire d'analyse `attribute_suggestions` | Pas persistés ; **ne pas reconstituer** | Nouvelle persistance et politique de version nécessaires si souhaités |
| Photo | E GET `/garments/{garment_id}/image` ; D `image_url` est seulement un lien | Affichable si GET 200 ; absence réelle possible (404) | Image privée du principal ; ne pas exposer le chemin local `image_uri` |
| Date d'ajout / modification | D `metadata.created_at`, `updated_at` | Dates UTC courantes, affichables si présentes | Ne pas confondre `updated_at` avec un événement métier précis |
| Historique des changements | N ; aucune table d'événements/version précédente | Indisponible ; ne pas inventer de frise | Exigerait conception de stockage et consentement ultérieurs |
| État actif / supprimé | C activité déduite de l'accès propriétaire au détail ; `deleted_at` reste interne | Seul l'actif est affichable aujourd'hui | 404 uniforme pour absent/supprimé/autre utilisateur |
| État d'indexation | D `indexing_status` | Fait SQLite, affichable avec cette qualification | Pas une vérification de Qdrant ; `indexing_error` n'est pas exposée |
| Existence du vecteur CLIP | C via lecture autorisée `get_garment_vector`, mais **pas de route publique dédiée** | Non attestée par D ; `similar`/`duplicates` peuvent échouer ou renvoyer vide | Si preuve explicite voulue : X, contrôle borné côté serveur, jamais le vecteur brut |
| Voisins et scores cosinus | E GET `/garments/{garment_id}/similar` | Scores réels si réponse réussie ; pas probabilités | Filtre principal + revalidation SQLite des candidats ; Top-K borné |
| Relations Duplicate Radar | E GET `/garments/{garment_id}/duplicates` | Heuristiques non calibrées, non preuve de doublon | Revalider source active/indexée ; distinguer 404/409/503 |
| Explication Aya | E POST `/chat` | Texte LLM fondé sur outils, non preuve autonome | Ne pas inférer une action ni un ID depuis le texte ; confirmations hors chat |
| Statistiques Wardrobe DNA/X-Ray | E GET `/wardrobe/insights` | Faits agrégés SQLite, pas le passeport individuel complet | Dénominateurs et `null` préservés ; ne prouve pas Qdrant |

## Contrats HTTP BO1 utiles, constatés dans `bo1_aya_api.py`

Toutes les routes sont préfixées `/api/bo1-aya`. L'API garde le principal fixé côté serveur, l'origine de développement `http://localhost:8443` et l'hôte loopback ; aucune requête ne fournit de `user_id` fiable. Les erreurs réseau et les réponses 422 de validation FastAPI restent possibles partout.

| Méthode, route | Réponse utile / réutilisation | Échecs importants |
|---|---|---|
| GET `/garments?offset=&limit=` | `{items: PublicGarment[]}` ; liste active, pagination 0–100 | 422 paramètres ; erreur API/réseau |
| GET `/garments/{garment_id}` | `PublicGarment = {metadata: GarmentMetadata sans user_id, indexing_status, updated_at, image_url}` ; fiche courante | 404 absent, supprimé ou autre principal ; 422 UUID |
| GET `/garments/{garment_id}/image` | Fichier JPEG/PNG/WEBP si présent ; à charger comme image, pas comme JSON | 404 fiche inaccessible **ou** fichier absent ; 422 UUID |
| GET `/garments/{garment_id}/similar?top_k=5` | `{results: SimilaritySearchResult[] sans user_id}` ; voisins actifs, score cosinus | 404 si source absente, non indexée ou vecteur manquant (ValueError), 422 Top-K/UUID ; panne Qdrant non explicitement normalisée ici |
| GET `/garments/{garment_id}/duplicates?top_k=5` | `DuplicateRadarResponse` : `status`, `candidates` (métadonnées, provenance, score, relation, comparaisons, raisons), sémantique cosinus et seuils non calibrés | 404 source absente/supprimée/autre principal ; 409 non indexée/vecteur absent ; 503 backend vectoriel ; 422 Top-K/UUID ; liste vide = 200 |
| GET `/wardrobe/insights?season=` | `WardrobeInsights` agrégé ; réutilisable comme contexte, non comme historique individuel | 422 saison invalide ; erreur API/réseau |
| POST `/chat` | Entrée `{session_id, message}` ; `AgentResponse` sans `user_id` public, avec `status`, `message`, éventuelle sélection structurée et challenge | 409 confirmation en attente ; 422 entrée ; échec LLM souvent `status=failed` dans une réponse 200 |
| GET `/confirmations/{confirmation_id}?session_id=` | Statut vérifié pour session/principal, vêtement cible et expiration | 404 non trouvée pour cette session ; 422 UUID |
| POST `/confirmations/{confirmation_id}/decision` | Entrée `{session_id, decision}` (`approve/reject/cancel`) ; résultat de décision vérifiée | 409 indisponible/refusée/expirée/incohérente ; 422 entrée |
| POST `/images/analyze`, POST `/images/{analysis_id}/confirm` | Analyse provisoire puis ajout revu par l'humain ; **pas** des routes de correction d'une fiche existante | 400/413/415 analyse, 404/410 brouillon, 409 conflit, 422 entrée |

**Contrats absents :** pas de PATCH/PUT public des attributs ; seul l'outil agent `update_garment` le fait, avec vérification du propriétaire, mais il retire la provenance d'un champ modifié et n'encode pas une nouvelle validation humaine. Pas de route « vecteur présent » ni d'historique. Le détail et les routes visuelles suffisent pour une première fiche **en lecture seule** ; ajouter une route de passeport dupliquant ces réponses n'est pas justifié en 6B. Une éventuelle correction humaine directe ou une preuve d'indexation devra être autorisée et contractualisée séparément.
