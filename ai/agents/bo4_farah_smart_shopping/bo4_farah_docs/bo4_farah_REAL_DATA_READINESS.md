# BO4 Farah — état réel des données et pilote, étape 4B

Inspection locale du 13 octobre 2026. Les données sont lues localement et seules
des statistiques agrégées sont sorties. Aucun téléchargement, entraînement,
extraction d'archive, pickle, Qdrant, Docker ou modification d'un autre BO.
Ce document actualise les constats historiques sans modifier les anciens rapports.

## Organisation et intégrité

Les onze fichiers Polyvore ont désormais le préfixe `bo4_farah_`, sans modification
de contenu. Le détail ancien→nouveau et les SHA256 avant/après identiques figurent
dans [la provenance](bo4_farah_DATASET_PROVENANCE.md). ABO était déjà nommé
`data/bo4_farah_abo/bo4_farah_abo-listings.tar` et n'a pas été renommé à nouveau.
Aucun fichier attendu manquant dans la liste de renommages ; aucune destination
écrasée. Les noms internes de TAR restent intacts, car aucune extraction n'a lieu.

Les sources sont déclarées par l'utilisatrice ; les révisions exactes et empreintes
éditeur ne sont pas encore établies. Un SHA256 local ne transforme pas une copie
en livraison officielle attestée. Les scripts anciens n'utilisaient aucun ancien
nom de dataset ; seuls les nouveaux outils utilisent les noms préfixés.

## Polyvore — fichiers lus et données exploitables

Les trois partitions JSON, trois FITB, trois TXT de compatibilité, métadonnées
JSON et catégories CSV sont présents, parsés et typés par
`data/bo4_farah_polyvore_loader.py`. Les 35 140 tenues et leurs 152 785 IDs
d'articles distincts restent inchangés.

Métadonnées : **251 008 entrées**, toutes munies de `category_id`,
`semantic_category`, `title`, `description`, `url_name`, `catgeories` (orthographe
source préservée) et `related`. Les cinq premiers champs sont des chaînes ;
`catgeories` et `related` sont des chaînes ou listes. Les titres/descriptions
restent en mémoire ; aucun texte de produit n'est publié ici. Tous les articles
référencés par les tenues trouvent leur entrée de métadonnées.

Catégories : CSV **sans en-tête**, 224 lignes de trois colonnes, première colonne
numérique. 159 IDs distincts ; 34 IDs ont plusieurs lignes et 26 ont plusieurs
combinaisons différentes des deux autres colonnes. Ces répétitions sont préservées ;
leur signification doit être vérifiée avant d'en faire un mapping univoque. On
ne nomme pas artificiellement les colonnes d'une source sans en-tête. Tous les
`category_id` des métadonnées apparaissent dans cette première colonne.

Les 11 catégories sémantiques observées sont : tops, bottoms, jewellery, shoes,
outerwear, scarves, sunglasses, bags, hats, all-body, accessories. Le loader
demande une table BO4 explicite ; absence de mapping→`unknown`. Une catégorie
générique `all-body` ne devient pas automatiquement une robe. L'inspection
d'une taxonomie ne prouve pas la pertinence culturelle tunisienne.

| Partition source | Tenues | Questions de compatibilité | Label 1 | Label 0 |
| --- | ---: | ---: | ---: | ---: |
| train | 16 995 | 33 990 | 16 995 | 16 995 |
| valid | 3 000 | 6 000 | 3 000 | 3 000 |
| test | 15 145 | 30 290 | 15 145 | 15 145 |

Les TXT sont des lignes label entier puis tokens `set_id_index`. Toutes leurs
références se résolvent dans la partition correspondante. Toutes les lignes de
label 1 reproduisent la séquence d'une tenue source : cela soutient la convention
de positif de cooccurrence, pas une validation humaine universelle. Les labels 0
restent ceux fournis, sans attribuer de labels aux distracteurs FITB.
**Une ligne test de label 0 reproduit exactement une tenue source** : contradiction
à clarifier, conservée dans le diagnostic `label_zero_matches_source`.

Les chevauchements d'IDs persistent : train–valid 3 781, train–test 84,
valid–test 34. Aucun doublon d'ID de tenue ; répétitions internes d'articles :
9 occurrences train, 0 valid, 2 test. La copie locale ne satisfait donc pas une
disjonction stricte par article. Aucun resplit, retrait ou relabeling automatique.
La résolution FITB est complète, avec 27/9/7 questions ambiguës au niveau de
l'article masqué et une réponse source répartie sur les quatre positions.

**Images Polyvore : zéro fichier local dans le dossier audité.** Les métadonnées
lues n'ont pas de champ de chemin image. Une relation catalogue→JPEG attendue
par le code public n'est pas une image localement décodée.

### Loader réellement créé et frontières

`load_polyvore(root, provenance=...)` lit uniquement les onze fichiers préfixés
du format réellement observé, conserve les splits et labels source et ne charge
jamais `typespaces.p`. Il retourne des contrats source typés en mémoire ;
`bundle.audit()` fournit seulement les agrégats. Erreurs de parsing rapportées
sans reproduire les enregistrements dans les messages du loader.

