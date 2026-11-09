# BO4 Farah — conception scientifique du scoring, étape 2

## Périmètre et organisation

Cette étape fournit des calculs déterministes, des contrats de résultats et une
politique préliminaire d'abstention. Elle ne fournit pas de modèle de compatibilité
validé. Aucun entraînement, téléchargement de modèle, dataset, index RAG, Qdrant,
LangGraph, LLM ou orchestrateur n'est utilisé. Les tests sont mathématiques et
logiciels ; leurs fixtures synthétiques ne constituent pas une évaluation de CLIP.

Les cinq fichiers de fondation et les 60 tests de l'étape 1 sont conservés.
Les modèles existants `ShoppingProduct`, `WardrobeItem`, `BudgetContext`,
`ShoppingRequest` et `ShoppingDecision` sont réutilisés sans changement.

| Nouveau fichier | Interface principale | Responsabilité |
| --- | --- | --- |
| `scoring/bo4_farah_redundancy.py` | `validate_embedding`, `cosine_similarity`, `rank_visual_redundancy` | Validation numérique et classement de cosinus bruts. |
| `scoring/bo4_farah_budget.py` | `evaluate_budget` | Faisabilité monétaire déterministe et raisons structurées. |
| `scoring/bo4_farah_compatibility.py` | `CompatibilityInput`, `CompatibilityResult`, `CompatibilityEngine`, `evaluate_compatibility` | Contrat futur et abstention explicite actuelle. |
| `scoring/bo4_farah_decision_engine.py` | `evaluate_preliminary_decision` | Règles prudentes et rapport séparant observations et interprétations. |
| `tests/bo4_farah_test_scoring.py` | tests pytest | Vérification par données explicitement synthétiques. |
| `bo4_farah_SCORING_DESIGN.md` | ce document | Hypothèses, limites et protocole d'évaluation futur. |

Les entrées invalides lèvent `ValueError` pour les vecteurs ou paramètres
mathématiques, et `ValidationError` Pydantic pour les données métier. Les données
absentes ne sont pas remplacées par des valeurs : elles produisent un statut
explicite et, lorsque nécessaire, `None`. Les modules ne réalisent aucun accès
externe et ne modifient pas leurs entrées.

## Redondance visuelle : mesure et filtrage

Pour deux vecteurs réels non nuls de même dimension :

\[
s(x,y)=\frac{\sum_{i=1}^{d}x_i y_i}
{\sqrt{\sum_{i=1}^{d}x_i^2}\sqrt{\sum_{i=1}^{d}y_i^2}}
\quad\in[-1,1].
\]

Un vecteur vide, nul, contenant NaN/Inf ou des coordonnées non réelles est refusé.
Les booléens et chaînes numériques sont aussi refusés. La fonction accepte des
séquences de nombres réels représentables en flottants, notamment les listes
retournées par l'encodeur partagé. Elle ne convertit pas implicitement des images.

Le calcul normalise après division par la plus grande valeur absolue du vecteur,
puis utilise une norme stable et une somme compensée `math.fsum`. Cela évite les
débordements de `x*x` pour les grandes coordonnées et la perte de norme des très
petites coordonnées. Un éventuel dépassement numérique des bornes est ramené à
`[-1,1]` ; les cosinus négatifs sont conservés.

`encode_image(image_path: str) -> list[float]`, examiné en lecture seule, fournit
actuellement des embeddings normalisés de dimension 512 avec
`openai/clip-vit-base-patch32`. Pour ces embeddings, le produit scalaire est égal
au cosinus à l'erreur numérique près. Le cœur mathématique accepte d'autres
dimensions pour les tests ; `expected_dimension=512` permet au futur adaptateur
de vérifier le contrat CLIP sans importer la vision commune. Toutes les images
comparées devront partager modèle, version et prétraitement. Une même dimension
ne prouve pas qu'elles appartiennent au même espace sémantique.

La politique initiale `exact_known_category` ne compare que les articles dont la
catégorie est connue et identique à celle du candidat. Les schémas retirent les
espaces périphériques ; aucune synonymie, casse, traduction ou catégorie voisine
n'est inférée. C'est une hypothèse conservative de substituabilité à valider avec
une taxonomie métier ; une catégorie générale comme « haut » pourrait être trop
large. Les catégories inconnues sont exclues et comptées séparément.

