# Exemples BO6 avec photos de produits — 13 octobre

Le catalogue « Photos de produits annotées » passe de 8 à **24 vêtements** et
de 10 à **35 combinaisons de démonstration**. Il devient le choix initial pour
un nouveau formulaire. Les nouveaux exemples utilisent tous ce catalogue.

Les photos proviennent de Fashion Product Images Small, Hugging Face
`ashraq/fashion-product-images-small`. Les nouvelles pièces sont choisies parmi
une sélection limitée de lignes publiques, puis inspectées visuellement. Les
images originales sont conservées : pas de génération d'images, de détourage
automatique ni d'entraînement d'un reconnaisseur BO1. Certains vêtements sont
portés sur mannequin ; les photos sont de petite résolution, sans collage.
Les chaussures et sacs sont photographiés seuls. L'affichage utilise `contain`
pour montrer la photo entière au lieu de couper les pièces.

Les 24 pièces incluent 7 hauts, 7 bas, 4 robes, 3 sacs, 2 paires de baskets et
1 veste. Les styles, occasions et plages thermiques des 35 combinaisons sont
des fixtures définies pour BO6 ; leur validation humaine reste nécessaire.
La veste violette n'est pas certifiée imperméable ni coupe-vent.

## Plans à ouvrir

| Nom | Situation | Paramètres |
|---|---|---|
| Présentation à Paris — style classique | Travail, 14 octobre | 20 °C, styles classique/minimaliste, haut jaune exclu |
| Dîner d’anniversaire — Tunis | Dîner, 15 octobre | 25 °C, style romantique |
| Semaine active — campus et bureau | Cours, bureau, sortie, 14–16 octobre | 19, 22 et 25 °C, styles décontracté/classique/minimaliste |
| Week-end à Lyon — valise Plan B | Voyage, 17–19 octobre | Principal 22 °C ; simulations 14 °C et 20 °C ; limite 6 pièces |

Toutes les activités de ces exemples sont intérieures. La météo est manuelle,
et les alternatives Plan B sont des simulations. Les résultats et durées
réels sont conservés dans `artifacts/exemples-varies-14-octobre/verification.json`.
Seul son statut final `passed` atteste les quatre vérifications strictes IA.

Contrôle réel terminé le 13 octobre : les quatre exemples ont réussi sans
secours ni réponse invalide des agents. Durées de ces essais : présentation
247,407 s ; dîner 191,284 s ; semaine 239,924 s ; voyage 318,493 s. La semaine
obtient trois bases distinctes et aucune répétition. Pour ce nouveau voyage,
la comparaison principale utilise **2 pièces** couvrant 6 couples sur 9, et
la valise commune **4 pièces** couvrant les 9 couples. Les deux optima sont
prouvés pour ces candidats ; la valise commune n'est pas nécessairement la
valise principale augmentée, car le solveur peut remplacer des pièces.

Les exemples précédents à photos produits ont également reçu des noms
distincts : « Cours à Tunis — tenue décontractée », « Ma semaine — cours,
bureau et dîner », « Voyage léger — trois jours, trois pièces ».
Les anciennes illustrations restent dans « Voir les anciens exemples ».
Elles ne sont pas remplacées rétroactivement dans les résultats : les scores
CLIP et les preuves doivent correspondre aux images utilisées lors du calcul.

## Renommer et reproduire

Ouvrir un plan terminé, cliquer **Renommer ce plan**, saisir un nom et cliquer
**Enregistrer le nom**. Le nom est sauvegardé, visible dans l'historique,
sur la fiche imprimable et dans l'export. Demande, catalogue, résultat et traces
du calcul ne sont pas modifiés. L'API est `PUT /api/planner/jobs/{id}/name`
avec `{"name":"Mon nom"}` ; nom non vide, 100 caractères maximum.

Avec les services démarrés, pour créer une nouvelle série (plusieurs minutes
par plan ; ne pas relancer juste avant le passage) :

```powershell
.\.venv\Scripts\python.exe -m scripts.prepare_professor_demo --date 2026-10-14 --varied --output-dir artifacts/exemples-varies-repetition
```

Pour reconstruire les données après préparation du premier échantillon public :

```powershell
.\.venv\Scripts\python.exe -m scripts.discover_demo_products
.\.venv\Scripts\python.exe -m scripts.prepare_product_catalog
```

La première commande télécharge une sélection limitée depuis les API publiques,
sans script de dataset distant. La seconde vérifie les données choisies présentes
dans les manifests. Garder le cache et les empreintes pour les anciens plans.
Les conditions de redistribution des photos restent à vérifier avant publication.

Validation du code : 128 tests Python réussis, dont sauvegarde du nom sans
réécriture des faits, validation des noms et échappement du titre imprimable.
Les vérifications de modèles réels sont consignées séparément dans le rapport.