`dataset_items(split, image_paths=..., category_mapping=...)` réutilise
`DatasetItem`, garde l'identité physique à `None`, et utilise le catalogue comme
groupe source anti-fuite attesté. Les chemins doivent provenir d'un inventaire
local explicite, sans recherche Internet. `valid`→`validation` est une convention
d'adaptation déclarée, sans changer le fichier source.

`outfit_records(split)` réutilise `OutfitRecord`, laisse le label publié à `None`
et refuse les articles répétés selon le contrat existant. Les records source
sont intégralement conservés par le loader ; aucune conversion qui supprime
silencieusement les répétitions. Les questions de compatibilité conservent leur
entier source et leur numéro de ligne technique. Elles peuvent constituer une
entrée future de classification après adjudication, sans confondre question,
tenue publiée et annotation humaine.

**Statut Polyvore : GO pour lecture typée/audit ; NO-GO pour entraînement.**
Blocages : images, chevauchements incompatibles avec la revendication disjoint,
contradiction de label, ambiguïtés FITB et révision/droits à clarifier. L'accès
technique déclaré n'est pas une autorisation universelle : les conditions
contradictoires de la carte source restent celles signalées par les rapports
précédents. Ne pas annoncer de métriques AUC/PR-AUC/FITB avant évaluation réelle.

## ABO — contenu de l'archive réellement inspecté

Archive locale de **87 480 320 octets**. Inventaire de 20 membres, aucun chemin
absolu/traversée/lien/dévice dangereux. Seuls les 16 fichiers `.json.gz` de listings
ont été lus comme JSON par ligne, en streaming **sans extraction** ; README et
licence internes n'ont pas été exécutés, les autres membres ne sont pas parsés
comme produits. Limites de ressources : taille de membre, ligne décompressée et
volume décompressé par membre ; ce sont des protections techniques, pas des
seuils scientifiques de qualité.

Format réel : `item_id` chaîne, `product_type` liste d'objets avec `value` chaîne,
`main_image_id` chaîne optionnelle, `other_image_id` liste de chaînes optionnelle.
Les attributs descriptifs sont généralement des listes ; aucun nom, description
ou identifiant individuel n'est reproduit. Les IDs produits et images restent
distincts ; les identités ne sont pas fabriquées depuis une catégorie.

| Observation | Effectif |
| --- | ---: |
| Enregistrements de listings | 147 702 |
| Item IDs distincts | 145 615 |
| Occurrences supplémentaires d'item IDs | 2 087 |
| Enregistrements avec au moins deux image IDs distincts | 137 940 |
| Enregistrements avec un seul image ID | 9 596 |
| Enregistrements sans image ID | 166 |
| Types produits distincts | 576 |

Les listings répétés ne sont pas fusionnés ou supprimés. Leur contexte
marketplace/pays/variante doit être vérifié avant d'interpréter `item_id` comme
identité scientifique définitive. La multiplicité des références ne prouve pas
qu'il existe plusieurs vues décodables différentes d'un même objet.

### Filtre candidat explicite et adéquation

L'inspecteur fournit trois ensembles conservateurs de **types observés**,
documentés dans le code. Ils constituent une sélection initiale, pas une taxonomie
mode exhaustive validée. Les types ambigus tels que ACCESSORY, BAG et FASHIONOTHER
restent exclus jusqu'à examen ; tous les autres types ne sont pas déclarés
« inconnus » ou « non mode » par défaut. La sélection ne repose pas sur un titre
interprété par un modèle.

| Groupe candidat | Enregistrements | IDs distincts | Enregistrements multi-image | IDs avec un record multi-image |
| --- | ---: | ---: | ---: | ---: |
| Chaussures | 16 819 | 15 668 | 16 527 | 15 393 |
| Habillement retenu | 50 | 49 | 43 | 42 |
| Accessoires mode retenus | 2 565 | 2 557 | 1 852 | 1 844 |

Les 19 434 enregistrements retenus représentent **13,16 %** des listings selon
ce filtre explicite ; ce n'est pas une estimation exhaustive de tous les produits
mode. Ne pas confondre enregistrements et IDs uniques, ni additionner sans contrôle
des groupes d'IDs pouvant éventuellement se recouper.

Dans la sélection, **18 648 image IDs sont référencés par plusieurs item IDs**.
Il faut donc grouper également les relations d'images partagées pour éviter
des fuites entre train/validation/test. Cela peut refléter des variantes ou
des réutilisations d'images, pas une annotation automatique de doublon physique.