Tous les vecteurs fournis sont validés, même ceux finalement exclus. Les
identifiants de garde-robe doivent être uniques. Le classement utilise le cosinus
décroissant, puis l'identifiant pour départager les égalités de façon déterministe.
Les rangs commencent à 1. `top_k`, s'il est fourni, doit être un entier positif.
`comparable_count` conserve le nombre total d'articles comparés avant troncature.

Les statuts distinguent `ranked`, `wardrobe_unavailable`, `empty_wardrobe` et
`no_comparable_items`. Aucun voisin ne donne lieu à un score artificiel égal à
zéro. Cette interface reçoit des articles munis d'embeddings ; si seulement une
partie de la garde-robe est encodée, le futur adaptateur devra exposer cette
couverture. Une liste d'embeddings partielle ne prouve pas l'absence de doublons
dans toute la garde-robe.

### Pourquoi le cosinus n'est pas une probabilité

Un cosinus mesure un angle dans l'espace de représentation. Il n'est pas estimé
comme `P(doublon | observations)`. Les valeurs négatives sont mathématiquement
valides ; un remappage `(s+1)/2` ne fournirait aucune calibration probabiliste.
Une image peut être proche pour ses couleurs ou son fond tout en montrant un
article différent. La définition de doublon doit distinguer même produit,
substitut fonctionnel et simple ressemblance visuelle.

Le résultat utilise donc le nom `cosine_similarity`. Il n'est pas copié dans
`ShoppingDecision.redundancy_score`, dont le contrat `[0,1]` serait incompatible
avec les valeurs négatives. Ce champ reste `None` jusqu'à la définition et la
validation d'une transformation. Le classement n'applique aucun seuil par
défaut et n'utilise pas le seuil initial `0.85` de la configuration.

Un futur seuil expérimental devra être choisi sur un ensemble de validation
annoté, selon les coûts de faux doublons et de doublons manqués. Il pourrait
dépendre de la catégorie et de la couverture des données. Le test final doit
rester séparé de ce choix ; aucun seuil n'est présenté comme optimal ici.

## Budget : contrainte explicite

Pour un prix `p` et un budget disponible `b`, finis et non négatifs, exprimés
dans la même devise connue :

\[
\Delta=b-p,\qquad \mathrm{dépassement}=\max(p-b,0).
\]

L'évaluation utilise exclusivement `Decimal`, sans ratio ni division par le
budget. La précision locale de soustraction tient compte des chiffres et des
exposants des deux montants afin de conserver les décimales, indépendamment de
la précision ambiante. Aucun arrondi à deux décimales n'est imposé ; les trois
décimales usuelles du TND peuvent être conservées. Des entrées aux tailles ou
exposants extrêmes devront être limitées à la frontière applicative avant une
exposition publique, pour maîtriser les ressources de calcul.

| Condition | Statut | Écart / dépassement |
| --- | --- | --- |
| Prix inférieur au budget | `affordable` | Écart positif, dépassement nul. |
| Prix égal au budget, y compris deux montants nuls | `affordable` | Écart et dépassement nuls. |
| Prix supérieur au budget | `exceeded` | Écart négatif, dépassement positif. |
| Prix, budget ou devise absents | `unknown` | `None` ; raisons de chaque absence. |
| Devises connues et différentes | `incompatible_currency` | `None` ; aucune conversion. |
| Montant ou contrat invalide | Exception de validation | Aucun résultat de faisabilité. |

Le résultat préserve prix, budget, devises, écart, dépassement, codes de raisons
et explication courte. Les entrées sont revalidées, y compris après un éventuel
`model_copy(update=...)`, opération Pydantic qui peut contourner la validation.
Le contrat existant accepte des `Decimal` ou des chaînes décimales, et rejette
les flottants, booléens et entiers bruts pour les montants.

Aucun taux de change n'est supposé. Une future conversion demanderait un taux,
sa source, sa date, le sens de conversion et une règle d'arrondi explicites.
Ni les habitudes utilisateur ni une API ne permettent de déduire le budget ici.
Le prix évalué est le prix fourni ; frais de livraison, taxes et remises devront
être inclus explicitement si le budget doit porter sur le coût total.

Le budget est une contrainte d'achat exprimée par l'utilisateur, pas une
probabilité de satisfaction. Son dépassement autorise un veto métier ; sa
faisabilité ne suffit pas à recommander un produit. `budget_score` reste `None`.

## Compatibilité : interface sans résultat inventé

