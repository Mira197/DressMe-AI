# BO4 Farah — audit local Polyvore avant entraînement

## Mise à jour — 17 octobre 2026 : contrôle Colab reproductible

Les sections anciennes ci-dessous décrivent l'inventaire historique ; elles ne
remplacent pas les constats actuels. Les onze fichiers d'annotations et le Parquet
validation existent. **14 657 images ont été redécodées, sans erreur.** Aucun
Parquet train/test n'est présent. Les sources originales sont inchangées par SHA256.

| Partition | FITB source | Vue éligible après quarantaine | Images requises dans cette vue | Images validées disponibles |
|---|---:|---:|---:|---:|
| train | 16995 | 16925 | 71827 | 0 |
| validation | 3000 | 2986 | 14625 | 14657 |
| test | 15145 | 15118 | 69992 | 0 |

La vue éligible est un index dérivé documenté, **pas** une redistribution des
partitions ou une autorisation d'entraînement. Les cas ambigus, options identiques,
articles répétés, candidat déjà dans le contexte et tenues de contenu répété sont
référencés dans `evaluation/bo4_farah_polyvore_quarantine.json`. Les labels binaires
contradictoires sont quarantainés pour la tâche binaire ; un FITB à réponse source
unique n'est pas relabelé en conséquence. Aucun label historique n'est corrigé.

Chevauchements d'articles : train–valid **3 781**, train–test **84**, valid–test
**34**. Une tenue de même multiensemble d'articles apparaît dans train et validation.
Le conflit de labels test concerne les lignes source **4 967 et 20 112**, même
multiensemble d'articles, labels opposés. Les références de ces deux lignes sont
exclues de la vue binaire, sans suppression des fichiers d'origine.

**NO-GO entraînement / sélection / test indépendant** : images train/test absentes,
provenance/révision non authentifiée, disjonction non établie et droits à clarifier.
**GO technique pour démonstrations locales** avec les images validation autorisées ;
les cinq exemples présélectionnés ne sont pas un benchmark représentatif. Ne pas
entraîner sur validation. Les zéros de chevauchement de hashes entre images train/
test ne prouvent rien puisque leurs images ne sont pas disponibles.

