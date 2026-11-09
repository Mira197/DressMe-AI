# BO4 Farah — plan d'expériences reproductibles

## Mise à jour — protocole et notebook Colab, 17 octobre 2026

Notebook exécutable : `bo4_farah_colab_compatibility.ipynb`, dix cellules, aucune
cellule d'entraînement exécutée. Audit actuel : NO-GO selon le document Polyvore
actualisé. La validation des cellules ne constitue pas une expérience scientifique.

### Comparaison préenregistrée

| Méthode | Entrées identiques | Apprentissage / sélection | Sortie |
|---|---|---|---|
| A — OpenAI CLIP gelé | mêmes contextes, quatre candidats, images et questions | aucun ; moyenne des embeddings de contexte, normalisée | cosinus, classement exploratoire |
| B — FashionCLIP gelé | même index éligible et mêmes options | aucun ; checkpoint/révision et processor propres figés | même agrégation que A ; aucun résultat si poids absents |
| C — ranker type-aware léger | embeddings A gelés, catégories, contexte et candidat | relations non linéaires candidat–contexte ; moyenne masquée invariante à l'ordre ; types appris | logit de rang, pas probabilité de compatibilité |

L'architecture C (dimension 512, représentation des types 16, couche cachée 64 ou
128) est une hypothèse à évaluer, pas un modèle validé. Elle est dimensionnée pour
un petit head CPU et une extraction visuelle optionnelle GPU. Le notebook utilise
uniquement train pour l'optimisation, validation pour choisir parmi quatre couples
largeur/taux d'apprentissage et cinq époques, puis test une fois. Ces bornes sont
un budget exploratoire annoncé, pas des hyperparamètres optimaux. Seeds, versions,
SHA des données/images/poids/processor, exclusions et configuration sont enregistrés.

Le vocabulaire de types est commun à l'inférence BO4. Le mapping explicite de
`shoes` vers `footwear`, `all-body` vers le slot `dresses`, et des sous-catégories
d'accessoires vers `accessories` est conservé dans l'artefact. `all-body` n'affirme
pas que chaque article est une robe ; c'est un regroupement structurel à contrôler
par ablation. Aucune catégorie, couleur ou métadonnée n'est une preuve d'accord.

Mesures : FITB top-1 et MRR avec dénominateur explicite, rangs, ex-aequo, résultats
par catégorie avec effectifs, sous-ensemble où tous les distracteurs ont la même
catégorie. Les ex-aequo en tête ne sont pas comptés comme succès arbitraire de la
première option ; rang moyen en cas d'égalité. Les autres options ne sont pas des
incompatibilités universelles. Les 5 exemples visibles restent démonstratifs.

Contrôle exécutable : annuler les features visuelles à poids appris constants pour
examiner le rôle des types ; ce contrôle n'est pas un baseline catégorie-only
réentraîné. Avant une forte conclusion : baseline catégories seules entraînée sur
train, contexte mélangé, paires difficiles annotées, seeds préenregistrées et
intervalles par bootstrap groupé par tenue. Aucun de ces contrôles à venir n'est
annoncé comme exécuté. Pas d'ajustement sur test. Un futur C sur embeddings B doit
utiliser le même budget de sélection pour isoler l'effet du préentraînement.

