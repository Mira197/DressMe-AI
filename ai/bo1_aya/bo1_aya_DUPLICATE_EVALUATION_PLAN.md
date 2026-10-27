# BO1 Aya — protocole d'annotation et évaluation Duplicate Radar (phase 4D-A)

## Unité d'évaluation et référence humaine

L'unité est une paire de deux **images différentes**. Les annotateurs voient les images et, si disponible, une identité produit vérifiable ; ils ne voient ni cosinus CLIP ni relation Radar. La référence finale prend une de ces quatre valeurs :

| Référence | Règle d'annotation |
|---|---|
| `same_item` | Deux vues du même vêtement physique ou du même produit identifiable, avec un groupe d'identité commun. Couleur et catégorie communes ne suffisent pas. |
| `similar_but_different` | Produits distincts présentant une ressemblance utile de forme, couleur, motif ou design. |
| `different_item` | Produits distincts sans correspondance d'identité et sans proximité vestimentaire pertinente. |
| `uncertain_label` | Identité ou ressemblance impossible à trancher avec les preuves visuelles disponibles. |

Deux annotations indépendantes sont recommandées ; tout désaccord doit être adjugé avec une note. `identity_group_a/b` sont requis même si les identifiants commerciaux `product_id_a/b` sont inconnus : ils servent au partitionnement et doivent provenir de la collecte ou d'une vérification humaine, jamais du Radar. Pour `same_item`, les groupes doivent être identiques ; pour les deux classes de produits distincts, ils doivent différer. Une référence `uncertain_label` ne sert pas au calcul du F1 trois classes.

Chaque entrée du manifeste JSON (schéma `PairManifest`, version 1) contient : `pair_id`, `image_a/b` relatifs à `--image-root`, `source_a/b`, `rights_a/b`, `rights_evidence_a/b`, `identity_group_a/b`, `product_id_a/b` facultatifs, `category_a/b` humains, `reference_label`, `split` (`calibration` ou `test`), `annotation_note`, éventuellement `annotator_1_label`, `annotator_2_label`, `adjudication_note`, et `synthetic`. Seules les images déclarées `authorized_for_evaluation`, avec preuve renseignée, sont admises pour les données réelles. `synthetic_test` est réservé aux tests ; les deux origines ne peuvent pas être mélangées.

Le second JSON (`ScoreManifest`, version 1) contient une ligne par `pair_id` avec `cosine_similarity` dans [-1, 1], `source` et `candidate`. Ces deux blocs portent les attributs **effectivement fournis au moteur** (catégorie, couleur, style, motif, manches, fermeture) et leur liste `confirmed_fields`. Ils peuvent différer des catégories humaines du manifeste : cela évite d'injecter la vérité terrain dans la prédiction. Un score peut être absent seulement si l'inférence CLIP hors ligne est activée explicitement.

Exemple de structure **synthétique** pour vérifier le contrat, sans prétention de résultat réel :

```json
{
  "schema_version": 1,
  "pairs": [{
    "pair_id": "synthetic_001", "image_a": "bo1_aya_a.png", "image_b": "bo1_aya_b.png",
    "source_a": "generated-test", "source_b": "generated-test",
    "rights_a": "synthetic_test", "rights_b": "synthetic_test",
    "rights_evidence_a": "generated in unit test", "rights_evidence_b": "generated in unit test",
    "identity_group_a": "test-item-1", "identity_group_b": "test-item-1",
    "category_a": "jacket", "category_b": "jacket", "reference_label": "same_item",
    "split": "calibration", "annotation_note": "synthetic schema example", "synthetic": true
  }]
}
```

## Constitution du pilote

Objectif de départ : 60 à 120 paires réelles **si** des images, des groupes d'identité et leurs droits d'évaluation sont fournis. Chercher plusieurs vues d'une même pièce, des produits proches mais distincts de même catégorie, des catégories différentes, des cas faciles et difficiles. Équilibrer les classes autant que la collecte le permet et conserver les effectifs réels par classe. Les images déjà présentes dans le cache de classification BO1 ne prouvent pas à elles seules l'identité des produits ou les droits requis ; le pilote réel est donc en attente.

Former d'abord les groupes d'identité produit, puis attribuer tous les clichés d'un groupe à **une seule** partition. Les deux images d'une paire doivent appartenir à la même partition. La validation refuse les doublons A-B/B-A, les images réutilisées ou les groupes d'identité croisant `calibration` et `test`, les chemins sortant de `image_root`, les fichiers absents/corrompus et les droits non vérifiés. Un identifiant produit réutilisé dans plusieurs groupes est aussi refusé. Les paires partageant une image ou un produit ne sont pas des observations indépendantes ; les métriques et intervalles devront en tenir compte.

## Mapping et métriques fixés avant calcul

| Relation Radar | Prédiction expérimentale trois classes |
|---|---|
| `probable_duplicate` | `same_item` |
| `very_similar` | `similar_but_different` |
| `distinct` | `different_item` |
| `uncertain` | abstention explicite |

