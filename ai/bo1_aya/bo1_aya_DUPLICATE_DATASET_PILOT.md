# BO1 Aya — préparation du dataset pilote réel Duplicate Radar (4D-B1)

État au 20 octobre 2026 : **collecte et annotation en attente**. Aucun score, réglage de seuil, téléchargement ou calcul CLIP n'a été effectué. Le registre `bo1_aya_duplicate_dataset_intake.json` est un inventaire pré-annotation, **pas** un `PairManifest` exploitable par le pipeline 4D-A.

## Inventaire local en lecture seule

| Source BO1 accessible | Images lisibles | Identité et provenance | Droit d'évaluation |
|---|---:|---|---|
| `.cache/bo1_aya_dataset_cache` | 113 JPEG | Chargeur BO1 : `ashraq/fashion-product-images-small`, révision épinglée `3859c76db2f6f3d3b9a3863345e3ccdbff75879d`. Les deux caches de prédictions totalisent 115 lignes pour 113 identifiants de **ligne** distincts. Aucune preuve que deux lignes montrent le même produit. | Non vérifié localement ; la fiche source renvoie à Kaggle sans licence explicite sur cette fiche. Ne pas utiliser comme paires réelles avant vérification des droits. |
| `.cache/bo1_aya_demo/bo1_aya_images` | 1 PNG | Image de démonstration locale ; auteur, identité commerciale et droits non documentés dans le cache. | Non vérifié. |
| `.cache/bo1_aya_dev_api/bo1_aya_images` | 2 PNG | Images du stockage de développement BO1 ; l'UUID de fichier n'est pas une preuve d'identité produit. Ne pas divulguer ni déplacer ces données. | Non vérifié. |

Les 116 fichiers accessibles ci-dessus ont passé une vérification de décodage/format par Pillow (116 valides, 0 invalide). Quatre anciens répertoires temporaires du cache ont refusé l'accès Windows : l'inventaire ne prétend pas couvrir leur contenu. Aucun manifeste d'annotation, document de droits ou regroupement multi-vues n'a été trouvé dans les fichiers accessibles du cache. Les fichiers de prédictions existants sont des sorties de classification, pas des étiquettes humaines de paires. Aucune base métier SQLite ou collection Qdrant n'a été modifiée ni exploitée pour créer des identités.

## Contrat de collecte, sans fausse paire

Le vrai `PairManifest` 4D-A (`bo1_aya_duplicate_eval.py`) impose `schema_version: 1` et **au moins une** entrée `pairs`. Chaque entrée doit porter : `pair_id`, `image_a`, `image_b` (chemins relatifs à un `image_root` BO1), `source_a`, `source_b`, `rights_a`, `rights_b`, `rights_evidence_a`, `rights_evidence_b`, `identity_group_a`, `identity_group_b`, `category_a`, `category_b`, `reference_label`, `split`, `annotation_note`, `synthetic`; les champs optionnels sont `product_id_a`, `product_id_b`, `annotator_1_label`, `annotator_2_label`, `adjudication_note`. `annotation_status` et `provenance` ne sont **pas** des champs de ce contrat : le statut reste dans le registre d'acquisition ; la provenance se transcrit dans `source_a/b` avec preuve dans `rights_evidence_a/b` une fois vérifiée. Le registre contient actuellement zéro ligne de paire en attente, car même une paire candidate n'est pas documentée avec certitude. On ne produit donc pas de `PairManifest` vide ou fictif pour contourner le validateur.

État quantifié : **0 paire annotée, 0 paire candidate formellement enregistrée, 0 identité produit indépendante vérifiée**. Couverture : `same_item` 0, `similar_but_different` 0, `different_item` 0, `uncertain_label` 0. Les 113 identifiants de lignes du cache ne sont pas comptés comme 113 identités indépendantes vérifiées. Le dataset n'est **pas prêt** pour une calibration fiable.

