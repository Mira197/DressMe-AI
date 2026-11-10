# BO5 : entraînement sur des photos réelles

Dataset utilisé : [Fashionpedia officiel](https://github.com/cvdfoundation/fashionpedia). Lien Kaggle associé : [iMaterialist Fashion 2020](https://www.kaggle.com/c/imaterialist-fashion-2020-fgvc7/data).
Alternative examinée : [DeepFashion2](https://github.com/switchablenorms/DeepFashion2), avec accès officiel par formulaire et archive protégée. Aucun contournement de cet accès.

## Données préparées

1 813 photos réelles, 1 978 crops issus de boîtes humaines, sans image générée ni photo utilisateur utilisée pour entraîner le modèle. Répartition : 1 365 train, 358 validation et 255 test avant sélection des classes suffisamment représentées.

Les catégories de parties de vêtements (col, manche, boucle…) sont exclues des cibles de produits. Les styles sont dérivés des attributs humains explicites ; aucun attribut manquant n’est inventé. Les couleurs ne sont pas annotées dans ce jeu de données.

Le manifeste conserve image, boîte, attributs, URL d’origine, licence, empreintes et split. Les crops de la même photo restent dans le même split. Les photos de validation officielles servent ici de test réservé ; les doublons exacts après normalisation sont éliminés. Cela ne garantit pas une séparation par personne ou vêtement, ni l’absence de vues très similaires.

Licences sélectionnées : CC BY, CC BY-SA, domaine public, Unsplash et Pexels. Les images ND, NC et droits réservés ne sont pas sélectionnées. [Conditions Fashionpedia et licences des images](https://fashionpedia.github.io/home/data_license.html).

## Entraînement effectué

FashionCLIP reste gelé. Des classifieurs supervisés légers (centroïdes/ridge équilibré) sont effectivement ajustés sur les embeddings des nouveaux crops. Les hyperparamètres sont sélectionnés sur la validation ; les métriques ci-dessous sont calculées sur le test réservé.

| Tâche | Classes | Train / validation / test | Exactitude test | FashionCLIP seul | Activation |
|---|---:|---|---:|---:|---|
| coarse_type | 22 | 1244 / 317 / 250 | 62.00% | 50.80% | Vérification uniquement |
| pants_style | 4 | 245 / 75 / 47 | 70.21% | 40.43% | Candidat non activé |
| top_fit | 2 | 199 / 38 / 45 | 80.00% | 40.00% | Candidat non activé |
| dress_length | 3 | 193 / 48 / 38 | 60.53% | 63.16% | Candidat non activé |

Le classifieur de catégories est activé seulement sur les familles et marges admises par la validation. Sur le test, ce sous-ensemble accepte 93/250 crops et obtient 80/93 corrects (86,02%). Il aide à confirmer ou signaler un doute ; il ne remplace pas automatiquement le type détecté. Une contradiction de famille n'est signalée que si le classifieur catalogue indépendant la soutient aussi avec une marge suffisante ; une prédiction isolée du nouveau modèle reste ignorée. Les autres modèles restent enregistrés mais non activés, faute de précision sélective suffisante. Les résultats de coupes ont une couverture partielle des styles.

Ces métriques mesurent la classification de crops humains sur cet échantillon ; elles ne sont pas un score de détection de boîtes (mAP), ni une mesure des couleurs ou de toutes les catégories BO5. Les poids de Grounding DINO et du backbone FashionCLIP ne sont pas réentraînés. Le classifieur catalogue existant est conservé.

## Reproduire

```powershell
python -m pip install -r requirements-bo5-training.txt
python -m scripts.prepare_fashionpedia_training --per-type 32 --per-style 64
python -m scripts.train_fashionpedia_heads
python -m pytest tests -q
python -m scripts.evaluate_bo5_references
```

Préparation téléchargeable et reprise : annotations officielles + extraction ciblée des images dans les archives via requêtes HTTP partielles, vérification CRC, dimensions et licences. Les embeddings sont mis en cache par version de FashionCLIP et empreinte de crop.

Artefacts : `models/bo5/fashionpedia/*.npz`, `training-report.json`, `registry.json`, `evaluation-predictions.json`, `checksums.json` ; données et provenance sous `data/processed/fashionpedia/`.

Validation logicielle : 173 tests passent ; TypeScript et compilation de production passent. Les photos de référence sont vérifiées après activation.
