# BO1 Aya — Fashion Universe : intégration technique locale, phase 1

## Périmètre

Modules autonomes utilisables depuis Python BO1, sans intégration au pipeline
actif. Aucun ancien fichier, agent, outil LangGraph, endpoint, frontend, table
SQLite ou collection Qdrant n'est modifié. Aucun téléchargement ni installation.

Fichiers créés :

- `bo1_aya_clip_runtime.py` : modèle/processeur locaux, paresseux, singleton par
  processus via `get_bo1_clip_runtime()`, chargement et inférence verrouillés.
- `bo1_aya_fashion_universe_contracts.py` : contrats Pydantic V2 stricts,
  prédictions Top-2 et état de révision cohérents.
- `bo1_aya_fashion_universe.py` : classification d'une ou plusieurs images et CLI.
- `bo1_aya_clip_compatibility.py` : comparaison hors ligne avec le snapshot du
  modèle partagé déjà présent dans le cache, sans utiliser son singleton.
- `bo1_aya_test_fashion_universe.py` : 22 cas unitaires synthétiques.
- `bo1_aya_test_fashion_universe_integration.py` : 3 intégrations réelles activables.
- Le présent rapport.

## Modèle et calcul

Export utilisé exclusivement :
`bo1_aya_models/bo1_aya_clip_fashion_universe/bo1_aya_clip_model/`.
Les appels `CLIPModel.from_pretrained` et `CLIPProcessor.from_pretrained` imposent
`local_files_only=True`. L'absence d'un fichier requis provoque une erreur, sans
repli vers le Hub. Les poids safetensors sont explicitement sélectionnés.

Environnement vérifié : Python 3.12.10, Transformers 5.19.0, PyTorch 2.8.0+cpu.
Le modèle a été exporté avec Transformers 5.20.2 ; son chargement et ses
inférences fonctionnent effectivement avec la version locale 5.19.0.

Les 30 descriptions sont lues sans reformulation dans
`bo1_aya_corner_config.json`. Pour chaque corner : normalisation L2 des vecteurs
projetés 512D, deux cosinus image/texte, moyenne arithmétique des deux cosinus.
Ce n'est ni un softmax, ni une probabilité, ni le cosinus d'un prototype moyen.

Le Top-2 est calculé sur les 15 corners. En cas d'égalité, l'ordre du fichier
exporté départage les propositions de façon reproductible. La marge est
`score_top1 - score_top2`. La règle exportée est conservée : une marge
strictement inférieure à `0.025` impose `review_required`. À partir de cette
valeur, l'état reste `predicted_unverified`, jamais `confirmed`.

`requires_human_validation=False` signifie uniquement que la règle de marge ne
déclenche pas d'alerte. Cela n'autorise aucun rangement automatique et ne
remplace pas la confirmation d'ajout du système existant. Cette phase ne fournit
aucun mécanisme d'approbation ni d'enregistrement.

La version de configuration est le SHA-256 des octets du JSON exporté :
`sha256:651fa586a7627c434e5a067c0956f5dd11a0c2ee3c09dc59185a1a4a0c956579`.

## Résultat réel observé

Photographie existante utilisée :
`.cache/bo1_aya_demo/bo1_aya_images/bo1_aya_veste_noire.png`.

| Mesure | Résultat |
|---|---|
| Univers Top-1 | Wardrobe Studio |
| Corner Top-1 | Outerwear Lab |
| Similarité moyenne Top-1 | 0.31137715568382995 |
| Corner Top-2 | Knit & Tops |
| Similarité moyenne Top-2 | 0.2558694444216248 |
| Marge | 0.05550771126220516 |
| Ambigu selon la marge exportée | Non |
| Statut | predicted_unverified |

La CLI a également été exécutée sur cette photographie et produit le même
résultat JSON. Aucune conclusion de précision globale ne peut être tirée d'une
seule image. Les cas chemise, sneaker, parfum, rouge à lèvres, sac et collier
n'ont pas été évalués avec de vraies photographies pendant cette phase.

## Comparaison avec le CLIP actuellement configuré

Snapshot du cache correspondant à l'identifiant partagé
`openai/clip-vit-base-patch32` :
`3d74acf9a28c67741b2f4f2ea7635f0aaf6f0268`.

- Les 398 tenseurs du state_dict sont identiques ; 0 tenseur différent.
- Les réglages de redimensionnement, recadrage, RGB, normalisation et rescaling
  comparés sont identiques.
- Sur la même veste, les pixels prétraités sont exactement identiques.
- Tokenisation identique sur deux descriptions de contrôle.
- Écart maximal entre embeddings image normalisés : `1.043081283569336e-07`.
- Cosinus image : environ `1.0` (borné à [-1, 1] dans le rapport numérique).
- Écart maximal entre embeddings texte : `0.0`.

Cette compatibilité sur les entrées vérifiées n'autorise ni indexation ni
migration. Aucun vecteur stocké n'a été lu ou modifié. Le snapshot du cache ne
prouve pas la révision conservée en mémoire par un autre serveur déjà lancé.

## Tests exécutés

- Tests nouveaux : **22 unitaires + 3 intégrations réelles réussis**.
- Validation regroupée avec les tests existants vision, attributs, fondations
  et expérimentation des prompts : **73 réussis, 0 échoué, 0 ignoré**.
- Aucune alerte dans la validation regroupée après ajout de la troncature
  explicite des entrées texte au comparateur.
- CLI de classification et CLI de comparaison : code de sortie 0.

Les tests synthétiques vérifient le calcul et les contrats, pas la précision
visuelle. Les intégrations vérifient réellement les poids locaux, les vecteurs
512D unitaires, la photographie disponible et la compatibilité du cache.
La suite complète avec stockages et agent n'est pas relancée : aucun composant
existant n'est modifié et cette phase ne doit pas ouvrir ces stockages.

## Utilisation PowerShell, depuis la racine du dépôt

```powershell
& .\ai\bo1_aya\bo1_aya_venv\Scripts\python.exe -B -m ai.bo1_aya.bo1_aya_fashion_universe ".\ai\bo1_aya\.cache\bo1_aya_demo\bo1_aya_images\bo1_aya_veste_noire.png"
```

Passer plusieurs chemins après le nom du module pour plusieurs images. Une erreur
arrête la commande avec un code non nul ; les résultats précédents éventuels
restent affichés. Aucun résultat n'est enregistré automatiquement.

```python
from ai.bo1_aya.bo1_aya_fashion_universe import BO1FashionUniverse

classifier = BO1FashionUniverse()
results = classifier.classify_images(["image1.png", "image2.jpg"])
for result in results:
    print(result.model_dump_json(indent=2))
```

Pour exécuter les intégrations réelles sans réseau :

```powershell
$env:HF_HUB_OFFLINE = "1"
$env:TRANSFORMERS_OFFLINE = "1"
$env:BO1_RUN_FASHION_UNIVERSE_INTEGRATION = "1"
& .\ai\bo1_aya\bo1_aya_venv\Scripts\python.exe -B -m pytest ai/bo1_aya/bo1_aya_test_fashion_universe.py ai/bo1_aya/bo1_aya_test_fashion_universe_integration.py -v -rs -p no:cacheprovider
```

Le runtime est CPU et traite les images séquentiellement côté classificateur
pour borner la mémoire. Les paramètres d'ambiguïté ne sont pas recalibrés.
Intégration aux outils, API, interfaces et stockages : hors périmètre, soumise
à une autorisation ultérieure.
