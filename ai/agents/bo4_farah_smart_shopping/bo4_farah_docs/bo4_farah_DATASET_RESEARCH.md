# BO4 Farah — recherche et sélection des datasets

Date de consultation : **13 octobre 2026**. Statut : étude documentaire uniquement.
Les pages officielles et dépôts des auteurs ont été consultés en ligne ; aucune
archive de données ni aucun poids de modèle n'a été téléchargé. Les formats
internes non accessibles restent à vérifier. Les recommandations ci-dessous
sont des choix méthodologiques, pas des résultats expérimentaux.

## Audit du socle existant

Branche constatée : `BO4_Farah`. Les onze fichiers BO4 existants ont été examinés,
ainsi que `ai/vision/clip_model.py` et `ai/vision/image_encoder.py` en lecture seule.

| Composant | Contrat constaté | Conséquence pour les expériences |
| --- | --- | --- |
| Schémas Pydantic | Types stricts, champs supplémentaires interdits ; identifiants non vides ; données manquantes facultatives. | Ne pas injecter des annotations de recherche directement comme nouveaux champs métier. |
| Montants et devises | `Decimal` ou chaîne décimale ; montants finis non négatifs ; devise de trois lettres majuscules. | Conserver la devise source ; aucun prix étranger ne devient un prix tunisien. |
| Garde-robe | `None` = indisponible ; `[]` = connue et vide. | Mesurer séparément ces cas et la couverture d'encodage. |
| Redondance | `rank_visual_redundancy(candidate, candidate_embedding, wardrobe, *, top_k=None, expected_dimension=None)` ; catégories connues exactement égales. | Versionner une table de catégories avant comparaison ; ne pas inférer la catégorie à partir du score. |
| Cosinus | Fonction pure, vecteurs finis non nuls et dimensions compatibles ; résultat brut `[-1,1]`. | Aucun cosinus n'est une probabilité ni un score métier calibré. |
| Budget | `evaluate_budget(product, budget)` ; statuts `affordable`, `exceeded`, `unknown`, `incompatible_currency`. | Évaluer la conformité des règles, pas entraîner un réseau. |
| Compatibilité | `CompatibilityInput` : candidat, garde-robe, métadonnées ; protocole `CompatibilityEngine.evaluate`. | Prévoir une correspondance documentée entre ensembles annotés et contexte de garde-robe. |
| Résultat de compatibilité | Score optionnel `[0,1]` ; `evaluated` exige score et référence de méthode ; version actuelle toujours `not_evaluated`. | Les annotations ne constituent pas encore un moteur évalué. |
| Décision | Recalcule le budget ; `skip` uniquement pour dépassement connu, sinon `insufficient_information`. | L'expérience finale devra distinguer la politique actuelle d'une future politique apprise. |
| État/configuration | État typé sans infrastructure ; collection réservée `dressme_bo4_farah_shopping_knowledge`. | BO4 reste indépendant de l'orchestrateur ; aucune collection nécessaire à ces expériences. |

L'encodeur partagé expose `encode_image(image_path: str) -> list[float]`, convertit
l'image en RGB, utilise l'inférence sans gradient et une normalisation L2, puis
vérifie **512 dimensions**. Le checkpoint dans le code est
`openai/clip-vit-base-patch32`. Les poids/processeurs sont lazy, mais l'import de
`clip_model.py` importe Torch/Transformers et sélectionne CPU/CUDA : il n'a pas été
importé pour cet audit. La version exacte des poids et du processor reste à figer
avant une expérience, car le code actuel ne fixe pas de révision.

Le seuil de configuration `0.85` n'est ni calibré ni utilisé par le classement.
Les scores de décision et la confiance restent `None`. Aucun changement de ces
contrats n'est nécessaire pour cette sous-étape documentaire. Les 134 tests
annoncés sont des tests logiciels synthétiques, pas une validation de CLIP.

## Datasets candidats et conditions vérifiées

### 1. DeepFashion — In-shop Clothes Retrieval : priorité pour l'identité

