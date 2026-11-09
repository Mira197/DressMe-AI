# Datasets pour DressMe — recherche et tests du 10 octobre 2026

## Choix proposés

| Dataset et source | Données utiles | Place dans DressMe | Décision |
|---|---|---|---|
| [Fashion Product Images Small — Kaggle](https://www.kaggle.com/datasets/paramaggarwal/fashion-product-images-small), [copie Hugging Face utilisée](https://huggingface.co/datasets/ashraq/fashion-product-images-small) | 44 072 produits : photo, identifiant, catégorie, couleur, saison, usage, titre | BO1 : catégoriser les pièces ; BO2 : recherche de produits ; BO6 : photos pour scorer les combinaisons | Priorité pour le prototype ; petit échantillon réellement testé |
| [Fashionpedia — Hugging Face](https://huggingface.co/datasets/detection-datasets/fashionpedia), [auteurs](https://fashionpedia.github.io/home/Fashionpedia_download.html) | Photos de vêtements portés, catégories et boîtes annotées ; 45 623 images train et 1 158 val dans cette copie | BO1 : détecter/recadrer les vêtements dans une photo ; évaluer les difficultés avant BO6 | Recadrages du split val réellement testés avec CLIP |
| [Polyvore Outfits — Hugging Face](https://huggingface.co/datasets/owj0421/polyvore-outfits), [travail original](https://github.com/mvasil/fashion-compatibility) | Ensembles compatibles/incompatibles et questions de pièce manquante ; configurations disjoint et nondisjoint | BO2 et BO6 : apprendre ou évaluer la compatibilité entre vêtements | Étape suivante ; non testé ici, ne pas confondre similarité CLIP et compatibilité |

Les conditions de la copie Fashionpedia indiquent CC BY 4.0. La carte Hugging Face Fashion Product Images ne précise pas de licence : vérifier les conditions du dataset original avant redistribution. Polyvore annonce `license: other` et renvoie aux conditions originales. Les photos téléchargées restent dans `.cache`, ignoré par Git ; les rapports conservent les identifiants, la révision et les empreintes des images. Les planches de résultats sont des extraits attribués à ces sources, à vérifier avant publication extérieure.

## Expériences exécutées avec le modèle existant

Modèle : `openai/clip-vit-base-patch32`, CPU, embeddings normalisés de 512 dimensions. Aucun fine-tuning. Huit descriptions de catégories en anglais sont fixées avant le calcul. La catégorie prédite maximise la similarité cosinus image/texte. Les labels de référence viennent du dataset et ne sont pas produits par un LLM.

| Jeu évalué | Échantillon | Bonne catégorie en premier | Bonne catégorie parmi les trois | Macro F1 |
|---|---:|---:|---:|---:|
| Fashion Product Images | 58 produits / 8 catégories | **93,10 % (54/58)** | **100 % (58/58)** | 0,9048 |
| Fashionpedia val | 64 recadrages / 8 catégories, issus de 59 photos | **56,25 % (36/64)** | **76,56 % (49/64)** | 0,5414 |

Échantillonnage reproductible, seed 42 : 800 lignes de produits et 400 lignes de validation Fashionpedia inspectées dans plusieurs blocs espacés. Jusqu'à huit exemples par catégorie ; seulement deux jupes disponibles dans les blocs produits. Fashionpedia a huit exemples pour chaque catégorie. Les deux jeux ont des catégories partiellement différentes : ces taux ne forment pas une comparaison contrôlée de domaines.

La recherche texte → image utilise les 58 titres anglais d'origine et une galerie des 58 produits : **Recall@1 = 51,72 %, Recall@5 = 93,10 %, MRR = 0,6948**. Seul l'identifiant exact est compté comme succès ; une pièce très similaire compte comme erreur. Les performances dépendent de cette petite galerie.

Rapports complets :

- [Produits](../artifacts/dataset_products_evaluation.json) : scores, prédictions, matrice de confusion, métriques par classe et recherche texte/image.
- [Fashionpedia](../artifacts/dataset_fashionpedia_evaluation.json) : boîtes, classes, provenance et erreurs par recadrage.
- [Planche produits](../artifacts/dataset_products_evaluation.jpg) et [planche Fashionpedia](../artifacts/dataset_fashionpedia_evaluation.jpg) : un exemple par catégorie, choisi sans filtrer les erreurs.

## Ce que les erreurs montrent

Sur les produits, une chemise est confondue avec un T-shirt, un haut jaune avec une robe, un jean lavande avec un pantalon et une jupe accompagnée d'un legging avec un pantalon. Le prompt jeans contient « blue denim jeans » : cette description trop restrictive peut contribuer à l'erreur du jean coloré. Ne pas ajuster les prompts puis présenter les mêmes exemples comme un test indépendant.

Sur Fashionpedia, la classe « top, t-shirt, sweatshirt » obtient 0/8 en premier choix. Les boîtes peuvent inclure une autre pièce ou une superposition. Un recadrage rectangulaire annoté n'isole pas le vêtement aussi bien qu'une segmentation. Ces résultats ne mesurent pas un détecteur : les boîtes exactes du dataset ont été fournies au test.

Le petit échantillon, les catégories choisies, la faible résolution des produits et les recadrages corrélés limitent les conclusions. Il ne s'agit pas d'un benchmark complet ni d'une mesure de satisfaction, de compatibilité des tenues ou d'adaptation météo.

## Test du BO6 avec ces photos

`scripts/test_dataset_planner.py` injecte huit produits du dataset via les interfaces garde-robe/tenues existantes, calcule CLIP sur leurs vraies photos, puis exerce événement, semaine et valise. Il contrôle aussi une limite de valise impossible et l'exclusion des chaussures. **Les cinq scénarios ont réussi.** Le rapport est [dataset_planner_test.json](../artifacts/dataset_planner_test.json).

Les treize combinaisons, les occasions autorisées et les plages de température de ce test sont des fixtures définies manuellement. Elles ne sont pas des annotations de compatibilité ou de météo fournies par le dataset. Ce test concerne les fonctions Python et CLIP, sans nouvelle exécution n8n/LLM.

**Mise à jour du 11 octobre :** un catalogue distinct de huit produits et dix combinaisons est maintenant sélectionnable dans l'application. Il conserve le catalogue original et utilise des snapshots pour les nouveaux plans. Le jeu de treize combinaisons du test ci-dessus reste séparé. Voir le chapitre 15 du [guide](GUIDE-LECTURE-ET-TESTS.md).

## Reproduire

Depuis la racine avec les dépendances et modèles déjà installés :

```powershell
.venv\Scripts\python.exe -m scripts.evaluate_public_datasets --source products --per-class 8
.venv\Scripts\python.exe -m scripts.evaluate_public_datasets --source fashionpedia --per-class 8
.venv\Scripts\python.exe -m scripts.test_dataset_planner
```

Pour recalculer sans télécharger : ajouter `--cached-only` aux deux premières commandes. Aucun compte Kaggle/Hugging Face ni nouveau package n'est nécessaire pour ces échantillons publics. Les données sont lues par les API publiques ; aucun script de dataset distant n'est exécuté.

## Priorité jusqu'au suivi

1. Choisir ensemble 20 à 40 vrais produits et vérifier les photos/labels avant de les intégrer à la garde-robe de démo.
2. Annoter séparément les occasions, les contraintes météo et des tenues acceptables. `season` et `usage` sont des indices ; ils ne prouvent pas une plage thermique ni l'adaptation à un événement précis.
3. Conserver CLIP comme contribution visuelle de 15 %, avec les filtres et CP-SAT pour les contraintes.
4. Pour l'évaluation suivante, utiliser des images non vues lors du choix des prompts et des scènes prises par le groupe. Pour apprendre la compatibilité, préparer ensuite un split Polyvore disjoint et une baseline dédiée, éventuellement sur Colab gratuit.
