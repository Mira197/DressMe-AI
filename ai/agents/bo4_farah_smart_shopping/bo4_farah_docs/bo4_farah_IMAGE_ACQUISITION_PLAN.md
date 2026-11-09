# BO4 Farah — acquisition limitée et validation de vraies images

Date : 13 octobre 2026. Livrable documentaire uniquement : aucun dataset,
image ou modèle téléchargé, aucun nouveau loader, aucune source modifiée.
Les analyses privées Polyvore sont effectuées localement ; seules des statistiques
et références de lignes sortent du script. Aucun compte HF authentifié utilisé.

## 1. Situation utilisable maintenant

Les onze fichiers Polyvore préfixés sont disponibles, avec loader typé, catégories,
métadonnées, labels TXT et FITB. Ils permettent des audits de relations, pas encore
des expériences de vision : les images locales sont absentes. Les constats de
[readiness](bo4_farah_REAL_DATA_READINESS.md) et les SHA256 de
[provenance](bo4_farah_DATASET_PROVENANCE.md) restent valables.

ABO reste un complément candidat **chaussures**, pas le dataset principal de
redondance vestimentaire. LookBench reste un test indépendant, sans entraînement,
calibration, mining de négatifs ou sélection d'hyperparamètres sur ses produits.
DeepFashion In-shop demeure un candidat d'identité spécialisé, sous accès autorisé.

## 2. Polyvore : relations et contradiction précisément localisée

La clé catalogue `item_id` joint les membres de tenues aux métadonnées. `category_id`
et `semantic_category` sont observés dans ces dernières ; la CSV n'est pas une
table univoque démontrée pour tous les IDs. Les références TXT/FITB utilisent
le couple tenue–index, résolu vers le catalogue. Ce couple n'est ni un chemin
d'image ni une identité commerciale inventée.