**Images ABO et table image ID→chemin local : non disponibles dans ce périmètre.**
Les références ne sont pas vérifiées par décodage. La documentation officielle
décrit la table d'images séparée et publie CC BY 4.0 avec attribution ; aucun
corpus d'images n'a été téléchargé.
[Documentation officielle ABO](https://amazon-berkeley-objects.s3.us-east-1.amazonaws.com/index.html).

**Statut ABO : GO conditionnel pour préparer un pilote d'identité de chaussures ;
NO-GO pour entraînement et choix définitif général de redondance vestimentaire.**
La couverture d'habillement retenue est trop restreinte pour étayer aujourd'hui
un moteur général de garde-robe ; ce constat n'est pas un seuil de performance
inventé. Le candidat chaussures présente des relations multi-images à vérifier
visuellement, mais aucune annotation de quasi-doublon. Aucun loader complet
d'images ABO n'est créé avant cette validation.

Si l'objectif prioritaire porte sur hauts/bas/robes, envisager DeepFashion In-shop
comme alternative spécialisée d'identité multi-vues, avec ses restrictions
d'accès académiques et un mapping inspecté. L'utiliser comme alternative à étudier,
pas comme dépendance bloquante ni téléchargement automatique.
[Source officielle de l'alternative](https://mmlab.ie.cuhk.edu.hk/projects/DeepFashion/InShopRetrieval.html).

## Pilotes et préparation scientifique suivante

### Polyvore compatibilité

Obtenir manuellement un petit lot d'images autorisées avec index explicite et
noms locaux préfixés, conserver item IDs et source/révision. Sélectionner tenues
et questions avant toute performance, selon catégories/contexte à couvrir et
ressources disponibles, sans prétendre à une taille optimale. Clarifier la
version et les chevauchements avec la source ; conserver les partitions livrées.
Une éventuelle partition BO4 dérivée devra être séparée, nommée et justifiée,
jamais présentée comme une correction silencieuse de l'officiel.

Après validation images/labels/splits, commencer par une régression logistique
de compatibilité explicable sur catégories/métadonnées observées. AUC-ROC,
Average Precision (convention PR-AUC précisée), F1 au seuil validation seulement
si les deux classes sont évaluables et les incohérences traitées de façon déclarée.
FITB accuracy utilise la cible de reconstruction vérifiée ; traiter séparément
les 43 ambiguïtés et documenter dénominateurs/couverture avant calcul, sans changer
les labels des distracteurs. Un score de similarité n'est pas un label de tenue.

### ABO identité multi-vues

Fournir manuellement la table officielle image ID→chemin et un petit lot autorisé
de chaussures correspondant aux listings, sans archive complète. Vérifier
intégrité, vues différentes, sens des item IDs et familles/marketplaces ; grouper
produits, variantes attestées et images partagées avant tout split. Une sélection
réduite ne prétend pas reproduire le benchmark multivue officiel ABO.

Première baseline après validation : CLIP partagé gelé, sans modifier `ai/vision`,
retrieval même item entre vues distinctes. Precision@K/Recall@K seulement sur pools
et positifs définis ; versions/processor figés, coût et couverture observés.
Comparer ultérieurement FashionCLIP sur les mêmes splits/pools avec calibration
sur validation, sans téléchargement ou expérience à cette étape.

### Quasi-doublons et évaluation indépendante

Créer ultérieurement des paires BO4 annotées à identité différente et catégorie
comparable, avec substituabilité, contexte, justification et incertitude. Doubles
annotations/adjudication selon le protocole existant, négatifs difficiles
confirmés, séparation par familles avant paires. Même item, proximité visuelle,
redondance d'achat et compatibilité sont quatre notions distinctes. Le budget
reste une contrainte déclarée en Decimal, sans label DL artificiel.

**LookBench reste réservé au test indépendant** : aucune donnée LookBench n'est
utilisée pour entraînement, sélection, calibration, négatifs minés ou choix de
seuil. Avant future évaluation, vérifier droits, version, queries/gallery/labels
et chevauchements produit/image avec les corpus de développement. Aucun fichier
LookBench n'a été inspecté ici et aucune performance n'est annoncée.

## Reproductibilité, tests et limites

Les fichiers créés sont deux outils Python, un test synthétique et deux documents.
Tous les nouveaux noms portent `bo4_farah_`. Les tests antérieurs sont préservés.
Les fixtures recréent uniquement les structures observées, sans copie de données
réelles ; temporaires sous BO4 avec nettoyage garanti. Le réseau, les imports
CLIP/Qdrant et le chargement pickle sont bloqués pendant le test d'exécution.
Les hash de sources synthétiques vérifient que les loaders ne modifient rien.

Commande :

```powershell
python -B -m pytest -p no:cacheprovider -o "python_files=bo4_farah_test_*.py" ai/agents/bo4_farah_smart_shopping/tests/ -q
git status --short
```

Les objets source peuvent contenir des IDs/texte pour l'usage strictement local :
ne jamais imprimer le bundle complet ni ses records ; utiliser uniquement
`bundle.audit()` et `inspect_abo()` pour un terminal ou rapport. Les protections
de parsing ne constituent pas une preuve de droits ni de représentativité.
Ce travail prépare les entrées, sans créer d'annotations, métriques de modèle,
embeddings, manifeste fictivement approuvé ou décision BUY.