Ce mapping mesure la capacité de **cette** interprétation du Radar ; il ne transforme pas le score en probabilité ou preuve d'identité. La matrice de confusion comporte trois lignes de référence et **quatre colonnes** de prédiction, dont `abstain`. Le F1 macro des trois classes est calculé sur toutes les paires à référence déterminée : une abstention compte dans le dénominateur du rappel de sa classe. La couverture est rapportée sur toutes les paires et séparément sur les paires à référence déterminée. Pour la tâche binaire `same_item` contre les autres, seule `probable_duplicate` est positive ; toutes les autres décisions, y compris l'abstention, sont négatives. Les faux positifs et négatifs sont comptés explicitement.

Le rapport fournit les effectifs, la distribution min/médiane/moyenne/max des cosinus par référence et une précision descriptive par paire de catégories humaines. Les références `uncertain_label` sont dénombrées mais exclues des métriques supervisées. Les erreurs individuelles sont exportées avec `pair_id`, référence, relation, score et raisons du moteur. Un protocole de recherche top-k devra fournir une galerie définie, des requêtes non indexées et des positifs connus pour mesurer le rappel de Qdrant ; ce script **n'est qu'une évaluation de paires déjà fournies**. Aucun chiffre de rappel top-k ne doit en être déduit.

Avec assez de produits indépendants, calculer des intervalles d'incertitude par bootstrap **au niveau des groupes produit**, pas en rééchantillonnant naïvement les paires. Le jeu `test` doit être gelé avant calibration. Les seuils candidats se cherchent uniquement sur `calibration`, en rapportant la couverture et le coût des faux positifs ; une seule photo ou les quatre observations manuelles ne justifient aucun réglage.

## Infrastructure hors ligne et expériences séparées

`bo1_aya_duplicate_eval.py` valide le manifeste et les scores, construit des contrats BO1 en mémoire, appelle la classe `BO1DuplicateRadar` existante, puis écrit seulement `bo1_aya_duplicate_eval_metrics.json` et `bo1_aya_duplicate_eval_pairs.csv` dans un dossier BO1 explicite. Le chemin par défaut ne charge pas CLIP, SQLite ou Qdrant. Le rapport marque les tests synthétiques `synthetic_test` ; il ne les présente pas comme une mesure scientifique.

`bo1_aya_duplicate_eval_strategies.py` propose uniquement hors application :

| Variante | Décision expérimentale à comparer |
|---|---|
| `baseline` | Relation actuelle inchangée. |
| `confirmed_category_gate` | Abstention en conflit confirmé de catégorie ; la baseline le fait déjà, donc équivalence attendue pour ce cas. |
| `structured_evidence` | Pour conserver `probable_duplicate`, exiger catégorie confirmée et deux concordances confirmées parmi couleur, motif, manches, fermeture. |
| `strict_abstention` | Même principe mais trois concordances confirmées. |

`separate_signals()` expose indépendamment « voisin visuel au seuil actuel » et « candidat plausible au sens de la relation actuelle ». Ces variantes n'ont aucune preuve d'amélioration tant qu'elles ne sont pas comparées sur des paires réelles indépendantes. Le module ne change pas le service, l'API ou les seuils actifs.

### Reproduction

Depuis la racine du dépôt, avec l'interpréteur BO1 :

```powershell
.\ai\bo1_aya\bo1_aya_venv\Scripts\python.exe -m ai.bo1_aya.bo1_aya_duplicate_eval --manifest ai\bo1_aya\bo1_aya_manifest.json --image-root ai\bo1_aya\bo1_aya_eval_images --validate-only
.\ai\bo1_aya\bo1_aya_venv\Scripts\python.exe -m ai.bo1_aya.bo1_aya_duplicate_eval --manifest ai\bo1_aya\bo1_aya_manifest.json --image-root ai\bo1_aya\bo1_aya_eval_images --scores ai\bo1_aya\bo1_aya_scores.json --output-dir ai\bo1_aya\bo1_aya_eval_output --strategy baseline
```

Ces chemins d'entrée sont des emplacements à renseigner après collecte ; aucun manifeste réel n'est prétendu disponible aujourd'hui. L'inférence CLIP réelle est **optionnelle** : ajouter `--infer-clip --accept-compute --max-pairs N` à la deuxième commande avec `1 <= N <= 120`. Le script force le mode Hugging Face hors ligne, vérifie les poids dans le cache local et refuse de dépasser `N` paires. L'opération peut être longue sur CPU ; elle n'a pas été déclenchée pendant cette phase. Les résultats d'inférence remplacent les scores du fichier d'entrée pour cette exécution, sans modifier les données sources.

## Critères pour la phase 4D-B

1. Obtenir des images et droits vérifiés, des groupes d'identité, deux annotations indépendantes si possible et des désaccords adjugés ; documenter les effectifs et la dépendance entre paires.
2. Geler les groupes `test`, exécuter la baseline sur `calibration`, puis comparer les variantes et les seuils candidats sur `calibration` seulement, avec matrices, précision/rappel/F1, couverture et erreurs par catégorie.
3. Évaluer une seule fois les choix retenus sur `test` gelé, puis mesurer séparément le rappel top-k dans une galerie définie. Fournir des intervalles par groupes si les effectifs le permettent.
4. Examiner les faux positifs `same_item`, la robustesse aux fonds/cadrages et le coût/latence. Toute activation dans le moteur actif demanderait une validation explicite ultérieure.
