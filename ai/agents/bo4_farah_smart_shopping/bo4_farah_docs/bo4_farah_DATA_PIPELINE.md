# BO4 Farah — pipeline local de préparation et validation

Cette étape 3B implémente un pipeline générique vérifié par un pilote synthétique.
Aucun loader DeepFashion/Polyvore, téléchargement, entraînement, modèle CLIP,
Qdrant, RAG, graphe ou orchestrateur n'est exécuté. Aucun contrat métier existant
n'est modifié. Les annotations de recherche restent séparées des scores de modèles.

## Fichiers et interfaces

| Fichier | Entrées / sorties |
| --- | --- |
| `bo4_farah_TAXONOMY.md` | Huit familles de préparation, ambiguïtés et règles de mapping à vérifier. |
| `data/bo4_farah_dataset_schemas.py` | Six contrats demandés, références d'articles, provenance et statut des droits. |
| `data/bo4_farah_dataset_validator.py` | `validate_records` pour lignes génériques ; `validate_dataset` pour contrats, images, liens et splits ; rapport d'erreurs/avertissements. |
| `data/bo4_farah_splits.py` | `prepare_splits` : plan d'affectation déterministe, stratégie, seed, ratios, empreinte d'entrée et diagnostics. |
| `data/bo4_farah_manifest.py` | `build_manifest` : inventaire observé et validation, retourné en mémoire. |
| `tests/bo4_farah_test_dataset.py` | Fixtures explicitement synthétiques, fichiers locaux temporaires puis nettoyage. |
| `bo4_farah_DATA_PIPELINE.md` | Procédure et limites du pipeline. |

Les fonctions ne publient et n'écrivent aucun manifeste automatiquement.
L'appelant peut sérialiser le modèle avec `model_dump_json()` ; toute future
sauvegarde devra rester dans BO4, avec un nom contenant `bo4_farah`, et ne devra
pas écraser les fichiers sources. La date `prepared_at` est fournie explicitement
avec fuseau horaire ; aucun instant fictif n'est assigné à un dataset réel.

## Contrats et informations manquantes

Les modèles sont stricts, refusent les champs supplémentaires et sont gelés.
Les métadonnées acceptent des valeurs JSON finies, avec clés textuelles ; tuples,
objets Python arbitraires et NaN/Inf sont refusés. Des listes/dictionnaires
imbriqués restent mutables en Python : revalider après modification et avant
consommation. Le pipeline revalide les modèles même si `model_copy` a été utilisé.

`DatasetItem` représente une observation source, pas obligatoirement un produit
canonique. Sa clé est `(source_dataset, source_item_id)` ; plusieurs images d'un
même produit peuvent avoir des IDs source distincts et une même identité
**attestée**. Les IDs produits/groupes absents restent `None`. Les groupes sont
source-scopés ; `cross_source_group_id` ne sert qu'à un lien inter-sources attesté.
Aucune identité n'est fabriquée depuis le chemin, la couleur, le nom ou un hash.

`OutfitRecord` contient des références source uniques et un label de compatibilité
optionnel. `RedundancyPair` contient deux observations distinctes et un label de
redondance optionnel. `AnnotationRecord` impose que le label corresponde à sa
tâche et conserve les jugements individuels : pas de consensus automatique ni
de conversion d'un cosinus en label. Les différences entre jugements restent
à adjudicer selon le protocole existant.

La provenance exige `is_synthetic`, vrai pour toutes les fixtures. Les références
de sources et notes peuvent être inconnues. Toute affectation fournie exige un
split parmi `train`, `validation`, `test`, avec origine `official` ou `generated`.
Une annotation suit le split et l'origine de sa cible, sans réallocation séparée.

## Séquence de préparation

1. Construire des lignes génériques uniquement depuis les données effectivement
   disponibles. `validate_records(rows, record_type=...)` retourne les lignes
   valides et les erreurs de chaque ligne. **Toute erreur doit être conservée et
   bloque la préparation expérimentale** ; ne pas ignorer les lignes rejetées
   pour réduire artificiellement le taux d'erreur. Le manifeste décrit les
   contrats soumis, pas les lignes brutes non parsées : conserver le rapport
   de parsing séparément.
2. Examiner les catégories selon [la taxonomie](bo4_farah_TAXONOMY.md) et conserver
   les libellés source. `unknown` n'est jamais un label négatif ni un substitut à
   une catégorie fine de redondance. Aucun mapping numérique de dataset n'existe ici.
3. Préparer le plan avec `prepare_splits(items, outfits, pairs, seed=..., ratios=...)`.
   Seed et trois ratios positifs sont explicitement fournis par l'appelant ; leur
   somme doit être un. Le plan ne modifie aucun record.
4. Appeler `validate_dataset(..., dataset_root=..., assignments=plan.assignments)`.
   Lire toutes les erreurs et les avertissements avant de poursuivre. Aucune
   donnée n'est supprimée ou déplacée.
