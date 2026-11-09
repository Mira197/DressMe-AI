# BO4 Farah — inspection réelle du Parquet de validation

Inspection locale du 13 octobre 2026. Aucun téléchargement, entraînement,
chargement CLIP, accès réseau depuis l'inspecteur, pickle ou Qdrant. Les données
sources ne sont pas modifiées ; seules des statistiques agrégées ont été sorties.

## Source, schéma et contenu vérifiés

Fichier : `data/bo4_farah_polyvore/bo4_farah_validation.parquet`.
Taille : **138 855 820 octets**, 1 row group, **14 657 lignes**.
SHA256 avant/après inspection :
`5fdd4413b9fc0fc42d21e2215bdb04a97301b4fc1852b32c155cdeadd98ac331`.

| Colonne réellement observée | Type Arrow |
| --- | --- |
| `item_id` | `string` |
| `image` | `struct<bytes: binary, path: string>` |

Il n'y a pas de colonne `set_id`, catégorie ou label dans ce fichier.
**14 657 images JPEG** ont été vérifiées puis décodées localement avec Pillow,
sans erreur ni bytes absents. Tous les IDs sont non vides et uniques ; zéro
occurrence d'ID dupliqué. Le champ `path` n'est jamais ouvert : seuls les bytes
embarqués sont décodés, sans résolution externe ou chemin supposé.

Cette inspection atteste les données présentes, pas une révision éditoriale
officielle ou une autorisation universelle : la provenance/revision source et
les termes de réutilisation Polyvore restent à clarifier.

## Jointures effectivement mesurées

| Comparaison locale | Résultat |
| --- | --- |
| `bo4_farah_valid.json` | 3 000 tenues, 14 657 IDs d'articles distincts. |
| IDs validation présents dans Parquet | 14 657 ; zéro manquant. |
| IDs Parquet hors JSON validation | Zéro. |
| `bo4_farah_fill_in_blank_valid.json` | 3 000 questions et 24 288 occurrences de références question/options. |
| Résolution tenue–index→item ID→Parquet | 24 288 références résolues ; zéro introuvable. |
| Jointure métadonnées par item ID | 14 657 entrées trouvées ; zéro manquante. |

La relation observée est une ligne/image embarquée par clé catalogue, jointe à
plusieurs occurrences possibles dans les tenues. Elle ne prouve pas que des IDs
différents sont des quasi-doublons ni qu'un item ID est un SKU physique attesté.
Les catégories et labels doivent être lus depuis les fichiers historiques,
pas inventés à partir d'une colonne absente. Les 9 ambiguïtés FITB de validation
déjà constatées restent valables : une jointure résolue ne rend pas tous les
distracteurs incompatibles ni les choix uniques au niveau article.

## Micro-échantillon réel créé

Dossier nouveau : `data/bo4_farah_polyvore_sample/`.
Dix JPEG sélectionnés par ordre de lignes, parmi les premiers IDs uniques avec
image décodable. Noms : `bo4_farah_image_00.jpg` à `bo4_farah_image_09.jpg`.
Les bytes originaux sont conservés, sans redimensionnement ni réencodage.

Index : `bo4_farah_sample_index.json`. Il conserve localement :

- item_id source, sans publication d'identifiant individuel dans ce rapport ;
- numéro de ligne Parquet **zero-based** ;
- nom local et SHA256 des bytes image ;
- format de l'image, chemin relatif et SHA256 du Parquet source ;
- règle de sélection et finalité : démonstration d'entrée/sortie uniquement.

Ce prélèvement jusqu'à dix exemples est un choix technique autorisé par la tâche,
pas un effectif optimal ou représentatif. Il ne constitue pas un dataset
d'entraînement, une tenue complète ou un benchmark FITB complet. Pour un futur
pilote de compatibilité, sélectionner explicitement des tenues/questions et tous
leurs articles/options, dans une opération distincte autorisée et traçable.

## Outil et tests

`data/bo4_farah_polyvore_parquet_inspector.py` expose :

- `inspect_parquet(path)` : schéma, effectifs, décodage par batches, jointures et
  intégrité ; retour agrégé, aucun ID ni byte brut dans le diagnostic.
- `extract_micro_sample(path, output, limit=10)` : uniquement si item IDs et bytes
  décodables existent ; borne stricte de 1 à 10, dossier BO4 nouveau préfixé,
  interdiction d'écrasement, index local et nettoyage de sa création en cas d'erreur.

PyArrow et Pillow étaient déjà installés dans l'environnement ; aucune dépendance
globale n'est changée. L'inspection est spécifique aux colonnes réellement
observées `item_id`/`image` ; aucun loader d'autres Parquet n'est prétendu.
Les fichiers historiques restent en lecture seule et leurs contenus complets
ne sont pas affichés. Les fichiers Parquet ou chemins hors BO4 sont refusés.

`tests/bo4_farah_test_parquet_inspection.py` utilise seulement de minuscules
Parquet et images synthétiques, temporaires sous BO4, avec nettoyage. Il couvre
absent/invalide, absence d'images, bytes invalides/path non suivi, structure,
extraction conditionnelle, borne, anti-écrasement, index et hashes, jointures,
absence de réseau et imports CLIP/Qdrant. Les 228 tests précédents restent inchangés.
Résultat de la suite : **239 tests réussis** (11 nouveaux tests).

Commande sans cache/bytecode hors BO4 :

```powershell
python -B -m pytest -p no:cacheprovider -o "python_files=bo4_farah_test_*.py" ai/agents/bo4_farah_smart_shopping/tests/ -q
```

## GO / NO-GO et prochaines limites

**GO pour une première démonstration visuelle locale d'entrée/sortie** : de vraies
images liées aux clés locales sont maintenant disponibles et décodables. Une
future extraction de features avec un modèle déjà présent peut être envisagée
après fixation du protocole, sans téléchargement implicite. Aucune expérience
ML n'est exécutée à cette étape.

**NO-GO pour entraînement ou métrique scientifique de compatibilité** : cet apport
concerne validation uniquement ; les images train/test ne sont pas inspectées,
les chevauchements d'articles persistent, les ambiguïtés FITB demeurent et la
contradiction test documentée n'est pas résolue. La validité des images ne valide
ni les labels ni l'indépendance des splits.

**NO-GO pour une mesure d'identité multi-vues ou de quasi-doublons à partir de ce
Parquet seul** : une ligne par ID ne fournit pas plusieurs vues attestées ni
annotations de substituabilité. Ne pas produire une accuracy de retrieval en
comparant une image à elle-même dans la gallery.

Les usages de ce micro-échantillon ne doivent pas calibrer un modèle puis être
présentés comme son test indépendant. Conserver provenance, droits, hashes et
limites de couverture ; réserver LookBench à son évaluation distincte, ABO au
complément chaussures, et la préparation de paires BO4 à une annotation future.
