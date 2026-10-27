# BO1 Aya — audit du Duplicate Radar (phase 4D-A)

Audit du code local au 20 octobre 2026. Les quatre observations navigateur fournies par l'utilisatrice sont des cas individuels, pas un échantillon statistique. Aucune image de ces quatre comparaisons n'a été réévaluée ici.

## Chaîne technique observée

1. `bo1_aya_visual_analyzer.py` valide l'image, puis utilise l'encodeur CLIP partagé (`ai/vision/image_encoder.py`). En cas de sortie incompatible de Transformers 5, son chemin de compatibilité utilise le même modèle et le `pooler_output` projeté. Dans les deux cas, le vecteur image fait 512 dimensions et est normalisé L2. `bo1_aya_clip_classifier.py` le normalise à nouveau avant les comparaisons image-texte. Les attributs dans `bo1_aya_attribute_classifier.py` sont également comparés à des vecteurs texte normalisés. Ces scores sont des cosinus, non des probabilités.
2. `bo1_aya_qdrant_service.py` valide et renormalise les vecteurs à l'indexation et à la requête. La collection BO1 exige 512 dimensions et `Distance.COSINE`. `search()` applique un filtre `user_id` **dans Qdrant avant** la récupération des points. Le score retourné par Qdrant est borné dans [-1, 1] avant construction du contrat `SimilaritySearchResult`.
3. Pour un vêtement enregistré, `BO1DemoMultimodal.duplicates()` vérifie d'abord que la source est active, appartient au principal et est indexée dans SQLite. Il lit son vecteur BO1, demande jusqu'à 100 voisins à Qdrant avec filtre utilisateur, puis `_current_hits()` relit SQLite pour écarter les voisins supprimés/non indexés et remplacer leur payload par les métadonnées courantes. Il exclut la source, classe les voisins et ne garde que `top_k`. Le classement final est trié par score décroissant puis par `garment_id` en cas d'égalité et déduplique les identifiants.
4. Pour une image temporaire, `duplicate_candidates()` utilise l'embedding de l'analyse avant enregistrement, puis le même moteur après vérification des voisins SQLite. Le moteur reçoit toutefois `confirmed_incoming=set()` : aucun attribut de la source provisoire n'est considéré confirmé. `bo1_aya_tools.py.check_duplicates()` transmet même uniquement la catégorie prédite. Après confirmation humaine dans `BO1DemoMultimodal.save()`, les attributs renseignés sont marqués confirmés. Les deux contextes n'offrent donc pas la même preuve de catégorie.
5. L'API `bo1_aya_api.py` appelle ce pipeline pour l'analyse d'image et pour `GET /garments/{id}/duplicates`. Les contrats `bo1_aya_tool_contracts.py` distinguent `relation` (`probable_duplicate`, `very_similar`, `distinct`, `uncertain`), `uncertain`, score cosinus, attributs comparés et raisons. L'API présente les seuils comme heuristiques non calibrées.

## Règle de décision active

Dans `bo1_aya_duplicate_radar.py`, les seuils par défaut sont `probable_duplicate_at=0.96` et `very_similar_at=0.82`. Les valeurs sont provisoires. Les champs comparés sont catégorie, couleur, style, motif, longueur des manches et fermeture. `season` ne participe pas à la décision. Un champ absent (`None` ou chaîne vide) est ignoré ; la chaîne littérale `unknown` **n'est pas** traitée comme absente.

| Condition, dans l'ordre du code | Relation actuelle |
|---|---|
| Au moins un conflit entre deux valeurs confirmées | `uncertain`, même si le cosinus est faible |
| Aucun conflit fiable et cosinus `< 0.82` | `distinct` |
| Cosinus `>= 0.96`, catégorie comparée et au moins deux attributs confirmés concordants dont catégorie | `probable_duplicate` |
| Cosinus `>= 0.96` mais preuve confirmée insuffisante | `uncertain` |
| `0.82 <= cosinus < 0.96` et catégories toutes deux renseignées | `very_similar`, même si elles diffèrent mais qu'au moins l'une n'est pas confirmée |
| Cosinus élevé sans catégorie comparable | `uncertain` |

`probable_duplicate` reste un candidat indicatif et `duplicate_confirmed=False` ; il ne prouve pas l'identité physique. La similarité de scène, pose, cadrage ou fond peut dominer le signal de proximité CLIP. Le moteur ne possède pas actuellement de preuve explicite d'identité produit.

## Lecture des quatre observations manuelles

| Paire observée | Cosinus affiché | Relation affichée | Ce que le code permet de conclure |
|---|---:|---|---|
| Chemise rose / veste noire | 0.865 | `very_similar` | Compatible avec la branche `>=0.82` si les catégories existent et ne sont pas toutes deux confirmées ; la provenance exacte n'est pas fournie. |
| Chemise rose / chemise blanche | 0.806 | `distinct` | Compatible avec `<0.82` en l'absence de conflit confirmé. Même catégorie ne suffit pas à franchir le seuil. |
| Jean bleu / chemise blanche | 0.820 | `very_similar` | Compatible avec `>=0.82`, sous réserve du score non arrondi et de la provenance. Le libellé peut changer à la frontière si l'UI arrondit le cosinus à trois décimales. |
| Jean bleu / veste noire | 0.815 | `distinct` | Compatible avec `<0.82` en l'absence de conflit confirmé. |

Le code explique comment ces sorties **peuvent** être obtenues ; il ne confirme pas quelle branche exacte a été empruntée dans chaque requête. Il faut les scores bruts, les catégories enregistrées, leurs provenances et le contexte « analyse temporaire » ou « vêtement enregistré ». Si les deux catégories contradictoires étaient réellement confirmées dans l'appel `duplicates()` enregistré, `very_similar` serait incohérent avec ce code : vérifier alors la version du serveur et la réponse JSON brute avant tout changement de règle.

## Déterminisme, limites et données locales

`BO1DuplicateRadar.rank()` déduplique les hits et les trie de façon déterministe. La sélection des hits en amont dépend de Qdrant et de son `limit` de 100 ; elle peut manquer des candidats actifs si plus de 100 points filtrés devancent ceux-ci. Le classement de paires déjà fournies et le rappel de récupération top-k sont deux évaluations distinctes.

Le cache local `ai/bo1_aya/.cache/bo1_aya_dataset_cache` contient des images d'un ancien essai de classification, liées dans `bo1_aya_dataset_loader.py` à `ashraq/fashion-product-images-small` et à une révision épinglée. Le rapport existant documente 100 images évaluées, mais ne fournit ni paires confirmées « même produit », ni preuve locale des droits pour un nouveau benchmark d'identité. Certains dossiers temporaires du cache sont inaccessibles sous Windows ; ils n'ont pas été forcés ni modifiés. Ce cache ne devient pas automatiquement le dataset pilote de cette phase.

**Aucun seuil, embedding, index, contrat API, outil agentique ou comportement actif n'a été modifié pour cet audit.**