La similarité décrit une ressemblance ; la compatibilité décrit la possibilité
de composer des tenues pertinentes avec les articles disponibles. Un pantalon
et une chemise peuvent être complémentaires sans être similaires. Deux chemises
très similaires peuvent être redondantes sans enrichir les possibilités de tenue.

`CompatibilityInput` comprend candidat, garde-robe et métadonnées observées.
`CompatibilityResult` prévoit statut, score optionnel dans `[0,1]`, facteurs
explicatifs avec sources, raisons d'indisponibilité et référence de méthode.
Le protocole `CompatibilityEngine` décrit la future méthode `evaluate(context)`.
Un résultat `evaluated` exige score et référence ; un résultat non évalué exige
des raisons et interdit scores et facteurs explicatifs fabriqués. Une référence
est une trace documentaire, pas une preuve automatique de validité scientifique.

L'implémentation actuelle renvoie toujours `not_evaluated`, `score=None`, aucun
facteur et la raison `no_evaluated_compatibility_method`, avec une raison
supplémentaire si la garde-robe est absente ou vide. Elle n'applique aucun poids
couleur/style/catégorie et ne transforme pas un cosinus en compatibilité.

Un dataset de tenues compatibles **et incompatibles** est nécessaire pour
l'entraînement, la calibration ou l'évaluation d'une méthode future, même si le
modèle choisi a déjà été préentraîné sur d'autres données.

## Décision préliminaire et séparation des responsabilités

`evaluate_preliminary_decision(request, redundancy=...)` renvoie un
`PreliminaryDecisionReport`. Le budget est recalculé depuis la requête courante ;
un statut de budget externe n'est jamais utilisé comme autorité. Un résultat de
redondance d'un autre candidat est refusé. L'appelant reste responsable de la
provenance et de la fraîcheur de ces embeddings et observations.

Le rapport sépare :

1. Les observations : budget et montants, cosinus bruts éventuels et disponibilité
   de la compatibilité.
2. Les règles métier : `budget_overrun_veto` ou
   `abstain_without_evaluated_compatibility`.
3. Les interprétations : dépassement du budget ou impossibilité d'établir la
   pertinence finale avec la méthode actuelle.
4. La sortie `ShoppingDecision`, conforme aux états déjà autorisés.

Un budget explicitement dépassé produit `skip` avec justification, même lorsque
la compatibilité est inconnue. Dans tous les autres cas, la compatibilité non
évaluée conduit à `insufficient_information`. Cette version ne produit jamais
`buy` ou `consider`, n'additionne aucun score et laisse `confidence=None`.
Elle conserve les observations brutes dans le rapport sans remplir les champs
de score de la décision par des substitutions arbitraires.

Une future politique supervisée pourra utiliser des features documentées et
une calibration séparée, tout en conservant les contraintes de budget et les
règles de données manquantes. Un simple score élevé de similarité ne suffit
jamais à lui seul à justifier une décision d'achat.

## Conception du futur dataset — aucune collecte à cette étape

Définir d'abord l'unité d'annotation : paire visuelle pour la redondance, et
candidat avec sous-ensemble de garde-robe/tenue pour la compatibilité. Définir
des consignes distinguant substituabilité, complémentarité, occasion, style,
saison et préférences déclarées. Permettre une annotation incertaine plutôt que
forcer des labels ambigus.

Prévoir des tenues positives annotées et des négatifs plausibles, notamment
des exemples difficiles de catégories valides mais peu compatibles. Des
négatifs uniquement aléatoires risquent de rendre l'évaluation trop facile.
L'absence d'un produit dans une tenue publiée ne constitue pas à elle seule une
preuve d'incompatibilité. Un label issu d'une règle heuristique ne devient pas
une vérité terrain sans validation humaine.

Conserver provenance, autorisations/licences, identifiants, catégories,
métadonnées, incertitude et annotations indépendantes. Mesurer l'accord entre
annotateurs et résoudre les désaccords. Réduire les biais de catalogue, de
marque, de catégorie et de contexte, puis documenter ce qui reste non couvert.

Séparer entraînement, validation/calibration et test. Grouper par identité
produit et variantes visuelles pour éviter que le même article ou ses photos
très proches ne traversent les splits. Selon le scénario, séparer aussi par
utilisateur, source et période ; traiter la séparation des tenues sans laisser
fuir des produits répétés. Fixer le protocole avant de regarder les résultats.
Les données utilisateur réelles devront avoir une base d'utilisation autorisée.

## Métriques et expériences nécessaires