- **Source primaire / annotations** : la page propose images, identités/paires,
  bounding boxes, landmarks, attributs et partitions. C'est un benchmark de
  retrieval avec variations de pose et d'échelle. Images et annotations sont
  distribuées séparément ; extensions et schéma exact des tables devront être
  vérifiés dans une archive autorisée.
  [Page officielle In-shop](https://mmlab.ie.cuhk.edu.hk/projects/DeepFashion/InShopRetrieval.html).
- **Conditions** : DeepFashion est réservé à la recherche non commerciale ;
  redistribution interdite hors copies internes autorisées. Les images ne sont
  pas la propriété du laboratoire. Certains téléchargements demandent un accord
  signé et un accès institutionnel. Ne pas annoncer une licence MIT/CC.
  [Accord officiel DeepFashion](https://mmlab.ie.cuhk.edu.hk/projects/DeepFashion.html).
- **Intérêt proposé BO4** : tester la reconnaissance du même produit sous plusieurs
  vues, puis la robustesse aux négatifs de même catégorie. Les identités ne
  labellisent pas des quasi-doublons fonctionnels.
- **Limites et fuites** : images répétées, variantes ou poses du même produit ;
  séparer par famille produit avant de former les paires. Les splits fournis
  doivent être audités, pas supposés exempts de fuite.
- **Tunisie** : aucune représentativité locale établie ici ; intérêt technique
  pour le retrieval, transfert aux garde-robes locales à évaluer séparément.

### 2. DeepFashion — Consumer-to-shop : robustesse aux photos utilisateur

La source décrit des correspondances entre photos consommateurs et boutique,
des annotations de boîtes, types/source, paires et partitions. Les formats
effectifs des tables restent à vérifier ; ne pas confondre cette variante avec
In-shop. [Page officielle Consumer-to-shop](https://mmlab.ie.cuhk.edu.hk/projects/DeepFashion/Consumer2ShopRetrieval.html).

Même accord DeepFashion ci-dessus. **Usage proposé** : deuxième benchmark de
similarité pour le décalage entre photo de garde-robe et image catalogue. **Limites** :
occlusions/fonds/personnes ; la paire d'identité n'est pas une tenue compatible.
**Fuite** : regrouper les vues commerciales et consommateurs d'une identité,
y compris les éventuels doublons avec d'autres variantes DeepFashion. **Tunisie** :
ce décalage photographique est pertinent comme hypothèse de test ; sa
représentativité culturelle ou commerciale n'est pas vérifiée.

### 3. DeepFashion — Category and Attribute Prediction : métadonnées

Images avec catégories, attributs, boîtes et partitions ; tâches de classification
et d'attributs. Les labels ne sont pas des labels de complémentarité. La page
annonce un accès sans chiffrement pour cette variante, ce qui ne supprime pas
l'accord DeepFashion. Les tables devront être inspectées pour leurs valeurs et
leur format. [Page officielle Attribute Prediction](https://mmlab.ie.cuhk.edu.hk/projects/DeepFashion/AttributePrediction.html).

**Usage proposé** : préparer une correspondance de catégories et étudier la
qualité de métadonnées. **Limites/fuites** : familles de produits et photos
réutilisées entre variantes ; bruit des attributs à mesurer. Ne pas traiter deux
images partageant une catégorie comme deux vues du même article. **Tunisie** :
vocabulaire/catégories locaux à comparer à cette taxonomie, sans supposer que les
attributs disponibles décrivent les usages locaux.

### 4. DeepFashion2 : extension de robustesse, pas premier choix

Le dépôt décrit 13 catégories, images JPEG et annotations JSON par image, avec
boîtes, masques, landmarks et facteurs visuels. Les correspondances utilisent
`pair_id` et un `style` strictement positif identique ; `style=0` ne fournit pas
une paire positive établie. Le champ `style` distingue des variantes visuelles,
pas un style vestimentaire général. Accès aux archives par formulaire/mot de
passe. [Dépôt officiel DeepFashion2](https://github.com/switchablenorms/DeepFashion2).

**Licence** : texte exact non vérifié ; le formulaire lié a renvoyé une erreur
d'accès lors de cette consultation. Ne pas lui attribuer automatiquement l'accord
DeepFashion original ni une licence de code. **Usage proposé** : évaluer occlusion,
point de vue et photo utilisateur, avec crops issus de boîtes de référence.
**Limites/fuites** : coût d'adaptation, scènes multi-articles ; regrouper par
`pair_id` et famille visuelle. Les labels test officiels peuvent nécessiter une
évaluation externe : prévoir un test BO4 distinct si nécessaire, jamais calibrer
sur le test officiel. **Tunisie** : transfert photographique à tester ; couverture
des catégories locales et représentativité non démontrées.

### 5. Polyvore Outfits — Vasileva et al., ECCV 2018 : priorité compatibilité

Le dépôt des auteurs renvoie à une distribution proposant tenues, articles,
catégories, descriptions, tâches de compatibilité/FITB et splits **disjoint**
(articles distincts) ou **nondisjoint** (articles partagés). La page indique Parquet ;
schéma des colonnes/encodage des images et fidélité aux archives historiques à
vérifier après accès autorisé.
[Distribution reliée par les auteurs](https://huggingface.co/datasets/mvasil/polyvore-outfits),
[dépôt de référence](https://github.com/mvasil/fashion-compatibility).

**Conditions contradictoires** : la page déclare CC BY 4.0, mais demande un accès
académique/non lucratif et précise que les auteurs ne détiennent pas les droits
des images/métadonnées. Statut de réutilisation à clarifier auprès des auteurs
avant acquisition. La BSD-3-Clause du code n'établit pas les droits des images.

**Usage proposé** : compatibilité d'ensembles, candidat avec tenue incomplète,
classement de complétions. **Limites/fuites** : une composition publiée n'est pas
une préférence universelle ; split disjoint prioritaire, contrôle des doublons
visuels entre identifiants. **Tunisie** : aucune validation locale établie ;
évaluation des occasions et préférences déclarées indispensable.

### 6. Maryland Polyvore — Han et al., ACM MM 2017 : alternative historique

Le dépôt fournit JSON de tenues/articles et questions FITB, fichier texte de
compatibilité, catégories et liens images. Il signale des URLs originales mortes
et renvoie à un miroir non officiel pour les images. Ne pas confondre cette
version avec Polyvore Outfits 2018.
[Dépôt dataset des auteurs](https://github.com/xthan/polyvore-dataset).

**Conditions** : dépôt marqué Apache-2.0 ; portée sur les images tierces et droits
du miroir non vérifiés. Ne pas présenter toutes les images comme librement
réutilisables. **Usage proposé** : comparaison secondaire de compatibilité/FITB
si accès et droits clarifiés. **Limites/fuites** : disponibilité, ancienneté,
articles répétés dans plusieurs tenues ; audit d'identité indépendant. Les prix
historiques éventuellement présents ne sont ni des budgets ni des prix TND.
**Tunisie** : pas de preuve de représentativité ; ne pas importer ses préférences
comme normes locales.

### 7. FashionIQ : recherche relative, usage secondaire

Source des auteurs : recherche d'images avec feedback textuel relatif ; dossiers
captions et image_splits, images et attributs liés. Les fichiers de captions/splits
sont à vérifier pour leurs schémas. Le README cite **CDLA**, sans préciser la
variante/version contractuelle ; droits et portée sur les images à clarifier,
plutôt que d'affirmer CDLA-Permissive ou MIT.
[Dépôt officiel FashionIQ](https://github.com/XiaoxiaoGuo/fashion-iq).

**Usage proposé** : futur test d'intention « similaire mais différent » et retrieval
conditionné par texte. **Limites** : cible de recherche relative, pas label de
doublon ni de tenue ; protocole multimodal différent de la baseline image-image.
**Fuites** : grouper image de référence/cible par identités et variantes, vérifier
les splits. **Tunisie** : langue, descriptions et catégories à examiner ; aucune
validation français/arabe tunisien ou usage local établie.

### 8. FEIDEGGER : descriptions fines, complément éventuel

Le dépôt Zalando décrit des images haute résolution de robes et cinq descriptions
allemandes par image. Un fichier de distribution JSON est visible ; champs et
validité des références d'images non inspectés. Licence MIT affichée pour le
dépôt, portée sur chaque image tierce à confirmer avant réutilisation.
[Dépôt FEIDEGGER](https://github.com/zalandoresearch/feidegger),
[index du fichier de données](https://github.com/zalandoresearch/feidegger/tree/master/data).

**Usage proposé** : étude secondaire des attributs/descriptions et retrieval
multimodal. **Limites/fuites** : uniquement robes, pas tenues ni identités
multi-vues établies ; garder les cinq descriptions d'une image dans le même
split, contrôler variantes visuelles. **Tunisie** : catalogue et allemand ne
justifient aucune généralisation locale ; traduction éventuelle à évaluer et
identifier comme annotation dérivée.

### 9. Fashion-MNIST : contrôle pédagogique, non benchmark principal BO4

La source Zalando annonce images en niveaux de gris `28×28`, dix classes,
distribution IDX compressée et licence MIT.
[Dépôt officiel Fashion-MNIST](https://github.com/zalandoresearch/fashion-mnist),
[licence publiée](https://github.com/zalandoresearch/fashion-mnist/blob/master/LICENSE).

**Usage proposé** : contrôle de classification/prétraitement uniquement.
**Limites** : résolution et absence de couleur, pas de tenues annotées ni de
vérité terrain de quasi-doublon. **Fuites** : les splits fournis ne constituent
pas une garantie de séparation par identité produit ; ces identités doivent
être établies pour une autre tâche. **Tunisie** : aucune représentativité locale
déduite de ces classes ; insuffisant pour valider Smart Shopping. Agrandir les
images pour CLIP ne restaure pas les détails manquants.

## Choix recommandé et hypothèses

| Besoin BO4 | Choix proposé | Pourquoi | Condition avant utilisation |
| --- | --- | --- | --- |
| Même produit sous plusieurs vues | DeepFashion In-shop | Annotations d'identité adaptées à cette vérité terrain. | Accord d'usage, audit identités/splits et formats. |
| Photo utilisateur contre catalogue | Consumer-to-shop ; DeepFashion2 ensuite | Analyse du changement de domaine et des facteurs visuels. | Droits vérifiés et protocole distinct par variante. |
| Quasi-doublon fonctionnel | Annotation BO4 future d'un sous-ensemble autorisé | Ce label n'est pas fourni automatiquement par l'identité produit. | Définition de substituabilité validée par annotateurs. |
| Compatibilité entre catégories | Polyvore Outfits disjoint | Ensembles de vêtements et séparation des articles. | Clarification des conditions contradictoires et audit des labels. |
| Métadonnées/classification | DeepFashion Attributes | Taxonomie/attributs, sans prétention de compatibilité. | Qualité des annotations et mapping BO4 à vérifier. |
| Intention textuelle | FashionIQ, FEIDEGGER en secondaire | Questions complémentaires, pas substituts aux labels BO4. | Conditions et adaptation linguistique clarifiées. |

Recommandation : séparer les données de redondance des données de compatibilité.
Ne pas choisir FashionCLIP avant de définir les labels et une baseline CLIP
reproductible. Aucun dataset étudié ne démontre à lui seul une pertinence pour
la population tunisienne ni un bénéfice d'achat ; un futur jeu local autorisé
devra servir à mesurer cette généralisation.

## FashionCLIP : candidat de modèle, pas dataset public garanti

La carte officielle `patrickjohncyh/fashion-clip` affiche MIT, décrit des données
Farfetch anglaises et un biais vers les images produit sur fond blanc. Elle
mentionne une mise à jour FashionCLIP 2.0 reposant sur un checkpoint LAION.
Ce nom ne désigne donc pas une version unique immuable. La mise à disposition
des poids ne garantit pas l'accès ou les droits au corpus d'entraînement.
[Carte officielle FashionCLIP](https://huggingface.co/patrickjohncyh/fashion-clip).

Pour comparer à CLIP OpenAI, fixer une révision exacte et le processor. Si la
version repose sur LAION, l'écart mesuré combine changement de préentraînement
et adaptation mode ; ajouter ce parent comme contrôle futur si les ressources
le permettent. Aucun mélange d'embeddings issus de modèles différents, même
de même dimension. Les performances publiées ailleurs ne seront pas attribuées
à DressMe et ne constituent pas un critère de succès déjà satisfait.

## Vérifications restantes avant acquisition future

Confirmer les conditions d'accès, droits sur images/annotations/dérivés et
possibilités de publication ; conserver références et dates. Pour Polyvore,
résoudre la contradiction constatée ; pour DeepFashion2, consulter les termes
du formulaire inaccessible ; pour FashionIQ, identifier la version CDLA.

Inspecter ensuite un petit échantillon autorisé : lisibilité des images,
schéma exact, identifiants stables, catégories, doublons, disponibilité des
labels et distributions. Les fichiers réels, leurs empreintes et effectifs
serviront à figer une version, sans recopier des annonces web comme inventaire
de données effectivement obtenues. Aucun formulaire, contact ou demande d'accès
n'a été soumis pendant cette étape.

Pour le marché tunisien, étudier sans stéréotype les catégories présentes,
occasions, préférences déclarées, saison/contexte thermique, tailles/coupes,
langues et niveaux de budget. Ces dimensions sont des axes d'échantillonnage à
valider localement, pas des habitudes nationales supposées. Ne pas inférer une
préférence religieuse, un genre ou une identité culturelle depuis une image.
