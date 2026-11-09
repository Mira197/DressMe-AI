# Vêtements et occasions — 14 octobre

Le catalogue BO6 contient **34 pièces et 53 combinaisons** : les 24 pièces
précédentes, 6 photos supplémentaires de produits et 4 illustrations générées.
Les autres BO/DSO ne sont pas développés ici ; les combinaisons restent des
fixtures BO6 en attendant les fournisseurs réels.

## Nouveautés

- Jebba ivoire, jebba féminine bleu canard, balgha et chéchia rouge.
- Sandales noires et dorées, ballerines marron, sandales grises, pull gris,
  legging beige et short de sport noir.
- Occasions : Aïd/visite familiale, soirée de Ramadan/iftar, mariage invité,
  henna, remise de diplôme, sport et balade en bord de mer.
- Préférences supplémentaires : traditionnel tunisien, élégant et sportif.

Ces propositions ne sont pas des normes culturelles ou religieuses. L'utilisateur
choisit ses occasions, préférences et exclusions. Tailles et adéquation thermique
restent à valider. Une balade en bord de mer n'est pas une tenue de baignade ;
aucune nouvelle protection contre pluie/vent n'est certifiée.

Les cérémonies mariage et henna exigent `formal_appropriate`, comme `formal`.
Les combinaisons de démonstration correspondantes utilisent la balgha ou les
sandales de cérémonie annotées, et non les baskets. Les autres occasions
peuvent aussi utiliser des vêtements contemporains. Le moteur et les contrats
de réception acceptent les 13 occasions ; les anciens identifiants restent valides.

## Images : origine affichée

Les six nouvelles photos viennent de `ashraq/fashion-product-images-small`.
Elles ont été inspectées ; un modèle de sandale enfant et une photo redondante
ont été écartés. Le téléchargement Wikimedia des photos traditionnelles a échoué
avec HTTP 403 : aucune photo Wikimedia n'est présentée comme téléchargée.

Les quatre visuels tunisiens ont été créés avec l'outil intégré **imagegen**.
Ce sont des illustrations inspirées de vêtements tunisiens, pas des photos de
pièces réelles ni une reconstitution patrimoniale certifiée. Chaque nom porte
« illustration IA » ; cette origine reste dans le catalogue, l'impression et
les exports. CLIP compare les images fournies, y compris ces illustrations ;
ses scores ne sont pas une évaluation sur de vraies photos tunisiennes.

Fichiers sauvegardés dans le projet, originaux conservés sans recadrage :

- [Jebba ivoire](../data/assets/traditional/990001.png).
- [Jebba féminine](../data/assets/traditional/990003.png).
- [Balgha](../data/assets/traditional/990004.png).
- [Chéchia](../data/assets/traditional/990005.png).
- [Prompts exacts](../data/assets/traditional/prompts.json), un appel intégré
  distinct par image, fond blanc, vêtement seul, sans personne ni collage.

## Exemple dans l'historique

« Fêtes tunisiennes — exemples à dates fictives » regroupe une visite d'Aïd,
une soirée de henna et un mariage, à Tunis, Sousse et Sfax. Les dates du 15 au
17 octobre sont fictives pour la démonstration ; elles ne désignent pas les
dates réelles de l'Aïd ou du Ramadan. Toutes les activités sont intérieures,
avec météo manuelle 22 °C, pluie 0 %, vent 8 km/h.

Les vérifications avec modèles réels figurent dans
`artifacts/exemple-tunisien/verification.json`. Son statut `passed` atteste
uniquement cet essai ; ne pas confondre avec les tests de logique métier.

Essai terminé avec succès : **425,116 secondes**, n8n, les deux agents v2
sans secours ni réponse invalide, passages RAG retrouvés et scores CLIP présents.
Trois bases distinctes, aucune répétition. Résultat relu depuis l'API et fiche
imprimable vérifiée avec les mentions « illustration IA ». Identifiant :
`dc3b909b-543e-4930-bd36-9cabbef7995a`. L'aperçu réel est conservé dans
`artifacts/exemple-tunisien/tenues-tunisiennes.png`.

Reproduction, services démarrés :

```powershell
.\.venv\Scripts\python.exe -m scripts.prepare_cultural_assets
.\.venv\Scripts\python.exe -m scripts.prepare_product_catalog
.\.venv\Scripts\python.exe -m scripts.prepare_tunisian_example
```

La dernière commande crée un nouveau plan et remplace le rapport du même nom.
Les 4 PNG et les prompts sont versionnables ; conserver aussi le cache des vraies
photos pour les anciens snapshots. Les résultats anciens ne sont pas réécrits.

Validation du code : **137 tests Python réussis**, TypeScript et build réussis.
Les nouveaux tests couvrent les sept occasions, les tenues complètes, l'origine
IA et le vrai type PNG, ainsi que le filtre de cérémonie.