| Mesure | Usage et précautions |
| --- | --- |
| Precision@K | Fraction d'articles pertinents dans les K premiers voisins ; définir le traitement des catalogues avec moins de K candidats. |
| Recall@K | Fraction des articles pertinents retrouvés parmi les K premiers ; nécessite connaître l'ensemble pertinent, et un traitement explicite des requêtes sans positif. |
| NDCG@K | Qualité de l'ordre avec pertinence éventuellement graduée et poids décroissant avec le rang ; définir le cas sans idéal pertinent. |
| F1 | Compromis précision/rappel pour un label binaire et un seuil fixé sur validation ; préciser la classe positive, les moyennes et le déséquilibre. |
| Calibration | Courbes de fiabilité, Brier score, log-loss ou ECE pour de véritables probabilités futures ; le cosinus brut n'est pas admissible comme probabilité. |
| Couverture | Fraction de requêtes évaluables ou décidées, taux d'abstention et couverture des embeddings/métadonnées ; mesurer la qualité en fonction de cette couverture. |

Évaluer séparément redondance, compatibilité et politique finale. Le budget
requiert d'abord des tests de conformité arithmétique et métier, pas une
prétendue métrique de modèle. Une bonne métrique de voisinage ne prouve pas
qu'une politique d'achat apporte une valeur utilisateur.

Avant toute revendication de modèle validé :

1. Fixer les labels, métriques, splits, populations et critères d'abstention.
2. Établir des baselines transparentes et comparer sur le même protocole.
3. Évaluer l'encodeur partagé sur des paires de doublons annotées, sans confondre
   les tests de cosinus synthétiques avec cette évaluation.
4. Évaluer la compatibilité sur les tenues annotées et effectuer des ablations
   pour identifier ce qu'apportent images et métadonnées.
5. Calibrer les seuils/probabilités sur validation et réserver le test final.
6. Mesurer l'effet des catégories rares, données absentes, photos différentes,
   sources et préférences ; examiner les faux positifs et faux négatifs.
7. Rapporter effectifs, incertitudes et intervalles de confiance, avec un
   rééchantillonnage respectant les groupes de produits/utilisateurs.
8. Évaluer ensuite les décisions et leur couverture, sans annoncer des
   performances de satisfaction ou d'achat sans observations appropriées.

Aucun chiffre de performance n'est fourni par cette étape.

## Exécution reproductible des tests

Depuis la racine du dépôt, avec Python 3.13, Pydantic 2 et pytest disponibles.
Les noms imposés `bo4_farah_test_*.py` ne correspondent pas aux motifs de
découverte pytest par défaut ; le motif doit être passé uniquement à l'exécution.
Les variables ci-dessous sont restaurées et aucune configuration du dépôt n'est
modifiée. Les caches sont désactivés pour éviter de créer des fichiers ailleurs.

```powershell
$bo4PreviousAddopts = $env:PYTEST_ADDOPTS
$bo4PreviousBytecode = $env:PYTHONDONTWRITEBYTECODE
try {
    $env:PYTEST_ADDOPTS = '-p no:cacheprovider -o python_files=bo4_farah_test_*.py'
    $env:PYTHONDONTWRITEBYTECODE = '1'
    python -m pytest ai/agents/bo4_farah_smart_shopping/tests/ -v
} finally {
    $env:PYTEST_ADDOPTS = $bo4PreviousAddopts
    $env:PYTHONDONTWRITEBYTECODE = $bo4PreviousBytecode
}
git status --short
```

Un sous-processus neuf bloque les imports CLIP/Torch/Transformers, Qdrant,
backend et LangGraph, et la création de sockets ou la résolution réseau pendant
l'import et l'exécution des modules de scoring. Les autres tests vérifient
vecteurs synthétiques, classement, cas budgétaires, abstention et contrats.
La dépendance vision partagée est uniquement inspectée, jamais importée.

## Limites et prochaine étape

La taxonomie de comparabilité, la couverture de garde-robe, la définition de
doublon, les seuils et la compatibilité ne sont pas encore validés empiriquement.
Le résultat de compatibilité est une abstention explicite. Aucun niveau de
confiance ni score agrégé n'est connu. Les références d'images, sources et
permissions doivent encore être prises en charge par les futurs adaptateurs.

La prochaine étape recommandée est de valider les consignes d'annotation et le
protocole d'évaluation, puis de convenir des interfaces et de la provenance des
données avec l'équipe. La collecte du dataset et les intégrations modèles/RAG
restent des étapes séparées, non commencées ici.