5. Produire `build_manifest(..., source_dataset=..., source_version=...,
   prepared_at=..., split_plan=plan, validation=report, rights=...)`. Une source
   par manifeste ; la validation peut analyser plusieurs sources ensemble pour
   détecter des liens inter-sources, mais ce mode ne produit pas un manifeste
   agrégé automatique. Le plan et le rapport doivent couvrir exactement les
   mêmes contrats/affectations : leurs empreintes empêchent une réutilisation
   après modification des entrées.
6. Un manifeste peut documenter un inventaire invalide avec
   `validation_passed=False` : ce n'est pas une autorisation d'entraîner. Les
   inconnues critiques, droits non vérifiés et diagnostics vides doivent aussi
   être examinés, même si aucune erreur structurelle n'est relevée.

## Validation locale des images et chemins

La racine doit être un dossier local existant sous BO4. Les chemins images sont
relatifs à cette racine ; chemins absolus, lecteurs Windows, UNC, URLs et segments
`..` sont refusés avant ouverture. Les liens symboliques sont résolus et doivent
rester sous la racine. Une référence ne déclenche jamais un téléchargement.

Les images présentes sont vérifiées puis décodées avec Pillow ; un fichier
manquant, illisible ou un simple texte nommé comme image donne une erreur.
SHA256 calcule une empreinte du contenu observé pour repérer des copies exactes
entre splits. Aucune copie, normalisation d'image ou inférence n'est faite.
Le module n'importe Pillow que lors de la vérification d'un fichier présent.

`ValidationPolicy` exige par défaut les images, la disjonction des produits et
la cohérence des splits des records liés. Les chemins inconnus peuvent être
des avertissements si `require_images=False`, pour un audit de métadonnées.
Un chemin fourni mais invalide ou un fichier absent reste une erreur. Les
catégories/identités inconnues sont toujours exposées par avertissements.
Cela permet un pilote incomplet sans prétendre avoir prouvé la disjonction.

Le rapport porte sur un instant : si des fichiers changent après validation,
les revalider avant expérience. Le hash ne détecte pas les quasi-doublons,
recadrages ou retouches ; il ne remplace pas l'audit visuel. Les images non
vérifiables ne contribuent pas à l'empreinte de contenu et leurs erreurs restent
visibles. Un futur contrôle de ressources devra borner volumes, dimensions et
tailles ; ne pas désactiver les protections de décompression de Pillow.

## Splits et stratégies anti-fuite

Les connexions comprennent identité produit, famille source, groupe inter-source
attesté, chemin image identique, membres d'une tenue et membres d'une paire.
Les composantes connexes sont regroupées **avant** affectation. Leurs IDs
`bo4_farah_group_...` sont des clés techniques hashées, jamais des identités
produits. L'ordre des entrées et le hash aléatoire Python n'affectent pas le plan.

Avec des données sans splits, un hash SHA256 de `(seed, groupe)` affecte chaque
composante selon les ratios cibles. Cette méthode ne force ni un équilibre de
classes ni la présence de chaque split. Une composante géante ou un petit pilote
peut donner des splits vides ; diagnostics explicites : effectifs d'articles,
tenues/paires et catégories par split, nombre/taille des groupes et splits vides.
Changer la seed pour obtenir de meilleures métriques est exclu du protocole.
Une modification des membres change la version des groupes et exige un nouveau
manifeste ; la méthode ne promet pas la stabilité entre versions du dataset.

Si des splits sont préassignés, tous les records de l'inventaire doivent porter
un split officiel complet. Les affectations sont conservées exactement ; ratios
non appliqués (`split_ratios=None`) et seed consignée mais sans effet sur ces
affectations. Splits officiels partiels, inventaires mixtes et réassignation de
splits déjà générés sont refusés. Fournir un inventaire complet ou traiter une
version expérimentale distincte explicitement documentée, sans écraser l'officiel.

La validation détecte IDs/affectations dupliqués, liens manquants, altération des
splits fournis, chevauchement de composantes, identité/famille/groupe inter-source
et contenu image identique entre partitions. Elle vérifie aussi les tenues/paires
et les annotations reliées. Une fuite officielle est rapportée, **pas réparée**.
La détection structurelle n'établit pas qu'un quasi-doublon non annoté est absent.

Pour un diagnostic officiel nondisjoint explicitement voulu, la politique peut
relâcher `require_product_disjoint` et `require_linked_records_same_split` : les
chevauchements deviennent des avertissements, restent comptés et la politique
figure au manifeste. Ce mode ne doit pas être présenté comme une évaluation
disjoint. Le générateur reste conservateur et regroupe toujours les liens connus.

## Manifeste et reproductibilité