Sources publiques revérifiées :
- [Carte Polyvore officielle](https://huggingface.co/datasets/mvasil/polyvore-outfits) : accès académique/non lucratif et copyright non détenu indiqués dans les conditions d'accès ; section licence affichant aussi CC BY 4.0 et usage commercial. Contradiction non résolue par cet audit.
- [Dépôt des auteurs](https://github.com/mvasil/fashion-compatibility) : référence méthodologique, aucun ancien code de recherche exécuté.

Fournir une preuve écrite du périmètre autorisé, dont traitement Colab, la révision
exacte, et les images train/test d'une variante réellement disjointe. Si la source
reste chevauchante, faire approuver un protocole dérivé séparé avant de filtrer
pour revendiquer une généralisation disjointe. Aucun rééchantillonnage automatique.

---


Date : 13 octobre 2026. Conclusion : **NO-GO pour l'entraînement** avec l'inventaire
actuel. Les partitions observées ne sont pas strictement disjointes par `item_id` ;
images, catégories et labels de compatibilité sont absents du dossier audité.
Aucune modification des données ni correction des partitions n'a été réalisée.

## Périmètre et méthode

Dossier : `data/bo4_farah_polyvore/`, sous BO4. Six JSON ont été analysés par Python
local en lecture seule. Seuls statistiques, structures et empreintes ont été
affichés. Aucun identifiant individuel, image ou enregistrement complet n'a été
transmis dans la sortie. Aucun pickle, téléchargement, entraînement ou Qdrant.
Le code public des auteurs a été consulté comme documentation, jamais exécuté.

Les statistiques d'identité ci-dessous concernent des **clés de catalogue source**,
pas des identités commerciales ou des quasi-doublons visuellement attestés.

## 1. Fichiers effectivement inspectés et empreintes

Tous les fichiers suivants sont JSON valides, racine liste d'objets.

| Fichier | Octets | Enregistrements |
| --- | ---: | ---: |
| `train.json` | 9 654 112 | 16 995 tenues |
| `valid.json` | 1 715 690 | 3 000 tenues |
| `test.json` | 8 364 949 | 15 145 tenues |
| `fill_in_blank_train.json` | 2 898 038 | 16 995 questions |
| `fill_in_blank_valid.json` | 513 216 | 3 000 questions |
| `fill_in_blank_test.json` | 2 536 094 | 15 145 questions |

SHA256 calculés sur les octets locaux des trois partitions :

| Fichier | SHA256 |
| --- | --- |
| `train.json` | `0a7c0f8dc60f420d133881f68fab7132966a09ed2102312e60ee603e96e4667c` |
| `valid.json` | `e3b3e2dca09333f84be8106d7922066c484605c301300314ae8e3c2ec46c7304` |
| `test.json` | `df650429c987d73b5d089f80f33ae33904dc03078d11091ca0f33f7c05bef076` |

Ces empreintes identifient la copie locale ; **aucune empreinte éditeur de la
même révision n'a été obtenue pour comparaison**. Elles ne prouvent pas l'origine.

Structures observées : tenues avec `set_id: str`, `items: list`, membres avec
`item_id: str`, `index: int`. FITB avec `question: list[str]`, `answers: list[str]`,
`blank_position: int`. Quatre options par question, sans champ explicite de label.

## 2. Provenance et comparaison documentaire

L'utilisatrice déclare avoir obtenu l'accès et placé les fichiers autorisés depuis
[la distribution mvasil](https://huggingface.co/datasets/mvasil/polyvore-outfits).
L'URL de téléchargement exacte de chaque fichier, la révision du dépôt et une
preuve d'intégrité éditeur ne sont pas établies par cet audit. La provenance est
donc **déclarée, pas authentifiée par empreintes concordantes**. Le nom d'un dossier
et la taille d'un fichier ne certifient pas une variante.

L'article original décrit la variante nondisjoint avec 53 306/5 000/10 000 tenues
train/validation/test. Sa variante disjoint indique 32 140 tenues, dont 16 995
pour train et 15 145 pour test et validation, avec séparation des articles.
[Vasileva et al., section données](https://arxiv.org/html/1803.09196).

Les effectifs locaux ne correspondent pas au triplet nondisjoint publié. Le train
local et le total train+test rappellent les nombres disjoint, mais les fichiers
locaux totalisent **35 140** tenues en incluant validation. Cette observation ne
permet ni d'authentifier la variante historique ni de conclure qu'un fichier est
erroné : une évolution de distribution ou une différence de définition doit être
clarifiée auprès de la source. Le nombre publié d'« items » ne doit pas être
automatiquement assimilé à un nombre d'IDs uniques locaux.

La carte actuelle définit disjoint comme absence d'articles partagés entre les
trois partitions ; nondisjoint autorise ce partage mais conserve les tenues
distinctes. [Définition actuelle des variantes](https://huggingface.co/datasets/mvasil/polyvore-outfits).

## 3. Identifiants, répétitions et chevauchements

Le lecteur des auteurs utilise `item_id` pour indexer les métadonnées et images,
et la combinaison `set_id`–`index` pour résoudre les références de questions.
Cela établit le rôle technique de ces clés, **pas une définition de SKU, variante
ou identité physique vérifiée**. Sans métadonnées/images, cette granularité reste
inconnue. [Lecteur public des auteurs](https://github.com/mvasil/fashion-compatibility/blob/master/polyvore_outfits.py).

| Partition | Occurrences d'articles | IDs distincts | IDs ayant plusieurs occurrences | Occurrences répétées dans une même tenue |
| --- | ---: | ---: | ---: | ---: |
| train | 85 935 | 71 967 | 9 420 | 9 |
| valid | 15 288 | 14 657 | 546 | 0 |
| test | 74 262 | 70 035 | 3 087 | 2 |

Total : 175 485 occurrences ; 152 785 IDs distincts dans l'union des partitions.
La réutilisation d'un article dans plusieurs compositions n'est pas à elle seule
une anomalie. Les répétitions au sein d'une même tenue demandent un examen de
leur contexte ; aucune n'est automatiquement supprimée.

En comptant uniquement les contextes de tenues distincts, 9 415 IDs train,
546 valid et 3 085 test apparaissent dans plusieurs tenues. Cette mesure diffère
du nombre d'IDs avec plusieurs occurrences, qui inclut les répétitions internes.

Dans chaque partition : aucun `set_id` dupliqué, aucun enregistrement de tenue
entière identique, et aucun token `set_id`–`index` associé à deux articles différents.

| Partitions | Tenues communes par ID | Articles communs par ID |
| --- | ---: | ---: |
| train–valid | 0 | 3 781 |
| train–test | 0 | 84 |
| valid–test | 0 | 34 |

**Non-conformité observée au protocole strictement disjoint par `item_id`.**
Les trois intersections ne doivent pas être additionnées comme un nombre de
produits uniques en fuite : une intersection triple éventuelle doit être traitée
séparément. Les données ne sont ni redistribuées ni renommées pour masquer ce fait.

Des chaînes d'IDs de tenues et d'articles coïncident : 9 dans train, 0 dans valid,
6 dans test. Les intersections entre namespaces de partitions différentes sont
également non nulles dans certains cas. Cela ne prouve pas une corruption :
les namespaces sont différents. Un loader doit employer des clés typées/scopées,
jamais un dictionnaire unique fusionnant `set_id` et `item_id`. Aucun conflit de
mapping token→article n'a été observé entre partitions.

## 4. Résolution FITB et convention observée

Méthode locale : construire la table token `set_id`–`index`→`item_id` depuis les
tenues de chaque partition ; identifier la tenue source des tokens de la question ;
chercher parmi les réponses le membre d'indice `blank_position` de cette tenue.
Aucune hypothèse de réponse systématiquement à l'index zéro n'est utilisée.

| Partition | Questions | Références de réponses résolues | Introuvables | Questions avec réponse source unique | Ambiguës par token source |
| --- | ---: | ---: | ---: | ---: | ---: |
| train | 16 995 | 67 980 | 0 | 16 995 | 0 |
| valid | 3 000 | 12 000 | 0 | 3 000 | 0 |
| test | 15 145 | 60 580 | 0 | 15 145 | 0 |

Toutes les questions ont une tenue source résolue ; pour chacune, son membre
d'indice `blank_position` figure dans les réponses et correspond à l'unique
token de réponse provenant de cette tenue. Aucune option n'est déjà dans la
question sous le même token.

| Partition | Réponse source en position 1 | Position 2 | Position 3 | Position 4 |
| --- | ---: | ---: | ---: | ---: |
| train | 4 263 | 4 225 | 4 272 | 4 235 |
| valid | 760 | 774 | 739 | 727 |
| test | 3 745 | 3 758 | 3 855 | 3 787 |

La réponse de reconstruction du membre masqué est ainsi **vérifiable localement
et n'est pas toujours la première**. Cette convention concorde avec le lecteur
des auteurs, qui repère les réponses par leur tenue source plutôt que par leur
position. Elle ne constitue pas un label humain de préférence ou d'incompatibilité
des autres options.

Une autre définition d'ambiguïté doit être distinguée : 27 questions train,
9 valid et 7 test ont plusieurs options dont les `item_id` appartiennent déjà
à la tenue source, même si une seule option porte son token source. La réutilisation
d'un article sous un autre token peut créer une ambiguïté de candidats au niveau
article. La vérification locale confirme que ces 43 questions proposent plusieurs
options résolvant le **même article masqué**, indépendamment du token :

| Partition | Réponse unique au niveau article masqué | Ambiguës au niveau article masqué | Introuvables |
| --- | ---: | ---: | ---: |
| train | 16 968 | 27 | 0 |
| valid | 2 991 | 9 | 0 |
| test | 15 138 | 7 | 0 |

Ne pas confondre cette ambiguïté avec celle de la clé de reconstruction, ni
attribuer automatiquement un label négatif à un distracteur qui désigne le même
article. Les questions restent inchangées ; toute convention d'évaluation future
doit documenter explicitement ce cas avant de calculer une métrique.

## 5. Annotations, catégories et images

Fichiers explicitement absents du dossier :

- `categories.csv` ;
- `compatibility_train.txt`, `compatibility_valid.txt`, `compatibility_test.txt` ;
- `polyvore_item_metadata.json`.

Aucune convention locale 0/1 de compatibilité ne peut donc être vérifiée. Les
six JSON ne contiennent ni catégories ni chemins/URLs d'images explicites.
Aucune image locale n'est disponible dans le dossier audité. Résoudre un token
vers un item ID ne signifie pas résoudre cet ID vers une image décodable.

La réutilisation des données reste conditionnée aux termes de la source : la
carte affiche CC BY 4.0 mais mentionne aussi recherche académique/non lucrative
et droits tiers. L'accès technique déclaré ne résout pas cette contradiction.
[Conditions de la distribution](https://huggingface.co/datasets/mvasil/polyvore-outfits).

## 6. Risques de fuite et décision scientifique

Les IDs partagés train–validation peuvent influencer sélection/calibration ;
les IDs partagés avec test compromettent une affirmation de généralisation à
de nouveaux articles. Sans images, doublons visuels et familles de variantes
ne peuvent pas être contrôlés. Sans catégories, les négatifs de même rôle ne
peuvent pas être validés ; sans labels, la compatibilité binaire ne peut pas
être évaluée.

**NO-GO pour l'entraînement et toute revendication de benchmark disjoint.**
GO limité à la poursuite de l'audit documentaire/local. Les résolutions FITB
constituent des contrôles de structure, pas des performances de modèle.

Prochaine action : conserver les fichiers en l'état et relever manuellement pour
chacun l'URL d'origine, la variante et la révision HF effectivement téléchargées.
Comparer les SHA256 à ceux de cette même révision, si publiés/disponibles de
manière autorisée ; demander aux auteurs une clarification des chevauchements
et effectifs. Obtenir ensuite manuellement, sous droits clarifiés, les métadonnées,
catégories, questions de compatibilité et un petit ensemble d'images correspondant.
Aucun téléchargement automatique ni correction artificielle n'est proposé.