[Carte FashionCLIP](https://huggingface.co/patrickjohncyh/fashion-clip) revérifiée :
licence affichée MIT, checkpoint 2.0 fondé sur une variante LAION CLIP. Cela ne
prouve ni un gain Polyvore ni l'absence de contamination préentraînement/test.
Aucun poids B téléchargé. Autorisation, révision et analyse des recouvrements
restent nécessaires avant comparaison. Les droits des images de chaque corpus
restent distincts de la licence du modèle.

### Exécution Colab

1. Copier manuellement le code BO4 autorisé dans `/content/DressMe-AI` ou adapter
   `REPO_ROOT`. Aucun clone, montage Drive, installation ou téléchargement automatique.
2. Fournir les annotations réellement inspectées, Parquet d'images autorisés par
   partition avec le schéma observé `item_id`/`image`, preuve de droits et révision.
   Le notebook vérifie le schéma ; il n'invente pas les fichiers train/test.
3. Fournir les snapshots locaux officiels (A obligatoire, B facultatif et enregistré
   comme non exécuté s'il manque). Les bibliothèques manquantes provoquent une erreur,
   une installation Colab demandant une autorisation séparée.
4. Exécuter l'audit : quarantaine locale et NO-GO explicite tant qu'un problème
   bloquant demeure. Ne pas contourner le contrôle en inventant une permission.
5. Seulement après GO : extraction gelée, `RUN_TRAINING=True`, sélection validation,
   test unique, revue des erreurs et export. Aucun résultat réel n'existe à ce stade.

### Contrat de l'artefact et intégration

Deux fichiers préfixés : `bo4_farah_ranker.safetensors` et
`bo4_farah_ranker_metadata.json` dans un nouveau dossier versionné BO4. Export
refusé sans évaluation indépendante, disjonction et provenance déclarées. Métadonnées :
architecture, catégories/mapping, versions, seed, empreintes poids/processor/encodeur,
protocole, effectifs test, mesures et exclusions. Pas de pickle exécutable.

`vision/bo4_farah_trained_compatibility.py` implémente l'interface existante.
L'adaptateur valide l'artefact, le vrai snapshot de l'encodeur partagé, dimensions,
normes, limites, images locales et doublons. CPU pour le head ; modèle absent ou
incohérent = unavailable/score absent. Sa valeur [0,1] est la sigmoïde du logit de
rang pour le contrat existant ; **pas une probabilité calibrée**, aucune confiance.

Injection dans `create_app(compatibility_engine=...)` ou `BO4FarahAgent` existants :
même interface pour tenue personnelle, propositions et comparaison de deux achats.
FITB garde CLIP par défaut ; `POST /bo4/polyvore/cases/{n}/fitb?method=trained` est
explicite et renvoie 503 sans moteur. Les scores de cette route sont des utilités
de rang, jamais nommés cosinus. La réponse source n'est lue qu'après les quatre
évaluations. Aucun nouveau graphe, fournisseur LLM ou changement de décision.

### Généralisation mode réelle — limites à résoudre

Polyvore n'établit pas d'étiquettes occasion/style. Définir séparément des cas
réels autorisés (habillé, décontracté, sportswear contrastant) avec hashes, provenance,
occasion déclarée, jugements indépendants et désaccords conservés. Ne pas attribuer
ces étiquettes d'après un nom de fichier. Les paires blazer/chemise/pantalon/loafers
et blazer/short néon ne sont pas disponibles ici avec vérité terrain vérifiée :
scénarios non validés, pas des succès simulés. Le modèle Polyvore exporté ne doit
pas être présenté comme compréhension validée de ces usages personnels.

### Preuves de stabilisation réellement exécutées

- Baseline avant code : 391 tests réussis, 1 ignoré ; build Vite réussi.
- Après implémentation : **403 tests réussis, 1 ignoré**, suite complète rejouée
  après les derniers changements. TypeScript et les deux suites de contrats
  frontend passent. Aucune installation ou modification de source frontend.
- Edge : matrice d'enrichissement (22 entrées) et parcours shopping/Polyvore
  (26 entrées), avec assertions sur vraies images, stale responses, erreurs
  injectées, desktop/mobile, budget et cinq cas réels. Les cas stylistiques sans
  labels restent explicitement partiels/non vérifiés. Aucun appel Groq réel.
- CLIP réel rejoué : 512 dimensions, normes 0.9999999999999999–1.0, deux blazers
  noirs à 0.9675510689625464 ; rangs source FITB 1/1/2/3/1. Aucun gain scientifique
  avant/après revendiqué : les mesures réelles sont inchangées et exploratoires.
- Route FITB entraînée sans artefact : HTTP 503 explicite, aucun score créé.
- Notebook : chaque cellule Python parsée ; fonctions de features/classement
  exécutées sur tenseurs synthétiques sans labels en entrée. Pas d'entraînement
  local, aucune exécution complète Colab, aucune mesure réelle du modèle C.
- Inventaire de mots-clés sur métadonnées validation : 21 blazer, 17 tailored
  trousers, 43 loafers ; 0 correspondance aux expressions strictes formal/dress
  shirt ou neon/lime athletic shorts. Ce sont des repères de recherche, pas des
  labels de style ; zéro correspondance ne prouve pas l'absence visuelle.

Rapport machine : `evaluation/bo4_farah_colab_readiness_results.json` (liste exacte
 des fichiers, données et contrôles), quarantaine :
`evaluation/bo4_farah_polyvore_quarantine.json`. Captures locales existantes mises
à jour dans evaluation/ ; les images privées ne sont pas envoyées à un modèle
visuel distant. Aucun autre BO, fichier partagé, source de dataset ou décision
métier modifié. `App.tsx` était déjà modifié (+3/−22) avant ce travail et demeure
inchangé par cette tâche. Aucun commit, push ou nettoyage effectué.


---


Version initiale : 13 octobre 2026. **Toutes les expériences A à E sont proposées,
non exécutées.** Aucun poids, dataset, embedding réel, modèle appris ou mesure
de performance n'est produit dans cette sous-étape.

Ce document complète [l'étude des datasets](bo4_farah_DATASET_RESEARCH.md),
[le protocole d'annotation](bo4_farah_ANNOTATION_PROTOCOL.md) et
[la conception actuelle du scoring](bo4_farah_SCORING_DESIGN.md).

## Questions et ordre des travaux

La redondance concerne la ressemblance et la substituabilité ; la compatibilité
concerne la complémentarité dans une tenue. Le budget est une contrainte explicite.
Un gain sur un benchmark de classification vestimentaire ne prouve pas un gain
sur ces tâches, ni un bénéfice d'achat.

| Étape | Question | Prérequis avant future exécution |
| --- | --- | --- |
| A | Le CLIP partagé distingue-t-il les identités et retrouve-t-il les articles pertinents ? | Données autorisées, identités/splits/pools figés. |
| B | FashionCLIP améliore-t-il cette tâche face à A ? | Révision et droits du candidat vérifiés ; même benchmark que A. |
| C | Une baseline explicable apprend-elle une compatibilité au-delà de la composition en catégories ? | Labels/contextes fiables et négatifs confirmés. |
| D | Un modèle d'ensembles apporte-t-il un gain face à C ? | Dataset assez informatif et ressources compatibles. |
| E | La combinaison respecte-t-elle le budget et traite-t-elle l'incertitude correctement ? | Évaluation séparée des composants et politique explicitée. |

L'échec ou l'indisponibilité d'une étape n'autorise pas à fabriquer son résultat.
En particulier, sans compatibilité évaluée, la décision actuelle continue
d'utiliser `insufficient_information` hors veto budgétaire.

## Protocole commun à figer avant entraînement ou comparaison

Créer ultérieurement un registre d'expérience BO4 avec question, version des
données, autorisations, mapping des catégories, manifests de splits et pools,
version des annotations, exclusions, seed et environnement logiciel exact.
Enregistrer modèle/checkpoint/révision, processor, crops, taille d'image,
normalisation, précision numérique, matériel, ordre de batch et paramètres.
Tout futur artefact devra rester dans BO4 et porter `bo4_farah` dans son nom.

Utiliser les mêmes queries, candidats, labels et exclusions pour comparer les
méthodes. Comparer des images entières et des crops de boîtes annotées dans
des expériences distinctes : les boîtes de référence sont une aide oracle,
pas la preuve de réussite d'un pipeline réel de détection. Aucun détecteur
commun ne sera modifié pour ces expériences.

Les exemples/groupes de train, validation et test sont ceux du protocole
d'annotation. Tous les choix de features, hyperparamètres, seuils et calibration
sont réalisés sur train/validation uniquement. Geler la méthode avant un test
final ; une nouvelle méthode après inspection du test nécessite un nouveau
holdout ou doit être déclarée exploratoire.

Les K proposés pour un premier rapport sont `1`, `5`, `10` ; ce sont des
paramètres de protocole à confirmer selon la taille des garde-robes/pools,
pas des résultats. Pour les procédures stochastiques, proposer au moins trois
seeds, avec moyenne, dispersion et empreintes d'artefacts ; déterminer le nombre
utile après étude des ressources et de la variabilité. Un calcul déterministe
ne demande pas de seeds artificielles.

## A — CLIP existant, baseline de similarité

| Élément | Spécification proposée |
| --- | --- |
| Entrées | Images candidat/query et garde-robe/gallery, identités, catégories validées ; labels de quasi-doublons dans un jeu distinct si disponibles. |
| Méthode | Encodeur partagé `openai/clip-vit-base-patch32`, RGB, embeddings L2 de dimension 512 ; cosinus et filtrage exact de catégorie BO4 existants. Aucun fine-tuning. |
| Données | DeepFashion In-shop en priorité ; Consumer-to-shop en benchmark séparé ; un jeu local autorisé ultérieur pour transfert. |
| Métriques | Retrieval : Precision@K, Recall@K au niveau produit ; binaire identité ou quasi-doublon : Precision, Recall, F1 après seuil choisi sur validation. Rapporter aussi couverture et analyses par catégorie/domaine. |
| Critères de réussite | Exécution reproductible, absence de fuite contrôlable, résultats complets avec incertitude ; comparaison à un classement aléatoire reproductible sur les mêmes pools. Pour un usage métier, seuil de précision minimale et coût des erreurs à préenregistrer après pilote, jamais choisis sur test. |
| Limites | Même article et quasi-doublon sont deux cibles ; backgrounds et vues utilisateur peuvent dominer. Source de préentraînement non totalement auditable ; résultats non transposables automatiquement à la Tunisie. |
| Sorties attendues | Cosinus bruts par paire, rangs par query, états d'absence, courbes sur validation, seuil verrouillé, métriques et intervalles réels si l'expérience est exécutée. |

Le CLIP partagé n'est pas chargé dans cette étape. Le seuil initial `0.85` de
configuration ne remplace pas la calibration. Aucun cosinus n'est écrit comme
probabilité dans `ShoppingDecision`.

## B — FashionCLIP, candidat comparatif

| Élément | Spécification proposée |
| --- | --- |
| Entrées | Exactement les images, groupes et pools de A ; contexte textuel exclu de la comparaison image-image principale. |
| Méthode | Encodeur `patrickjohncyh/fashion-clip` à révision explicite, son processor documenté et normalisation cohérente. Adapter uniquement dans BO4 à une étape future ; ne pas remplacer la vision partagée. |
| Données | Mêmes sous-ensembles autorisés que A ; même jeu local de transfert s'il existe. |
| Métriques | Mêmes métriques que A et différence appariée B−A ; latence/mémoire observées sur même matériel ; chaque modèle calibre son propre seuil sur validation. |
| Critères de réussite | Pour retenir B, gain sur la métrique principale préenregistrée, intervalle apparié de la différence favorable, coût acceptable et absence de dégradation matérielle sur sous-groupes prioritaires selon tolérance définie avant test. Sinon conserver A ou conclure « preuve insuffisante ». |
| Limites | Biais catalogue/fond blanc ; choix de version et parent de préentraînement peuvent expliquer l'écart, pas seulement l'adaptation mode. Compatibilité Python 3.13 et bibliothèques à vérifier avant installation future. |
| Sorties attendues | Registre du checkpoint, embeddings dans un espace distinct, résultats appariés, erreurs comparées, recommandation de modèle justifiée par observations. |

La carte officielle décrit une évolution vers FashionCLIP 2.0 basée sur LAION.
Si cette version est retenue, ajouter le parent non adapté comme contrôle
optionnel pour isoler l'effet du fine-tuning mode. Ne pas mélanger les embeddings
A et B dans une recherche, même si leurs dimensions coïncident.
[Version et parent décrits par les auteurs](https://huggingface.co/patrickjohncyh/fashion-clip).

## C — baseline explicable de compatibilité

| Élément | Spécification proposée |
| --- | --- |
| Entrées | `(candidat, ensemble de tenue incomplet, contexte)` ; catégories, couleurs, styles/saisons explicitement observés et indicateurs de données manquantes. |
| Méthode | Future régression logistique régularisée sur des features invariantes à l'ordre : composition par rôles, interactions de catégories, concordances de contexte/style/saison observées et statistiques descriptives des couleurs documentées. Coefficients appris sur train ; aucun poids 40/30/30. |
| Données | Polyvore Outfits disjoint si droits/accessibilité clarifiés ; labels faibles de train identifiés ; validation/test humainement vérifiés selon le protocole BO4. |
| Métriques | PR-AUC avec convention AP précisée, AUC-ROC, F1 au seuil validation ; NDCG@K seulement sur pools de complétions avec pertinence annotée ; couverture/métadonnées et calibration si probabilités revendiquées. |
| Critères de réussite | Dépasser un contrôle fondé sur la prévalence et un contrôle catégories seules sur la métrique primaire avec incertitude ; montrer que le signal reste utile quand la composition des négatifs est contrôlée. Ne pas déployer si seuls les artefacts de génération expliquent le résultat. |
| Limites | Features et coefficients ne démontrent pas une causalité ; données de contexte incomplètes, labels culturels situés ; cooccurrence et compatibilité peuvent être confondues. |
| Sorties attendues | Liste de features, coefficients, ablations, calibrateur éventuel appris sur validation, erreurs et disponibilité ; référence d'évaluation avant toute sortie `evaluated`. |

Cette baseline est simple car elle apprend peu de paramètres et ses associations
peuvent être inspectées. Elle n'est pas implémentée ici. Une baseline de fréquence
des catégories ou de cooccurrence peut être utile comme **contrôle**, mais une
cooccurrence élevée ne devient pas un label de compatibilité. Si les couleurs
ne sont pas disponibles, l'ablation doit utiliser uniquement des métadonnées
observées et déclarer la réduction de périmètre.

## D — modèle appris de compatibilité d'ensembles

| Élément | Spécification proposée |
| --- | --- |
| Entrées | Candidat et ensemble/contextes de C ; embeddings de vêtements d'un unique encodeur, catégories et métadonnées disponibles. |
| Méthode | Candidat initial : réseau d'ensembles de type DeepSets avec encodeur image gelé, agrégation invariante à l'ordre et interactions candidat–contexte. Choisir complexité et régularisation sur train/validation ; fine-tuning du backbone seulement après preuve de données suffisantes, dans une étape distincte. |
| Données | Même corpus et splits que C, labels/négatifs compatibles avec l'objectif ; aucun démarrage si les ensembles annotés ou droits sont insuffisants. |
| Métriques | Mêmes métriques et pools que C ; courbes d'apprentissage, sensibilité à taille d'ensemble, données absentes et permutation de l'ordre. |
| Critères de réussite | Gain apparié démontré face à C sur métrique principale, stabilité entre seeds, généralisation aux produits distincts, et qualité/couverture acceptables selon critères préenregistrés. Une hausse sur nondisjoint seule ne suffit pas. |
| Limites | Besoin de labels fiables et capacité limitée par leurs biais ; modèle de tenue n'est pas encore modèle de garde-robe entière ; risque d'apprendre le générateur de négatifs. |
| Sorties attendues | Architecture/version, protocole de training futur, modèle/empreintes si autorisés, tests d'invariance, ablations et rapport sans scores fabriqués. |

L'encodeur retenu pour la redondance n'est pas nécessairement le meilleur pour la
compatibilité : comparer les représentations sous budget expérimental contrôlé.
Un modèle qui prend tout un ensemble est une hypothèse de recherche, pas un
modèle déjà validé par l'existence de `CompatibilityEngine`.

## E — observations scientifiques et contraintes budgétaires

| Élément | Spécification proposée |
| --- | --- |
| Entrées | Requête Pydantic, résultats de redondance/compatibilité disponibles avec provenance, prix et budget explicitement déclarés. |
| Méthode | Évaluer d'abord la politique actuelle : veto de budget connu, abstention sinon sans compatibilité évaluée. Pour une future politique, contraintes explicites puis sélection/abstention validée ; aucune moyenne pondérée arbitraire des dimensions. |
| Données | Scénarios synthétiques marqués pour invariants monétaires ; futurs scénarios contextualisés autorisés et annotés pour pertinence d'achat, distincts des simples labels de tenue. |
| Métriques | Nombre/taux de violations budgétaires, erreurs de statut, taux d'abstention, couverture ; pertinence conditionnelle des recommandations seulement si label d'achat disponible ; NDCG@K uniquement avec plusieurs candidats annotés. |
| Critères de réussite | Aucune violation dans le jeu d'invariants ; zéro `buy` injustifié dans la politique actuelle ; raisons manquantes traçables. Une politique nouvelle nécessite une amélioration évaluée sous contrainte et son propre holdout, pas uniquement de bons scores A/D. |
| Limites | Prix hors frais, devises manquantes, garde-robe partielle ; compatibilité n'est pas préférence d'achat ni satisfaction réelle. Aucun succès commercial déduit de tests hors ligne. |
| Sorties attendues | Rapport séparant observations, règles et interprétations, `ShoppingDecision` conforme, motifs d'abstention/veto ; aucun niveau de confiance sans calibration et définition de sa cible. |

Les erreurs de modèle et les exceptions techniques sont analysées séparément des
labels « achat peu pertinent ». Une incompatibilité de devises n'est pas une
preuve de dépassement budgétaire. Une préférence d'achat ne se déduit pas d'un
cosinus élevé. L'intégration future préservera une entrée BO4 autonome, sans LLM
ni orchestrateur requis pour les évaluations déterministes.

## Protocole budget : aucun Deep Learning nécessaire

La faisabilité compare deux montants déclarés dans une même devise :
`delta = budget − prix`, `dépassement = max(prix − budget, 0)`.
Un réseau ajouterait erreurs et dépendance aux données à une règle exacte.
Le budget n'est ni appris à partir des habitudes ni estimé à partir du catalogue.

| Scénario synthétique à tester | Attendu |
| --- | --- |
| Prix inférieur au budget, tous deux en TND | `affordable`, delta positif exact et dépassement nul. |
| Prix égal au budget en TND | `affordable`, delta et dépassement nuls. |
| Prix supérieur au budget en TND | `exceeded`, delta négatif et dépassement positif exact ; veto `skip`. |
| Écarts de `Decimal("0.001")` | Préserver la précision ; il s'agit d'une fixture monétaire, pas d'un prix utilisateur réel. |
| Prix/budget nuls | Prix nul et budget nul acceptables ; prix positif sur budget nul dépassé, sans division. |
| TND contre EUR ou USD connus | `incompatible_currency`, aucun delta/conversion. |
| Budget, prix ou une devise absents | `unknown`, motifs d'absence, aucune conclusion favorable. |
| Valeurs négatives, NaN/Inf, flottants ou booléens | Erreur de validation, pas de résultat monétaire fabriqué. |
| Montants longs/précision ambiante réduite | Soustraction exacte dans les limites des ressources ; aucune modification du contexte global. |
| Frais/remises inconnus | L'évaluation ne concerne que le montant fourni ; coût total non établi. |

Les tests existants couvrent ces classes principales en TND. Documenter, lors
d'une extension future, la convention de prix total et les limites de taille des
entrées. Aucune conversion n'est disponible ; un futur taux devrait avoir source,
date, sens, devises et règle d'arrondi explicites.

## Définitions de métriques et calibration

Pour une classification binaire avec positifs définis :
`Precision=TP/(TP+FP)`, `Recall=TP/(TP+FN)`,
`F1=2×Precision×Recall/(Precision+Recall)`.
Rapporter matrice de confusion, support et conventions lorsque les dénominateurs
sont nuls. Le seuil utilise `cosinus ≥ t` pour une tâche de redondance donnée,
sans réinterpréter le cosinus comme probabilité. Choisir `t` sur validation par
un critère annoncé, par exemple maximiser le rappel sous précision minimale
convenue ; documenter le comportement si aucun seuil ne satisfait la contrainte.
Ne pas optimiser un seuil par catégorie sans support suffisant.

Pour une query `q`, avec `R_q` ensemble de **produits** pertinents dans un pool
figé et `L_q(K)` les `K_q=min(K,taille_pool)` premiers produits :
`Precision@K=|L_q(K)∩R_q|/K_q`,
`Recall@K=|L_q(K)∩R_q|/|R_q|`.
Cette convention de Precision@K doit être nommée car certains benchmarks divisent
toujours par K. Dédupliquer les vues d'un produit avant classement selon une
règle figée ; rapporter séparément le retrieval au niveau image si nécessaire.
Un pool vide n'a pas de Precision@K ; une query sans positif n'a pas de Recall@K.
Compter ces cas dans la couverture et rapporter les fausses alertes sur queries
sans positif. Sans jugement complet du pool, ne pas prétendre connaître Recall@K.

Pour la compatibilité : AUC-ROC mesure le classement positifs/négatifs, nécessite
les deux classes ; PR-AUC est sensible à la prévalence et doit préciser
Average Precision ou intégration trapézoïdale. Retenir AP comme convention
principale proposée, identique entre modèles. Ne pas comparer ces mesures entre
jeux avec ratios de négatifs différents sans le signaler.

`DCG@K=Σ_i (2^rel_i−1)/log2(i+1)` et `NDCG@K=DCG@K/IDCG@K` utilisent les
grades annotés, pas les cosinus. Si `IDCG=0`, déclarer la query non définie et
rapporter son effectif séparément. Un FITB avec un seul bon choix mesure une
tâche différente d'un catalogue où plusieurs complétions sont acceptables.
L'ordre de stockage des réponses ne doit jamais être une feature.

Une régression logistique ou un réseau peut fournir une sortie dans `[0,1]` sans
être calibré. Si une probabilité est revendiquée, apprendre une calibration sur
validation réservée ou prédictions hors pli, puis examiner fiabilité, Brier,
log-loss et ECE avec bins annoncés. Des négatifs rééchantillonnés modifient la
prévalence : leur calibration ne se transfère pas automatiquement à la population
réelle. Sans probabilité définie/évaluée, laisser la confiance finale à `None`.

## Incertitude, biais et critères de décision scientifique

Définir la métrique principale et les critères métier avant le test, sans choisir
après coup celui qui favorise FashionCLIP. Utiliser des différences appariées sur
les mêmes queries et un bootstrap par groupes d'identités/composantes ou
utilisateurs, pas par paires corrélées. Rapporter intervalles de confiance
proposés à 95 %, effectifs, variance entre seeds et limites de l'indépendance.
Les comparaisons secondaires multiples restent exploratoires ou utilisent une
correction annoncée. Un manque de puissance conduit à « incertain », pas à un
gain établi.

Analyser catégories, sources, types de photos, saisons/occasions observées,
couverture des métadonnées et préférences locales déclarées. Comparer, lorsque
disponible, un benchmark public et un holdout local indépendant. Ne pas conclure
sur un sous-groupe trop petit ; signaler cette limite. Ni la Tunisie ni une
préférence de couverture ne doivent être inférées à partir de l'apparence.

Les effectifs minimaux, précision minimale métier, tolérance de dégradation,
budget matériel et taille du pilote restent **à convenir après inventaire**,
avant consultation du test. Aucune valeur de performance attendue n'est inventée.

## Vérification logicielle et livrables futurs

La suite existante peut être vérifiée sans modèle/réseau depuis la racine :

```powershell
python -B -m pytest -p no:cacheprovider -o python_files=bo4_farah_test_*.py ai/agents/bo4_farah_smart_shopping/tests/ -q
```

Le motif est nécessaire aux noms imposés ; aucune configuration commune n'est
modifiée. Ces tests ne sont pas les expériences A à E. Une future évaluation
devra conserver manifests, provenance, checkpoints et processors à révisions
exactes, hyperparamètres, exclusions, prédictions, métriques calculées et rapport
d'erreurs ; ne publier les données/embeddings que selon leurs droits.

Pour cette sous-étape, les livrables se limitent aux trois documents. Prochaine
action recommandée : valider définitions des labels, contextes prioritaires,
critères de réussite et conditions d'accès ; planifier ensuite un pilote limité
autorisé. Aucun dataset, FashionCLIP, entraînement, ingestion, Qdrant, RAG ou
LangGraph n'est démarré ici.
