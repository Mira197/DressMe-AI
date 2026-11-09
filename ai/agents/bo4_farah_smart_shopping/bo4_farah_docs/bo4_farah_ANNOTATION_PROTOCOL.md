# BO4 Farah — protocole d'annotation et prévention des fuites

Version documentaire initiale, 13 octobre 2026. Aucune annotation ni collecte
n'est réalisée ici. Ce protocole propose un premier contrat de recherche,
distinct des schémas métier existants et à valider par un pilote d'annotation.
Les sources/conditions des datasets figurent dans
[la recherche datasets](bo4_farah_DATASET_RESEARCH.md).

## Unités et traçabilité

Chaque article devra posséder un identifiant de source, un identifiant produit
canonique, une famille de variantes si connue et des références d'images.
Conserver origine, droits vérifiés, empreinte d'image, type de vue, catégorie
source et catégorie BO4 issue d'un mapping versionné. Identifiant d'image,
identifiant de produit et famille de variantes ne sont pas interchangeables.
Les champs inconnus restent absents, avec une raison explicite.

Les futures tables d'annotation, non créées ici, devront décrire :

| Table conceptuelle | Champs nécessaires |
| --- | --- |
| Articles | source/version, product_id canonique, variant_family_id, image_refs/hash, catégories source/BO4, métadonnées et leur provenance. |
| Paires de redondance | pair_id, deux produits/images, groupe de split, relation d'identité, substituabilité, labels indépendants, justification et adjudication. |
| Tenues/contexte | outfit_id, ensemble d'articles uniques, contexte déclaré, source, groupe de split, indication de tenue source ou de corruption. |
| Complétions BO4 | example_id, candidat, sous-ensemble de tenue, garde-robe éventuelle, contexte, pool de candidats et pertinence par candidat. |
| Jugements | identifiant pseudonyme d'annotateur, version des consignes, label, raisons, incertitude déclarée, date et statut d'adjudication. |

Les labels, splits et métadonnées expérimentales resteront dans une couche BO4
de recherche future. Aucun ajout aux modèles Pydantic actuels n'est proposé ici.
Chaque nouveau fichier futur devra également porter `bo4_farah` dans son nom.

## Redondance : distinguer identité et substituabilité

Deux axes sont nécessaires : l'identité du produit et la redondance d'usage.

| Label de relation proposé | Définition opérationnelle | Utilisation |
| --- | --- | --- |
| `identical_item` | Même référence produit/variante attestée par la source, photographiée différemment. | Positif de retrieval d'identité. |
| `near_duplicate` | Identités différentes mais rôle, coupe et détails suffisamment proches pour être substituables dans le contexte annoté. | Positif de redondance fonctionnelle, à annoter humainement. |
| `visual_resemblance` | Traits communs sans identité ni substituabilité établie. | Négatif difficile pour l'identité ; pas automatiquement négatif fonctionnel. |
| `distinct` | Identité différente et absence de substituabilité selon les consignes. | Négatif confirmé dans une catégorie comparable. |
| `uncertain` | Détails ou contexte insuffisants, annotateurs en désaccord non résolu. | Exclure du label binaire principal, compter dans la couverture. |

Un même produit peut exister en plusieurs coloris/coupes : documenter la granularité
de l'identité plutôt que déclarer toute sa famille positive. Pour `near_duplicate`,
la question posée est : « Dans le contexte indiqué, l'un remplacerait-il l'autre
sans apporter une option vestimentaire substantiellement différente ? » Couleur
seule ou proximité CLIP seules ne suffisent pas. Une paire ne reçoit pas un label
`distinct` simplement parce qu'elle n'apparaît pas dans la liste de positifs.

La redondance de l'article **n'implique pas** que l'achat soit inutile : remplacement
d'un article usé, quantité souhaitée ou préférence déclarée relèvent d'un contexte
d'achat séparé. Le dataset visuel ne mesure pas ces motivations.

### Construction des paires