Le manifeste compte les observations fournies : ce ne sont pas nécessairement
des produits uniques. Il consigne source/version connue, instant avec fuseau,
effectifs d'articles/tenues/paires/annotations, catégories, stratégie, seed,
ratios appliqués, diagnostics, provenance et bilan de validation.

Les proportions manquantes indiquent leur dénominateur dans la clé : articles
pour chemins/identités/libellés/catégories/métadonnées vides, tenues ou paires
pour leurs labels, annotations pour leurs labels. Un dénominateur vide produit
`None`. `image_path=None` et fichier référencé absent sont distincts : le second
relève du rapport d'erreurs. `metadata_empty` mesure des objets vides, pas toutes
les métadonnées possibles manquantes.

`input_digest` couvre les contrats, labels, provenance et affectations avec
sérialisation canonique indépendante de l'ordre. `image_content_digest` couvre
les images réellement vérifiées ; aucune empreinte fictive ne remplace une
image inconnue. Conserver version du code, environnement, politiques et rapport
détaillé à côté du manifeste lors d'une future sauvegarde autorisée.

Les modèles retournés sont gelés, mais certaines collections Python restent
mutables ; traiter plans/rapports/manifeste comme des snapshots et les reconstruire
après toute modification. Aucune prétention de signature cryptographique d'un
rapport ou d'autorisation juridique automatisée n'est faite.

## Datasets réels envisagés et droits

Les choix envisagés restent DeepFashion In-shop pour les correspondances
d'identité et Polyvore Outfits disjoint pour les ensembles compatibles, conformément
à [l'étude documentaire](bo4_farah_DATASET_RESEARCH.md). Les formats réels n'étant
pas inspectés, aucun loader, colonne, chemin d'archive ou identifiant de catégorie
spécifique n'est codé.

`RightsVerification` commence à `unknown`, sans nom de licence. Mentionner une
licence ne change pas ce statut. `verified_for_scope` exige référence d'évidence,
périmètre autorisé et responsable ; le code ne peut pas vérifier la vérité de
cette déclaration. `pending` et `restricted` restent des états non assimilables
à une permission universelle. Les fixtures synthétiques n'accordent aucun droit
sur les datasets envisagés.

Restent à vérifier les droits sur images/annotations/dérivés, restrictions de
publication, conditions d'accès et contradiction Polyvore recensée dans l'étude.
Ne pas substituer la licence du code aux droits des images. Cette étape n'effectue
aucune demande d'accès et n'actualise pas les conditions juridiques externes.

## Branchement ultérieur d'un échantillon réel

Après vérification des conditions, inspecter un petit échantillon obtenu
manuellement de manière autorisée. Conserver format/version et valeurs exactes,
identifier les vraies clés source, relations d'identité, splits et catégories.
Écrire ensuite un adaptateur BO4 propre à cette version, avec tests sur fixtures
synthétiques imitant **les formats inspectés**, sans recopier les images réelles.

Le loader devra préserver identités absentes, provenance, partitions officielles,
valeurs source et incertitudes de mapping. Pour les partitions query/gallery d'un
benchmark retrieval, conserver ce rôle en métadonnée attestée et ne pas l'assimiler
automatiquement à train/validation/test. Faire valider le manifeste, les fuites,
la couverture et les labels avant d'encoder les images. Aucun modèle n'est requis
pour préparer le dataset et BO4 reste autonome vis-à-vis de l'orchestrateur.

## Tests et fichiers temporaires

Depuis la racine du dépôt, les options ci-dessous ne modifient aucune configuration
commune et évitent bytecode/cache. Les variables sont restaurées ensuite :

```powershell
$bo4PreviousAddopts = $env:PYTEST_ADDOPTS
$bo4PreviousBytecode = $env:PYTHONDONTWRITEBYTECODE
try {
    $env:PYTEST_ADDOPTS = '-p no:cacheprovider'
    $env:PYTHONDONTWRITEBYTECODE = '1'
    python -m pytest -o "python_files=bo4_farah_test_*.py" ai/agents/bo4_farah_smart_shopping/tests/ -v
} finally {
    $env:PYTEST_ADDOPTS = $bo4PreviousAddopts
    $env:PYTHONDONTWRITEBYTECODE = $bo4PreviousBytecode
}
git status --short
```

Les tests génèrent de petites images RGB artificielles, clairement identifiées
comme synthétiques. Les dossiers uniques `bo4_farah_test_...` restent dans BO4,
héritent des permissions de la workspace et sont supprimés dans un `finally`.
Aucun usage de `tmp_path`/répertoire temporaire externe. Un sous-processus neuf
bloque imports CLIP/Torch/Transformers, Qdrant, vision/RAG/backend et réseau tout
en exécutant le pipeline complet sur ces images. Les 134 tests antérieurs restent
inchangés. Cette suite valide le logiciel, pas la pertinence scientifique des
modèles ni la représentativité tunisienne.
