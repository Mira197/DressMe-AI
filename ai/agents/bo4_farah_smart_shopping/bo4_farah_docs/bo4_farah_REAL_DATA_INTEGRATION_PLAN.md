# BO4 Farah — plan d'intégration de données réelles, étape 4A

Consultation : **13 octobre 2026**. Statut : vérification documentaire et du code
public des auteurs ; aucune acquisition de données ni exécution de modèle.

Les cinq documents demandés, les contrats, le validateur et la préparation des
splits BO4 ont été examinés en lecture seule. Les contrats restent inchangés.
Les constats ci-dessous distinguent **documentation vérifiée**, **format attendu
par un code public vérifié**, **listing visible** et **contenu réel non inspecté**.
Une page accessible ne prouve ni une autorisation obtenue ni une archive exploitable.

## 1. Sources effectivement vérifiées

| Référence | Consultation effectuée | Portée de la preuve |
| --- | --- | --- |
| [In-shop, CUHK](https://mmlab.ie.cuhk.edu.hk/projects/DeepFashion/InShopRetrieval.html) | Page du benchmark. | Identités/paires, types, boîtes, images et partitions annoncés ; pas d'archive inspectée. |
| [DeepFashion, CUHK](https://mmlab.ie.cuhk.edu.hk/projects/DeepFashion.html) | Page de téléchargement et accord. | Procédure d'accès et lien vers MMFashion, boîte à outils des auteurs/partenaires. |
| [Accord DeepFashion](https://mmlab.ie.cuhk.edu.hk/projects/DeepFashion/DeepFashionAgreement.pdf) | PDF d'une page consulté dans le navigateur. | Texte des restrictions ; aucune signature soumise. |
| [Préparation MMFashion](https://mmfashion.readthedocs.io/en/latest/DATA_PREPARATION/) | Documentation de la boîte à outils reliée par la page CUHK. | Organisation de référence ; ne prouve pas le contenu d'une archive obtenue aujourd'hui. |
| [Annotations In-shop MMFashion](https://mmfashion.readthedocs.io/en/latest/dataset/IN_SHOP_DATASET/) | Description des fichiers et partitions. | Format documentaire précis de certaines tables ; descriptions d'identités partiellement incomplètes. |
| [Polyvore, distribution des auteurs](https://huggingface.co/datasets/mvasil/polyvore-outfits) | Carte dataset publique. | Accès restreint, conditions contradictoires et description des splits. |
| [README Polyvore](https://huggingface.co/datasets/mvasil/polyvore-outfits/blob/main/README.md) | YAML/configurations visibles. | Chemins Parquet déclarés, pas schéma des colonnes. |
| [Listing Polyvore](https://huggingface.co/datasets/mvasil/polyvore-outfits/tree/main) et [listing disjoint](https://huggingface.co/datasets/mvasil/polyvore-outfits/tree/main/disjoint) | Noms de fichiers visibles sans accepter le gate. | Présence annoncée des métadonnées et questions historiques ; aucun contenu récupéré. |
| [Dépôt des auteurs](https://github.com/mvasil/fashion-compatibility) | README et référence de distribution. | Relie la version ECCV 2018 à cette source ; licence du code distincte des images. |
| [Lecteur Polyvore des auteurs](https://raw.githubusercontent.com/mvasil/fashion-compatibility/master/polyvore_outfits.py) | Code lu, jamais exécuté. | Clés/relations et parsing attendus par l'implémentation historique. |
| [Vasileva et al., article v2](https://arxiv.org/html/1803.09196) | Sections données, splits et négatifs. | Protocole scientifique publié, pas attestation du contenu d'une livraison actuelle. |

Le lien Google Drive de DeepFashion a été ouvert depuis la page officielle mais
n'a pas fourni un inventaire exploitable via l'outil de navigation. Des tentatives
d'accès à des fichiers source MMFashion ont échoué ; la documentation publiée
reste la preuve disponible. Aucun contournement d'accès restreint n'a été tenté.
Les révisions exactes des futures archives devront être consignées ; les liens
`main`/`master` ne constituent pas des versions immuables.

## 2. Conditions d'accès et disponibilité réelle

### DeepFashion In-shop

La page CUHK demande l'accord signé envoyé depuis une adresse institutionnelle
pour obtenir les mots de passe de certaines archives. Elle propose Google Drive
et une autre source de distribution ; la page In-shop annonce images et annotations.
Cette procédure est documentée, mais aucun mot de passe, accord accepté ou image
décodable n'a été obtenu ici. L'accès aux images est donc **non confirmé pour BO4**.
[Instructions officielles](https://mmlab.ie.cuhk.edu.hk/projects/DeepFashion.html).

Action future : demande effectuée par l'étudiante/l'établissement, puis acquisition
manuelle d'un échantillon ou accès à une copie institutionnelle autorisée. Si la
source n'offre qu'une archive volumineuse, demander une solution autorisée limitée
plutôt que lancer son téléchargement dans cette étape.

### Polyvore Outfits

La carte exige un accès approuvé lié à une affiliation de recherche et le partage
de coordonnées. Le listing affiche explicitement que les fichiers peuvent être
listés mais pas consultés. Aucune acceptation de conditions, authentification ou
demande n'a été faite. La présence d'images est annoncée par la carte et attendue
par le lecteur historique ; leur intégrité/disponibilité pour BO4 n'est pas vérifiée.
[Carte et accès](https://huggingface.co/datasets/mvasil/polyvore-outfits),
[listing public](https://huggingface.co/datasets/mvasil/polyvore-outfits/tree/main).

Action future : clarifier les termes auprès des auteurs puis demander l'accès
manuellement. Ne pas utiliser un miroir pour contourner ces conditions.

## 3. Statut des licences et restrictions

DeepFashion impose recherche non commerciale et limites à la copie/publication/
redistribution, avec exception de copies internes sur un site d'une organisation.
Les droits des images ne sont pas détenus par le laboratoire. Ce n'est pas une
licence ouverte MIT ou CC BY. Vérifier aussi la publication des images, embeddings
et dérivés avant soutenance ou mise en ligne ; aucune permission nouvelle n'est
déduite du caractère académique de DressMe.
[Accord officiel](https://mmlab.ie.cuhk.edu.hk/projects/DeepFashion/DeepFashionAgreement.pdf).

Polyvore affiche CC BY 4.0 et autorise commercial/non commercial dans sa section
licence, tandis que sa section accès limite l'usage à la recherche académique
non lucrative et rappelle les droits tiers. **Contradiction non résolue** : une
confirmation écrite de périmètre reste nécessaire. La BSD-3-Clause du dépôt de
code ne résout pas les droits sur images ou métadonnées.
[Conditions de la carte](https://huggingface.co/datasets/mvasil/polyvore-outfits),
[dépôt de code](https://github.com/mvasil/fashion-compatibility).

Pour les manifestes futurs : `pending` tant que l'accès/périmètre n'est pas
clarifié, ou `restricted` pour consigner des restrictions attestées. Ne remplir
`verified_for_scope` qu'avec evidence, périmètre et responsable réels ; une licence
affichée ne suffit pas. Aucun manifeste de données réelles n'est créé ici.

## 4. Formats vérifiés et limites de vérification

Les noms sources ci-dessous sont des références documentaires, **pas des fichiers
créés dans BO4**.

### 4.1 DeepFashion In-shop

MMFashion documente `Anno/`, `Eval/` et `Img/`, notamment
`Eval/list_eval_partition.txt`, `Anno/list_bbox_inshop.txt` et
`Anno/list_item_inshop.txt`. Cette arborescence est une référence de préparation,
pas un chemin local supposé existant.
[Organisation documentée](https://mmfashion.readthedocs.io/en/latest/DATA_PREPARATION/).

| Information | Format documentaire vérifié |
| --- | --- |
| Images | JPEG ; versions retrieval et haute résolution distinguées. |
| Partitions | Première ligne : effectif ; deuxième : en-têtes ; suivantes : nom d'image, item ID, statut d'évaluation. |
| Statuts | `train`, `query`, `gallery` ; pas de label littéral `validation` établi ici. |
| Boîtes | Deux lignes de préambule puis nom d'image, type de vêtement, pose et coordonnées. |
| Types larges | Codes 1/2/3 décrits comme haut/bas/corps entier. |
| Identités | Table d'items annoncée, mais sa section de description est incomplète ; vérifier ses lignes réelles avant parser. |

[Détails MMFashion In-shop](https://mmfashion.readthedocs.io/en/latest/dataset/IN_SHOP_DATASET/).

Le lien multi-vues pourra être établi par **égalité d'item ID attesté dans la
table de partition**, sans utiliser le cosinus comme identité. Vérifier au pilote
la portée de cet ID, les variantes, la cohérence des tables et le partage attendu
query/gallery. Aucun label de quasi-doublon ou de compatibilité n'est établi.
Les codes de région corporelle ne suffisent pas à distinguer chemise/manteau,
robe/combinaison ; la taxonomie fine et son mapping restent à inspecter.

Le paragraphe introductif MMFashion mentionne génériquement train/validation/test,
mais sa section détaillée énumère train/query/gallery. Retenir les valeurs des
lignes effectivement obtenues, pas l'introduction générique. L'absence de fuite
par produit doit être vérifiée dans les données ; query et gallery doivent
partager des identités **à l'intérieur** de l'évaluation de retrieval.

### 4.2 Polyvore : distinguer format historique et distribution Parquet

Le README déclare les configurations disjoint/nondisjoint et, pour chacune,
des fichiers Parquet train/validation/test sous `data/`. La liste du répertoire
historique `disjoint/` expose également JSON de splits, questions FITB et fichiers
texte de compatibilité. **Aucune colonne Parquet, ligne JSON ni image n'a été
inspectée** ; une équivalence entre ces deux représentations n'est pas démontrée.
[Configurations déclarées](https://huggingface.co/datasets/mvasil/polyvore-outfits/blob/main/README.md),
[fichiers historiques listés](https://huggingface.co/datasets/mvasil/polyvore-outfits/tree/main/disjoint).

Le lecteur historique des auteurs attend :

- tenues JSON avec `set_id`, liste `items`, et, par membre, `item_id`/`index` ;
- métadonnées indexées par item ID, notamment `semantic_category`, `title`, `url_name` ;
- correspondance token tenue–index vers item ID pour les questions ;
- compatibilité en texte : un entier puis des tokens d'articles ;
- FITB en JSON avec `question` et `answers` ; images attendues sous forme JPEG.

Ces noms viennent du **code**, pas d'un échantillon réel obtenu. Types exacts,
valeurs manquantes, catégories exhaustives et convention des labels binaires
restent à confirmer dans les fichiers autorisés.
[Lecteur des auteurs](https://raw.githubusercontent.com/mvasil/fashion-compatibility/master/polyvore_outfits.py).

Un item ID de catalogue n'est pas automatiquement un SKU commercial ou une
famille de variantes. Le conserver comme clé source ; ne créer une identité
canonique que si la documentation/l'audit atteste cette équivalence. La liste
`categories.csv` est visible, mais ses lignes n'ont pas été consultées : aucun
mapping exhaustif vers BO4 n'est validé.
[Listing des métadonnées](https://huggingface.co/datasets/mvasil/polyvore-outfits/tree/main).

### 4.3 Disjonction et exemples négatifs

L'article distingue une partition par tenue avec produits partagés et une
partition par articles disjoints obtenue par segmentation d'un graphe, avec
exclusion de certains articles très connectés. Il décrit des négatifs tenant
compte de la catégorie et des distracteurs FITB de même catégorie.
[Protocole publié](https://arxiv.org/html/1803.09196).

Attention au code historique : `sample_negative` sélectionne dans la catégorie
et tente de changer l'article, mais n'exclut pas explicitement la tenue passée
en argument. Un commentaire disant « autre tenue » ne constitue donc pas une
garantie de non-cooccurrence. Il ne faut pas importer ce générateur sans audit.
[Implémentation consultée](https://raw.githubusercontent.com/mvasil/fashion-compatibility/master/polyvore_outfits.py).

Option future prioritaire : récupérer les questions officielles autorisées en
conservant leur provenance et leur label d'origine, après vérification de la
convention binaire. Option BO4 distincte : générer des remplacements de même
catégorie dans le même split, puis faire confirmer les jugements humains. Une
absence de cooccurrence n'est jamais une preuve d'incompatibilité ; des faux
négatifs restent possibles. Ne pas annoncer un négatif généré comme annotation
humaine, ni une tenue publiée comme préférence universelle.

## 5. Comparaison avec les contrats, taxonomie et validateur BO4

| Point | Adéquation actuelle | Adaptation à préparer, sans modification aujourd'hui |
| --- | --- | --- |
| Observation In-shop | `DatasetItem` distingue source ID et identité facultative. | Nom d'image attesté comme observation, item ID attesté comme identité ; préserver lien vers fichier source. |
| Article Polyvore | Clés source et références de tenue disponibles. | Relier item ID, index local de tenue et image ; ne pas transformer l'index en identité produit. |
| Catégories | Huit catégories larges, dont `unknown`. | Mapping versionné depuis valeurs réellement inspectées ; détails fins dans métadonnées. |
| Images | Chemins locaux relatifs, décodage Pillow, empreintes exactes. | Matérialiser uniquement des images autorisées sous BO4 ; aucun URL/tensor Parquet traité comme chemin local. |
| Tenues | Ensemble de références uniques dans `OutfitRecord`. | Adapter listes JSON/Parquet ; vérifier doublons de membres et relations source. |
| Labels | Redondance et compatibilité ont des domaines séparés. | Vérifier 0/1 source avant traduction ; préserver contexte et statut de label faible/généré. |
| FITB | Pas de contrat dédié de query/options. | Conserver structure dans des métadonnées traçables pour audit ; futur contrat spécifique si évaluation FITB requise. |
| Partitions Polyvore | train/validation/test représentables. | Normaliser le libellé source `valid` en `validation` si effectivement lu ; conserver la valeur originale et variante disjoint. |
| Partitions In-shop | query/gallery ne sont pas des valeurs `Split` admises. | Convention proposée : train→train, query+gallery→test, rôle source conservé en métadonnées. C'est une normalisation BO4, pas un split test littéral livré. |
| Validation/calibration In-shop | Pas de validation officielle confirmée. | Utiliser seulement retrieval sans réglage sur query/gallery pour le premier pilote ; concevoir ensuite une validation BO4 groupée dans le train, distincte de l'officiel. |
| Générateur de splits | Refuse inventaires mixtes ou préassignés non officiels. | Une partition hybride officielle + validation dérivée demanderait une interface future explicitement approuvée, ou des inventaires séparés documentés. Ne pas contourner ce refus en falsifiant `split_origin`. |
| Questions négatives | Un ensemble négatif peut référencer les mêmes articles que les tenues du split. | Distinguer question et tenue originale ; identifiant technique de question justifié par fichier/ligne, jamais inventé comme produit réel. |
| Anti-fuite | Contrôle identités/groupes/liens/hashes, inconnues signalées. | Auditer article catalogue vs vraie identité ; vérification visuelle de variantes et retouches en complément des hashes. |

Le code de redondance compare des catégories connues exactement égales. Ne pas
lui transmettre `unknown` comme catégorie comparable ; un futur adaptateur BO4
utilisera `None` en cas d'inconnue et une catégorie fine validée si nécessaire.
Une famille générale identique n'établit pas un quasi-doublon.

Le modèle de compatibilité devra évaluer des ensembles contextualisés. Une
garde-robe entière n'est pas une tenue portée simultanément. Les métadonnées de
saison, couleur ou préférence non observées restent inconnues ; elles ne sont
pas déduites automatiquement des titres. Aucun dataset ne fournit ici un budget
disponible utilisateur ; les montants futurs restent déclarés et en `Decimal`.

## 6. Risques méthodologiques

- Même produit photographié plusieurs fois : positif d'identité, pas annotation
  de substituabilité. Les quasi-doublons nécessitent un protocole séparé.
- Sous-échantillonnage par images plutôt que familles : risque de fuite. Sélectionner
  identités/tenues selon une règle fixée avant toute inspection des performances.
- Pools pilote réduits : retrieval plus facile ; rapporter candidats/positifs
  effectivement couverts, sans comparer ses métriques au benchmark complet.
- Tenues et négatifs issus du même graphe : les garder dans leur split source.
  Ne pas réaffecter les splits officiels pour équilibrer les métriques.
- Faux négatifs, labels de cooccurrence et contextes culturels non renseignés :
  évaluer l'incertitude humaine et la couverture, sans les réduire à zéro.
- Identités catalogue ou mappings inconnus : une validation structurelle réussie
  n'est pas une preuve de disjonction sémantique ou de droits d'utilisation.
- Contamination éventuelle du préentraînement CLIP et représentativité tunisienne :
  non résolues par ces benchmarks ; conserver des conclusions limitées.

## 7. Plan d'intégration progressif, entièrement futur

### Phase A — petit échantillon DeepFashion autorisé

**Entrées** : accord/périmètre attesté, échantillon manuel, partitions et références
d'images associées. **Format établi** : tables texte de référence décrites en
4.1 ; en-têtes/lignes/archives réellement livrés restent à inspecter.
**Sorties** : inventaire observé, relations identité–images, rôles query/gallery
préservés, mapping validé ou `unknown`, rapport de format/version.

**Dépendances** : accès institutionnel et lecteur BO4 à écrire seulement après
inspection. **Risques** : droits, archive trop volumineuse, incohérences d'IDs et
de partitions. **Critères** : chaque ID/path normalisé renvoie à une ligne réelle,
images décodables, multi-vues cohérentes et aucun split inventé. Aucun réglage
de modèle sur le sous-ensemble query/gallery sélectionné.

**Autorisation/manipulation manuelle** : demande signée par personne habilitée,
acquisition d'un échantillon limitée au périmètre accepté. Aucun de ces actes
n'est réalisé par cette tâche.

### Phase B — petit échantillon Polyvore autorisé

**Entrées** : clarification écrite des termes, accès approuvé, choix d'une révision
et d'une représentation, tenues/questions et leurs images. **Format établi** :
listing JSON/TXT historique et configuration Parquet ; colonnes et données
effectives à inspecter avant loader. **Sorties** : graphe tenue–articles, table
de catégories réellement lues, convention des labels, variante disjoint et
inventaire des fichiers disponibles/manquants.

**Dépendances** : accès manuel ; standard library pour JSON/TXT, dépendance Parquet
éventuelle à vérifier dans l'environnement BO4 après choix de format. Ne pas
modifier `requirements.txt` global. **Risques** : contradiction juridique, photos
absentes, migration Parquet, ambiguïté article/produit et faux négatifs.
**Critères** : références résolues, convention 0/1 établie, provenance des négatifs,
aucun chevauchement d'articles attestés entre splits disjoint, pas de mapping supposé.

**Autorisation/manipulation manuelle** : clarification et demande effectuées par
la personne habilitée ; téléchargement limité explicitement autorisé. Aucun
contournement de gate ou recours automatique à un miroir.

### Phase C — validation avec le pipeline BO4

**Entrées** : inventaires A/B et adapters testés sur formats inspectés, droits et
source/version. **Format** : contrats Pydantic BO4 existants, chemins relatifs
et métadonnées JSON finies. **Sorties** : rapports complets, affectations
préservées, diagnostics et manifestes séparés par source avec empreintes réelles.

**Dépendances** : Pydantic et Pillow actuels. **Risques** : catégories/identités
inconnues, grands groupes liés, réutilisation d'un rapport périmé ou fichiers
modifiés. **Critères** : aucune erreur non résolue, avertissements évalués,
disjonction attestée pour compatibilité, images vérifiées et périmètre de droits
documenté. Un manifeste invalide peut conserver les défauts, mais ne donne pas
le feu vert à l'expérience. Ne supprimer aucun record automatiquement.

**Contraintes de fichiers** : les futures copies locales de travail porteront
`bo4_farah` dans leurs noms, même pour images et annotations. Conserver noms
source et correspondance réversible dans la provenance ; ne pas extraire
aveuglément une archive avec des noms non conformes. Les identités sources ne
sont pas renommées pour suivre les noms locaux. Cette organisation n'est pas
encore créée et doit respecter les droits de copie réellement obtenus.

### Phase D — premières expériences avec le CLIP partagé

**Entrées** : échantillon validé, pools/query/gallery figés et labels d'identité
attestés. **Format** : images locales RGB via `encode_image`, embeddings L2 512
du checkpoint actuel `openai/clip-vit-base-patch32`, cosinus bruts BO4.
**Sorties** : observations/rangs mesurés et erreurs réelles, pas de métriques
inventées ; retrieval d'identité avant toute conclusion de quasi-doublon.

**Dépendances** : modèle/processeur déjà présents localement, versions à figer,
ressources matérielles vérifiées. Si le cache est absent, ne pas laisser
`from_pretrained` télécharger automatiquement ; arrêter et traiter l'acquisition
comme une étape distincte explicitement autorisée. Aucun FashionCLIP requis.

**Risques** : fonds/poses, catégorie trop large, fuite par tuning, test trop petit.
**Critères** : extraction reproductible, aucun mélange d'espaces d'embeddings,
Precision@K/Recall@K seulement avec pools/positifs définis ; classification/F1
uniquement après validation de calibration indépendante. Ne pas adopter `0.85`
comme seuil validé. Polyvore ne sert pas à convertir un cosinus inter-catégories
en compatibilité ; l'interface actuelle reste `not_evaluated` jusqu'à une méthode
réellement évaluée.

La garde-robe de développement reste **locale à BO4**. L'API de garde-robe BO1 sera
une future source en lecture seule, via adaptateur BO4, sans modifier BO1. BO4
conserve ses propres outils et son entrée indépendante ; sa collection réservée
reste `dressme_bo4_farah_shopping_knowledge`, sans création ni ingestion ici.
LangGraph, orchestrateur et frontend ne sont pas nécessaires à ces phases.

## 8. Informations encore non vérifiées

Restent ouverts : acceptation des accès ; échantillons réellement lisibles ;
contenu des archives et versions ; détail de la table item/description In-shop ;
catégories fines et variants ; colonnes Parquet et stockage des images Polyvore ;
fidélité au format historique ; contenu/convention exacte des labels ; couverture
effective des négatifs ; identité commerciale des item IDs ; doublons visuels
inter-splits ; validation/calibration In-shop dérivée ; périmètre de publication
des dérivés ; pertinence pour les vêtements/préférences tunisiennes.

Les incompatibilités ci-dessus sont identifiées par comparaison documentaire et
lecture du code BO4, pas corrigées par modification du pipeline dans cette tâche.

## 9. Recommandation finale

Commencer par **DeepFashion In-shop pour l'identité**, après accès autorisé et
inspection limitée : ses relations multi-vues répondent au premier besoin de
redondance, sans fournir des labels de quasi-doublon. Traiter ensuite **Polyvore
Outfits disjoint pour la compatibilité**, seulement après clarification des
conditions et vérification de la représentation réellement reçue.

L'étape suivante est l'accès manuel autorisé et l'inspection des formats, pas
l'entraînement. Garder séparés labels d'identité, jugements de complémentarité et
contrainte budgétaire. Si une information reste absente, conserver l'abstention
actuelle plutôt que fabriquer une donnée, une permission ou une performance.