Le code historique attend des JPEG indexés par item ID ; c'est un **format attendu
par le lecteur**, pas une correspondance locale image–article vérifiée. Les
métadonnées locales ne contiennent pas de chemin image explicite.
[Lecteur des auteurs](https://github.com/mvasil/fashion-compatibility/blob/master/polyvore_outfits.py).

### Contradiction test, sans reproduire les IDs

Dans `data/bo4_farah_polyvore/bo4_farah_compatibility_test.txt`, lignes non modifiées,
numérotation physique à partir de 1 :

| Référence locale | Constat |
| --- | --- |
| Ligne 4 967 | Label 1 ; deux références de membres. |
| Ligne 20 112 | Label 0 ; exactement les mêmes deux références, dans le même ordre. |
| `bo4_farah_test.json`, objet à la position 4 967 (index 1-based de la liste) | Tenue source correspondant à cette séquence. |
| SHA256 de la séquence de tokens, JSON compact UTF-8 | `8c429e7a8c4c5f03737980915aa3a4c5a090a65e8d1ce06f8f398bd733db91c2` |

La contradiction est donc entre deux labels source, pas une erreur de cosinus.
La taille ou l'ordre d'une option FITB ne la résout pas. Conserver les deux lignes
et demander une clarification de version/source ; aucune suppression ou inversion
automatique. Tout traitement expérimental futur doit être déclaré séparément.
Les chevauchements 3 781/84/34 et les 43 ambiguïtés FITB au niveau article restent
des blocages à une revendication de benchmark strictement disjoint.

### Distribution avec images : ce qui est vérifié

La carte et son README déclarent des configurations Parquet disjoint/nondisjoint
avec train/validation/test, et une modalité image. **Le contenu des Parquet, leurs
colonnes et leur stockage des images ne sont pas inspectés**. Le listing public
est restreint ; les tentatives d'ouvrir `data/disjoint` n'ont pas fourni les tailles
et le contenu attendus. Aucune taille Parquet ni présence de bytes image n'est
certifiée ici. L'accès technique de l'utilisatrice ne donne pas accès à son compte
pour cette tâche.
[README officiel](https://huggingface.co/datasets/mvasil/polyvore-outfits/blob/main/README.md),
[listing data](https://huggingface.co/datasets/mvasil/polyvore-outfits/tree/main/data).

Les chemins Parquet **déclarés** sont `data/disjoint/train.parquet`,
`data/disjoint/validation.parquet`, `data/disjoint/test.parquet`. Ils ne constituent
pas des fichiers locaux, ni une garantie que les noms des colonnes correspondent
aux JSON historiques. Un téléchargement complet n'est pas recommandé tant que
taille, droits et possibilité de sous-ensemble ne sont pas établis.

Les conditions Polyvore affichent CC BY 4.0 et comportent aussi des restrictions
d'accès académique/non lucratif et des droits tiers ; cette contradiction demeure
à clarifier. Ne pas substituer une licence de code à celle des images.
[Conditions de la source](https://huggingface.co/datasets/mvasil/polyvore-outfits).

### Actions manuelles exactes pour Polyvore

1. Ouvrir la source dans votre navigateur authentifié, relever la révision exacte,
   la variante et la taille de chaque fichier image-backed proposé ; ne partager
   aucun token d'accès. Demander aux auteurs le périmètre autorisé des images et
   une clarification des deux lignes contradictoires et des chevauchements.
2. Vérifier si une distribution séparée permet la sélection d'images par item ID
   ou si un export limité avec IDs est proposé. Demander un lot limité si seuls
   de gros fichiers sont disponibles ; cette possibilité **n'est pas confirmée**.
3. Ne télécharger que les images et l'index nécessaires à quelques tenues/questions
   choisies à l'avance selon catégories, disponibilité et ressources. Les pools
   doivent inclure tous les articles des questions sélectionnées, y compris les
   candidats négatifs ; ne pas déduire de nouveaux labels des distracteurs FITB.
4. Si l'unique livraison est Parquet, inspecter d'abord localement son schéma après
   acquisition autorisée limitée ; préserver les vrais champs d'identification.
   Si les images sont embarquées, une extraction sélective future doit conserver
   l'item ID et la référence de ligne/version. Si la source permet un parcours
   partiel distant, il doit être explicitement autorisé et maîtriser transfert et
   cache ; ne pas croire que `split[:N]` garantit un petit téléchargement.
5. Enregistrer chaque copie avec un nom `bo4_farah_...` sous BO4, jamais sous un
   cache global. Conserver un index explicite ID→nom local→référence source→SHA256.
   Ne pas renommer l'item ID pour suivre le nom de l'image.

Statut : **NO-GO entraînement ; GO pour demander/préparer un échantillon autorisé**.
Aucun lot complet minimal en octets ne peut être annoncé sans inventaire accessible.

## 3. LookBench real_studio_flat : preuves publiques et incertitudes

Le README public déclare deux Parquet :

| Split | Chemin source déclaré | Taille en octets |
| --- | --- | --- |
| query | `v20251201/real_studio_flat/query.parquet` | Non vérifiée : listing de ce dossier inaccessible via l'outil. |
| gallery | `v20251201/real_studio_flat/gallery.parquet` | Non vérifiée : même limitation. |

Il annonce 1 011 queries et un corpus de 62 226 images, ainsi que des features
`image`, `category`, `main_attribute`, `other_attributes`, `bbox`, `item_ID`,
`task`, `difficulty`. La feature image est déclarée comme Image, les autres comme
chaînes. Le texte décrit aussi `item_id` en minuscules : **conserver la casse
réellement inspectée**, pas la corriger par supposition. La carte affiche Apache-2.0.
[README et configurations](https://huggingface.co/datasets/srpone/look-bench/blob/main/README.md).

La prévisualisation publique affiche des images, mais le sous-ensemble rendu par
défaut était différent de real_studio_flat ; cela ne vérifie pas les bytes image
de ce dernier. Aucun Parquet LookBench n'a été obtenu ou décodé localement. Les
catégories exactes et l'espace d'identifiants propres à cette configuration restent
à inspecter. La licence affichée doit être conservée avec sa révision et ses
notices ; vérifier la portée sur les images de sites tiers, pas seulement le code.

### Point scientifique : ne pas assimiler pertinence et identité

Le README parle de produit exact, mais l'article décrit pour RealStudioFlat des
candidats sélectionnés par attribut principal et classés par autres attributs
communs. Les métriques fine/coarse Recall et nDCG sont définies selon catégorie
et attributs, pas uniquement égalité d'un SKU attesté. La présence d'un champ
`item_ID` ne prouve donc pas, seule, une identité physique query–gallery.
[Construction et évaluation publiées](https://arxiv.org/html/2601.14706).

Conséquence : LookBench peut rester un benchmark indépendant de retrieval selon
son protocole officiel ; **NO-GO pour le présenter actuellement comme un benchmark
d'identité produit attestée**. Confirmer le rôle de l'ID et les annotations de
pertinence dans la version effectivement reçue. Aucun label de quasi-doublon
commercial ne sera dérivé de proximité d'attributs.

### Plus petit ensemble cohérent proposé

Pour un test purement mécanique de retrieval d'identité, il faut au minimum une
query, une autre vue du même produit **attesté**, et un candidat d'identité différente.
Ce minimum logique vérifie une jointure/ranking ; il ne donne pas une estimation
scientifique de performance. Il ne peut être construit à partir de LookBench
sans preuve préalable de ces identités.

Pour un mini-test de son protocole de pertinence, sélectionner des queries selon
une règle indépendante du score modèle, puis conserver leurs positifs annotés,
grades et distracteurs définis. Un corpus réduit change la difficulté : rapporter
taille et règle du pool, ne pas comparer son résultat au benchmark complet.
Les effectifs optimaux ne sont pas fixés sans étude de couverture/incertitude.

### Actions manuelles exactes pour LookBench

1. Ouvrir [Files and versions](https://huggingface.co/datasets/srpone/look-bench/tree/main),
   fixer une révision puis naviguer vers `v20251201/real_studio_flat`. Relever les
   tailles et licences/notices avant de télécharger. Ne pas lancer
   `load_dataset` global, qui pourrait récupérer un corpus entier et créer des caches.
2. Demander ou obtenir un export limité query+gallery+pertinence si les Parquet
   sont trop gros. La possibilité d'un export manuel limité **reste à vérifier** ;
   aucun filtrage de quelques lignes ne garantit un faible transfert de bytes.
3. Après acquisition autorisée, inspecter localement schéma, types effectifs,
   encodage `image`, IDs et clés de jointure. Conserver les rôles query/gallery.
   Ne pas inventer un mapping avec les IDs Polyvore/ABO ou un SKU depuis un index.
4. Isoler copies et futures sorties sous BO4, toutes préfixées `bo4_farah_` ; conserver
   l'index et la provenance. Aucun loader supplémentaire avant inspection réelle.

Statut : **GO étude/acquisition limitée sous conditions ; NO-GO expérience locale
aujourd'hui**, faute de fichiers et de relation de pertinence/identité validés.

## 4. Validation commune des images et prévention des fuites

Pour chaque source : index des IDs source/observations, chemins locaux relatifs,
version, rôle de partition, licence/périmètre et empreinte. Le nom local peut être
technique ; il n'est pas une identité. Ne jamais écraser les onze fichiers ou
l'archive ABO pour ajouter des références d'images.

Utiliser Pillow en lecture seule : existence, `Image.open(...).verify()`, réouverture
et décodage `load()`, dimensions/format et hash. Conserver erreurs et couverture ;
ne pas considérer un simple JPEG nommé selon un item ID comme une correspondance
authentifiée. Les protections de décompression et limites de ressources restent
actives. Les checksums/images non décodées ne remplacent pas les données manquantes.

Contrôler doublons exacts puis variantes visuelles, intersections produit/famille
entre corpus de développement et test, et images partagées entre IDs. Pour
Polyvore, préserver les splits livrés et annoter leur non-disjonction actuelle.
Pour ABO complément chaussures, grouper les références partagées avant splits.
LookBench reste hors entraînement, sélection de modèles/hyperparamètres,
calibration et négatifs minés. Une calibration produit/pool issue du test serait
une contamination, même sans entraînement du backbone.

Un modèle figé peut être évalué sur LookBench après validation et gel du protocole ;
les décisions d'amélioration fondées sur ses résultats rendent les itérations
suivantes exploratoires sur ce snapshot. Prévoir un nouveau holdout/snapshot pour
une nouvelle affirmation confirmatoire. L'incertitude sur le préentraînement des
encodeurs doit aussi être documentée, sans prétendre prouver l'absence de fuite.

## 5. GO/NO-GO et prochain ordre d'action

| Usage | Maintenant | Condition pour progresser |
| --- | --- | --- |
| Audit/chargement typé Polyvore | GO | Préserver sources et diagnostics. |
| Acquisition d'un lot Polyvore | GO conditionnel | Images/index réellement proposés, périmètre autorisé, taille acceptable. |
| Entraînement de compatibilité Polyvore | NO-GO | Images validées, révision/splits/labels et ambiguïtés clarifiés. |
| Évaluation indépendante LookBench | NO-GO local | Fichiers limités validés, protocole officiel compris et modèle déjà figé. |
| Identité produit sur LookBench | NO-GO faute de preuve | Relations d'identité attestées ; sinon rester en retrieval par attributs. |
| ABO complément chaussures | GO pour préparer un pilote ; pas pour entraînement | Index et vraies vues vérifiées, identités et partages d'images audités. |
| ABO principal vêtements | Non retenu | Décision de périmètre conservée. |

Première action concrète : dans votre navigateur HF, relever la révision et la
distribution image-backed Polyvore accessible, ses tailles et son schéma annoncé,
puis demander un lot limité avec correspondance item ID si aucune sélection sûre
n'est proposée. En parallèle, demander clarification de la contradiction locale
aux lignes indiquées, sans envoyer le dataset complet. Ne pas créer de fausses
images ou correspondances pour avancer.

La première baseline de vision attendra cette validation : CLIP partagé gelé pour
retrieval, et baseline de compatibilité explicable sur labels contextualisés.
Aucun poids n'est acquis ici. BO4 conserve ses outils autonomes et son interface
indépendante ; collection réservée `dressme_bo4_farah_shopping_knowledge` inchangée,
sans Qdrant, LangGraph, frontend ou orchestrateur à cette étape.