Construire les positifs d'identité avec la relation d'identité attestée et plusieurs
vues distinctes ; ne pas utiliser deux copies du même fichier comme preuve de
robustesse. Pour DeepFashion2, respecter `pair_id` et `style>0` identiques ; ne
pas importer son champ `style` comme style vestimentaire BO4.
[Définition officielle des paires](https://github.com/switchablenorms/DeepFashion2).

Former les négatifs principaux entre produits d'une catégorie comparable :
échantillons variés et négatifs difficiles visuellement proches, avec confirmation
du label. Pour l'identité, une autre identité peut être négative tout en étant
un quasi-doublon fonctionnel : conserver les deux annotations. Les variantes dont
l'identité est douteuse restent `uncertain`.

La catégorie comparable provient d'une table taxonomique validée, identique pour
les modèles comparés. Le code actuel exige des catégories exactement égales.
Garder cette règle comme baseline ; toute extension à des sous-catégories ou
synonymes est une ablation future, jamais une correction implicite guidée par
le résultat. Rapporter catégories manquantes, exclusions et erreurs du mapping.

Limiter le nombre de paires par identité pour qu'un produit avec beaucoup de
photos ne domine pas. Définir à l'avance quotas par catégorie/domaine, proportion
de négatifs difficiles et inclusion des variantes. Les fixer après un inventaire
autorisé et un pilote, sans fabriquer d'effectifs aujourd'hui. Les négatifs minés
par un modèle doivent être identifiés comme tels ; comparer sur un jeu commun
confirmé et inclure des négatifs indépendants du modèle pour limiter le biais.

Évaluer séparément : (a) identité attestée ; (b) quasi-doublon fonctionnel annoté.
Ne pas annoncer la performance sur (a) comme preuve de réussite sur (b).

## Compatibilité : un ensemble dans un contexte

Définition proposée : un ensemble est compatible si les articles peuvent former
une tenue cohérente pour une occasion et un contexte explicités, sans contradiction
pratique manifeste, et acceptable selon les préférences déclarées à évaluer.
Il n'existe pas de compatibilité universelle déduite du pays, du genre ou d'une
proximité d'embeddings.

La tenue est un ensemble non ordonné `S={article_1,...,article_n}` d'identifiants
uniques, associé à un contexte `c`. Un exemple de complétion est `(x,S,c)`, où
le candidat `x` n'est pas déjà dans `S`. Les règles d'exclusion des décorations,
accessoires et tenues multi-options devront être fixées. Le protocole peut
inclure superposition de vêtements, sans imposer arbitrairement un seul haut.

Pour BO4, une garde-robe entière contient plusieurs tenues possibles : elle ne
doit pas être évaluée comme si tous ses articles étaient portés simultanément.
Le pilote évaluera d'abord des complétions de sous-ensembles annotés. Le futur
passage à une garde-robe utilisera une génération de sous-ensembles documentée,
avec ensemble de candidats identique entre modèles et validation de l'agrégation.
Ni un maximum sur un nombre variable de tenues ni un vote non calibré ne seront
présentés comme une probabilité globale de compatibilité.

### Labels et observations

| Label proposé | Consigne |
| --- | --- |
| `compatible` | Tenue jugée cohérente et praticable dans le contexte décrit. |
| `incompatible` | Contradiction identifiée et justifiée dans ce contexte. |
| `context_dependent` | Compatible pour certains contextes, sans contexte suffisant pour conclure ici. |
| `unjudgeable` | Image/métadonnée absente, ambiguïté majeure ou désaccord non résolu. |

Pour un classement de complétions, une annotation graduée distincte est proposée :
`0` incompatible, `1` acceptable, `2` particulièrement pertinente pour le contexte.
Ces entiers sont une échelle ordinale **proposée**, pas des scores mesurés ni des
probabilités ; « non jugeable » reste une valeur séparée. Tester au pilote que les
annotateurs distinguent les niveaux avant d'utiliser NDCG. Les labels binaires
principaux proviennent des jugements compatibles/incompatibles adjudicés.

Observer catégories/roles, couleurs/palettes, motifs, style déclaré, matière si
connue, saison et occasion. Distinguer la couleur visible de celle mentionnée,
et conserver la source. L'absence de saison n'est pas un label d'incompatibilité.
Ne pas transformer des préférences personnelles en règles absolues de couleur.
Pas de pondérations préfixées prétendument validées.

### Positifs et négatifs sans faux négatifs automatiques

Une tenue publiée est un **positif faible** de composition, pas un vote universel.
Elle peut servir de signal d'entraînement identifié comme faible. Le jeu BO4
principal de validation/test doit comprendre une vérification humaine, avec
contexte explicite ; ne pas mélanger ces labels avec les questions officielles
sans préciser que le benchmark change.

Générer des candidats négatifs uniquement **à l'intérieur du split**, en remplaçant
un article par un autre du même rôle/catégorie et en conservant taille de tenue
et présence des métadonnées autant que possible. Cela évite une tâche triviale
basée sur la catégorie ou le nombre d'articles. Inclure des perturbations de
style/saison/contexte et des négatifs difficiles, mais faire annoter chaque
corruption : remplacer une chemise peut produire une autre tenue parfaitement
compatible. Une corruption compatible devient un positif alternatif ; une
corruption indécidable reste hors classification principale.

Ne pas utiliser comme vérité terrain négative : absence de cooccurrence, produit
non choisi, faibles likes, prix élevé ou faible cosinus inter-catégories. Le
budget est séparé des labels de compatibilité. Éviter de fabriquer tous les
négatifs avec un seul modèle, une seule catégorie ou des métadonnées manquantes.
Rapporter la fraction de corruptions finalement jugées compatibles/incertaines.

## Procédure humaine et contrôle de qualité

Proposition initiale : deux annotations indépendantes par unité, puis adjudication
par un troisième lecteur des désaccords ; ces nombres sont un choix de protocole,
pas une garantie de fiabilité. Prévoir un pilote diversifié, former les annotateurs
sur les consignes et mesurer l'accord avant de figer le guide.

Présenter les images et le contexte autorisé, masquer scores modèles, likes,
popularité et label source, randomiser l'ordre des paires et complétions. Collecter
label, justification structurée, raison d'incertitude et observations disponibles.
Un budget ou une marque ne doit pas influencer un jugement de compatibilité
visuelle, sauf contexte explicitement étudié et séparé.

Rapporter accord brut, matrice de désaccord et Cohen kappa pour deux annotateurs
ou Krippendorff alpha si approprié, avec effectifs et incertitudes ; leur valeur
dépend aussi du déséquilibre des labels. Pour les grades ordonnés, utiliser une
mesure ordinale justifiée. Les désaccords culturellement plausibles doivent être
conservés dans l'analyse, pas effacés pour fabriquer une norme uniforme.

Adapter les consignes en français/arabe si nécessaire et vérifier leur équivalence.
Recruter des profils avec usages divers sur consentement, sans imposer une
catégorie culturelle par apparence. Tester occasions professionnelles, quotidiennes
ou festives, préférences de couverture et saisons **déclarées**, plutôt que
supposer des habitudes pour tous les utilisateurs tunisiens. Ne pas collecter
de données sensibles sans nécessité, consentement et protocole approprié.

## Split reproductible et contrôle des fuites

L'objectif est une généralisation à de nouveaux produits, pas la mémorisation
des photos ou des compositions.

1. Définir avant tout split les familles d'identité, variantes et doublons
   exacts/visuels. Un hash perceptuel ne prouve pas l'identité : les cas détectés
   doivent être vérifiés. Inclure les croisements entre datasets utilisés.
2. Pour la redondance, attribuer chaque famille à train, validation ou test,
   puis créer les paires exclusivement à l'intérieur de chaque partition.
   Les vues query/gallery d'un même produit **doivent** se rencontrer à l'intérieur
   du test pour évaluer le retrieval ; ce partage interne n'est pas une fuite
   entre entraînement et test.
3. Pour la compatibilité, interdire tout partage de tenue **et** d'identité
   produit/famille entre splits. Utiliser Polyvore disjoint comme point de départ,
   puis auditer les doublons ; nondisjoint reste un diagnostic secondaire déclaré.
   [Distinction officielle des splits](https://huggingface.co/datasets/mvasil/polyvore-outfits).
4. Pour un corpus propre, construire le graphe tenues–produits/familles et
   affecter les composantes connexes aux splits. Une composante géante peut
   empêcher un équilibre utile : documenter les exclusions ou reconstruire
   les tenues après partition des familles, sans couper silencieusement des
   liens. Les variantes d'une tenue et ses négatifs restent ensemble.
5. Si un utilisateur/source/date est répété, ajouter une évaluation dédiée de
   généralisation à nouveaux utilisateurs/sources/périodes selon disponibilité.
   Rapporter les compromis si toutes les contraintes ne peuvent coexister.
6. Réserver au sein de la validation un sous-ensemble de sélection et un de
   calibration, toujours groupés ; alternativement utiliser une validation
   croisée groupée sur train et conserver validation pour calibration. Le
   test final n'est utilisé pour aucun choix.

Les ratios/effectifs restent à fixer après inventaire et pilote : pas de split
automatique 80/10/10 annoncé sans examiner les composantes et les classes.
Versionner seed, liste des IDs, règles, mapping de catégorie et empreintes.
Contrôles requis : intersections d'IDs/familles/images entre splits, doublons,
positifs disponibles par query, taille des pools, distribution des catégories,
labels, sources et données absentes. Documenter chaque exclusion.

Les éventuels corpus de préentraînement CLIP/FashionCLIP ne sont pas totalement
auditables ici : distinguer cette incertitude de contamination des fuites
contrôlables dans BO4. Un futur jeu local nouveau et indépendant permettra
d'étudier le transfert sans prouver une absence totale de contamination.

## Mesure de couverture et critères de gel du protocole

Ne supprimer ni les requêtes sans positif, ni les catégories absentes, ni les
tenues non jugeables du rapport. Séparer performance conditionnelle sur cas
évaluables et couverture sur toutes les requêtes prévues. Définir le dénominateur
de chaque taux avant exécution.

Le protocole pourra être gelé quand les droits, définitions identité/quasi-doublon,
contexte de compatibilité, accord humain, exclusions et splits sont documentés,
et quand les choix de métriques/seuils ne dépendent pas du test. Restent à trancher :
granularité des variantes, taxonomie BO4, contextes locaux prioritaires, recrutement,
taille du pilote et coût relatif des faux doublons/faux achats pertinents.

## Complete-image derived protocol v2 and private Colab layout

`bo4_polyvore_derived_v2_test_first_pixel_disjoint` is a BO4-derived FITB experiment, not the published official disjoint benchmark. Exclude source-resolver ambiguities, repeated options/outfits, self-context candidates and repeated image content. Preserve test questions unless intrinsically invalid. Exclude validation questions whose context OR ANY option shares an item ID or exact decoded RGB image with ANY raw test item. Exclude training questions using ANY raw validation/test item or image. Never move records or change labels. Binary contradictory annotations remain quarantined and are not training targets for this FITB ranker. No style/occasion or commercial-duplicate ground truth is implied.

SHA256 of original bytes and decoded EXIF-oriented RGB pixels detects exact content reuse, including lossless re-encoding, but does not prove absence of resized/cropped/rephotographed near duplicates. Report this limit; do not advertise universal photographic-identity independence. Version and preserve the generated manifest before fitting; never choose exclusions based on model results.

Create this PRIVATE Drive structure manually only after confirming that accepted source access conditions permit your academic cloud processing; account-authorized download is not itself a blanket redistribution grant. Keep attribution, public license URL and accepted terms in your private research record. No individual author email is required by the notebook. Do not publish Drive links.

```text
MyDrive/bo4_farah_research/bo4_farah_DressMe-AI/
  ai/agents/bo4_farah_smart_shopping/
    bo4_farah_colab_compatibility.ipynb
    data/                         # BO4 Python modules, plus:
      bo4_farah_polyvore/
        train.parquet
        test.parquet
        bo4_farah_validation.parquet
        bo4_farah_train.json
        bo4_farah_valid.json
        bo4_farah_test.json
        bo4_farah_fill_in_blank_train.json
        bo4_farah_fill_in_blank_valid.json
        bo4_farah_fill_in_blank_test.json
        bo4_farah_compatibility_train.txt
        bo4_farah_compatibility_valid.txt
        bo4_farah_compatibility_test.txt
        bo4_farah_categories.csv
        bo4_farah_polyvore_item_metadata.json
    scoring/                      # existing BO4 Python modules
    evaluation/
      bo4_farah_complete_polyvore_audit.json
      bo4_farah_new_parquet_revision.json
      bo4_farah_derived_v2_manifest.json
    bo4_farah_models/bo4_farah_clip_snapshot/  # authorized complete local snapshot
```

Copy the BO4 code dependencies needed by imports, preserving package paths. Exclude `.env`, user uploads, venv, private wardrobe, Groq secrets and unrelated BOs. Official model-internal filenames are preserved. No automatic downloads are added.

In a private Colab notebook: mount Drive explicitly with `from google.colab import drive; drive.mount('/content/drive')`. Set `REPO_ROOT=Path('/content/drive/MyDrive/bo4_farah_research/bo4_farah_DressMe-AI')`. Set `CLIP_SNAPSHOT=BO4/'bo4_farah_models/bo4_farah_clip_snapshot'`. Set `RIGHTS_EVIDENCE` to the actual applicable license/access record, not a fabricated permission. Leave `FASHIONCLIP_SNAPSHOT=None`. Use a GPU runtime if available. The notebook checks existing packages and fails if any are missing; obtain approval before installation. Run configuration and audit cells first with `RUN_TRAINING=False`, review counts, hashes and exclusions, and only then explicitly opt into training. Outputs are new timestamped BO4 run directories; no original dataset write occurs. Evaluate test once after validation selection. No actual training or evaluation has been performed by preparing this notebook.

### Local complete-data verification — 2026-10-20

Revision `22cc0c748c293a598e1df561a76abe96273cb76a`: both new image Parquets match the pinned Git/LFS pointer fingerprints; all 12 previously present files match the prior pinned audit. Train 680584657 bytes; test 659098449 bytes. All 156659 images decoded successfully. Every partition has an exact item-ID match to its historical outfits and zero missing metadata. Sources rehashed after inspection: unchanged.

Original splits share 3781/84/34 item IDs and 3796/115/42 exact-byte image hashes (train-valid/train-test/valid-test). Duplicate image-hash groups within train/valid/test: 56/0/13. Historical ambiguities and test opposite-label lines 4967/20112 remain preserved and explicitly quarantined; the binary labels are not used as FITB loss targets.

Derived v2 keeps 8749 train, 2900 validation and 15118 test FITB questions; requires 48410/14375/69992 distinct images respectively. Zero selected cross-partition item or exact-pixel overlap. Additional exclusions after initial annotation/image checks: 8190 higher-priority raw item overlaps and 72 higher-priority image overlaps. Every option is included in these checks. Exact results and exclusion records are in `evaluation/bo4_farah_complete_polyvore_audit.json` and `evaluation/bo4_farah_derived_v2_manifest.json`. This is GO for the documented derived FITB pilot, not proof of near-duplicate absence or a validated style/occasion benchmark. Existing five validation demonstrations are not an independent final benchmark; no decisions were selected using test model scores.

The publisher states CC BY 4.0 (https://mariya.fyi/polyvore); the official HF card also lists academic/non-profit access conditions and third-party image copyright (https://huggingface.co/datasets/mvasil/polyvore-outfits). Retain the conditions accepted by your authorized account and use a private academic workspace; do not claim universal clearance of third-party photo rights. No email authorization is imposed by BO4 code. No cloud upload or training was performed during this audit.

## Preferred workflow: explicit cloud downloads and persistent GPU recovery

This section supersedes the older manual dataset-upload workflow for the prepared cloud notebook. Future downloads were authorized only when explicitly initiated in Colab: the 14 audited dataset files at revision `22cc0c748c293a598e1df561a76abe96273cb76a` and the eight official CLIP files at `3d74acf9a28c67741b2f4f2ea7635f0aaf6f0268`. No preparation step has performed those downloads.

Upload ONLY `bo4_farah_colab_package.zip` and `bo4_farah_colab_compatibility.ipynb` to private `MyDrive/DressMe_BO4_Colab`. The package contains allowlisted BO4 Python code, hash/size manifests and aggregate audit evidence; no photos, dataset source records, model weights, environment files, venv or user wardrobe. The notebook verifies the archive SHA256 before unpacking into `/content/bo4_farah_colab_runtime`. The downloaded dataset/model files also remain under that temporary tree, never Drive. Existing image byte hashes, mappings, pixel duplicates and derived exclusions are rechecked before extraction.

In Colab: select T4 GPU; add a read-only/fine-grained `HF_TOKEN` secret granting access to this gated dataset and enable notebook access. Open notebook, run setup. In setup set `DATA_USAGE_CONFIRMED=True` and `RIGHTS_EVIDENCE` to the actual applicable public license/accepted access record, then rerun setup. Do not paste a token in either field. The SDK receives the token explicitly and BO4 never calls login or persists it. Package installation is not automatic: if Colab lacks a required dependency, stop and obtain authorization for that runtime only.

Run stages individually, never Run All: setup; explicitly enable `RUN_DOWNLOADS` in the download cell; run preflight; stop and verify `PREFLIGHT OK` and train/valid/test counts 8749/2900/15118. At this point no CLIP extraction or training has run. When intentionally ready, enable `RUN_EXTRACTION` and run its cell, then the ranking definitions. Later enable `RUN_TRAINING`, which runs the preregistered train grid and validation-only selection. Enable `RUN_VALIDATION` to review the selected model. Only after freezing selection enable `RUN_HELD_OUT_TEST`. Validation inside the training loop is required for epoch/config selection; the explicit validation review is separate. Test labels never select the model.

`RUN_ID=bo4_farah_fitb_v2_run_001` binds data/protocol/code/features/configuration/environment. Keep it unchanged after an interruption. Results are written under `MyDrive/DressMe_BO4_Colab/bo4_farah_runs/<RUN_ID>`. Checkpoints are immutable generations with a latest pointer committed last: model, AdamW optimizer, best model, next epoch/config, validation history, Python/NumPy/Torch/CUDA RNG states. JSON and safetensors only; no pickle. Restarted training replays an incomplete epoch from the last complete checkpoint. Software/GPU/config mismatches fail instead of silently restarting.

After losing a runtime, rerun setup, authorized download, full preflight, feature extraction (reuses a verified finished feature cache) and ranking definitions. Resume training only if held-out test has not started. If final evaluation was interrupted, use the separate frozen-test recovery cell, then finish the held-out cell; further training is forbidden for that run. Completed held-out runs are not reevaluated automatically. A partial feature extraction restarts; only completed, hash-verified embeddings are reused. Do not create new run IDs to tune against test results.

Storage: source downloads total 2222584930 bytes (dataset 1613721350 + CLIP 608863580), plus runtime working margin. Required feature tensor is 132777 x 512 x float32 = 271927296 bytes. Under 700 MB is budgeted for feature indexes, all 20 epoch checkpoint generations, reports, exports and atomic-write margin. A user-declared 2920000000-byte Drive budget is checked before setup and bounded writes. Mounted Drive filesystem capacity is not an account quota API, so actual Google account remaining quota is explicitly unverified. If other Drive files have reduced the stated free space, update/check it before proceeding. BO4 stops rather than deleting any files. No checkpoint pruning, dataset deletion or image backup is automatic.

The existing compatibility ranker and artifact interface are reused. No change to agent, graph, Polyvore Explorer or purchase policy. Notebook generation and synthetic local checkpoint tests do not demonstrate a real Colab GPU run, fashion training or model accuracy.