## Plan de constitution (objectif conditionnel : 60 à 120 paires)

1. Privilégier des photos originales ou confiées avec autorisation écrite d'évaluation, identité produit documentée et, pour `same_item`, au moins deux vues différentes du même produit. Conserver la preuve de provenance et de droits par image. Ne pas reprendre les images privées de développement sans autorisation spécifique.
2. Former les groupes d'identité produit **avant** de former les paires. Collecter des positifs multi-vues, des produits distincts de même catégorie, des couleurs et motifs proches, des catégories distinctes et quelques cas indécidables. Ne jamais déduire l'identité de la similarité CLIP ou du nom du fichier.
3. Faire annoter à l'aveugle par deux personnes si possible ; adjuger les désaccords, consigner les notes, employer `uncertain_label` si l'identité reste indécidable. Ne choisir `same_item` que si la provenance ou une vérification humaine étaye le même produit ; une ressemblance seule ne suffit pas.
4. Affecter chaque groupe d'identité à `calibration` **ou** `test` une seule fois, puis ne constituer que des paires intra-partition. Geler `test` avant tout réglage ; éviter que des paires partageant une photo ou un produit soient considérées comme indépendantes.
5. Construire le `PairManifest` réel exclusivement avec les images autorisées et annotées, puis lancer `--validate-only`. Mesurer le nombre de groupes indépendants et les effectifs par classe et partition. Si les identités multi-vues ou les groupes indépendants manquent, réduire la prétention scientifique du pilote plutôt que compléter artificiellement les 60–120 paires.

### Options de source

| Source | Intérêt | Condition ou limite |
|---|---|---|
| A. Photos locales à droits connus | Recommandée en premier : contrôle direct de la provenance, des multi-vues et de l'autorisation. | Fournir images, identité vérifiable et accord d'usage ; les caches actuels n'y satisfont pas. |
| B. DeepFashion In-Shop | Benchmark adapté aux identités et vues de vêtements. | Réservé à la recherche non commerciale ; images soumises à restrictions et, pour certaines, à accord d'accès. Vérifier que le projet et l'usage projeté y sont éligibles, obtenir l'autorisation puis demander séparément l'accord de téléchargement. Aucun accès n'a été tenté. |
| C. Autre source autorisée | Possible si elle fournit licences, identités et multi-vues auditables. | Évaluer source par source ; aucune n'est approuvée par défaut. Le cache Hugging Face seul ne démontre pas ces conditions. |

Sources consultées en lecture seule : [fiche Hugging Face du cache](https://huggingface.co/datasets/ashraq/fashion-product-images-small) ; [conditions officielles DeepFashion](https://mmlab.ie.cuhk.edu.hk/projects/DeepFashion.html). La disponibilité publique d'une image ne vaut pas autorisation d'évaluation ou de redistribution.

## Contrôles et passage à 4D-B2

Contrôles existants à exécuter **dès qu'un vrai manifeste existe** : `PairManifest` vérifie les labels et la cohérence entre référence, groupes et identifiants produit ; `validate_manifest()` vérifie présence/intégrité des images, chemins, droits `authorized_for_evaluation`, doublons A-B/B-A et fuites d'image/groupe entre partitions. Aujourd'hui, `PairManifest` refuse correctement `pairs: []` ; il n'y a aucun manifeste réel à lui soumettre. Le registre de collecte n'est pas accepté comme entrée d'évaluation. Aucun test de score ni stratégie expérimentale n'a été lancé sur les images.

Pour démarrer 4D-B2 : obtenir un lot autorisé avec plusieurs vues et preuves d'identité, compléter une table d'images et droits, fixer les groupes et les partitions, annoter les paires, créer le manifeste 4D-A puis lancer sa validation seule. Décider de la pertinence d'une calibration uniquement après décompte des groupes indépendants et des trois classes dans les deux partitions. Toute inférence CLIP ou calibration ultérieure requiert une phase distincte et une validation explicite.
