# BO4 Farah — taxonomie initiale de préparation

Version : `bo4_farah_taxonomy_v1`. Taxonomie proposée pour organiser les données,
pas une norme commune DressMe déjà adoptée ni une méthode de compatibilité validée.
Les données sources et conventions communes restent intactes.

## Catégories normalisées

| Valeur | Périmètre proposé | Ambiguïtés à annoter |
| --- | --- | --- |
| `tops` | Articles du haut portés comme éléments principaux : chemises, t-shirts, blouses, etc. | Un cardigan ou sweat peut constituer une couche externe ; conserver rôle et catégorie source. |
| `bottoms` | Articles du bas : pantalons, jupes, shorts, etc. | Une jupe et un pantalon ne sont pas des substituts automatiques. |
| `dresses` | Robes couvrant haut et bas dans une pièce principale. | Combinaisons, ensembles coordonnés ou tuniques : ne pas les convertir automatiquement en robes. |
| `outerwear` | Couches externes : manteaux, vestes et articles de protection extérieure. | Blazer intérieur, vêtements de pluie, superposition et cardigans demandent un contexte. |
| `footwear` | Chaussures, bottes, sandales et autres articles destinés au chaussant. | Chaussures de sport et chaussures formelles sont rarement interchangeables dans tous les contextes. |
| `bags` | Sacs destinés au transport/usage vestimentaire. | Valises et produits non vestimentaires peuvent rester hors périmètre. |
| `accessories` | Autres accessoires vestimentaires : ceintures, bijoux, couvre-chefs, etc. | Les rôles diffèrent fortement ; ne pas assimiler tous les accessoires entre eux. |
| `unknown` | Catégorie absente, ambiguë, non couverte ou mapping non validé. | Ce statut exprime une inconnue, jamais un label d'incompatibilité ou une catégorie comparable. |

Ces catégories larges constituent un premier inventaire. La granularité exacte
des sous-types, rôles de tenue et usages doit être validée au pilote d'annotation.
Conserver les détails attestés dans `metadata`, avec provenance ; ne pas les
extraire d'une image sans méthode évaluée.

## Correspondances avec les sources

`original_category` conserve la valeur ou le libellé source effectivement lu.
`category` ne prend une valeur BO4 qu'après validation d'une correspondance.
Si les métadonnées manquent, conserver `original_category=None` et
`category="unknown"`. Aucun identifiant numérique DeepFashion/Polyvore n'est
mappé dans cette étape, puisque leurs fichiers réels n'ont pas été inspectés.

Une future table de correspondance devra contenir source et version, valeur
source, destination BO4, justification, responsable et version du mapping.
Exemples **hypothétiques de raisonnement**, pas mappings livrés : un libellé source
attestant une chemise pourrait relever de `tops` ; un libellé attestant une
chaussure de `footwear`. Vérifier la documentation et des exemples avant d'activer
ces règles. Une catégorie source générique « vêtements » reste inconnue.

Pour DeepFashion In-shop, inspecter les annotations réelles de types/identités ;
pour Polyvore Outfits, inspecter les catégories et les exclusions d'objets de
décoration. Ne pas réutiliser la table d'une autre variante sans vérifier son
espace d'identifiants. Le champ `style` de DeepFashion2 n'est pas nécessairement
un style vestimentaire général : respecter l'étude existante.

## Comparabilité pour la redondance

La comparaison initiale se limite aux familles **connues identiques**, puis à
des sous-types/rôles suffisamment proches si leurs annotations sont disponibles.
Partager `tops` ou `accessories` signifie seulement « candidats à examiner » ;
cela ne prouve ni identité ni substituabilité. La décision `near_duplicate` relève
du protocole d'annotation, pas de la taxonomie ou du cosinus seul.

Le scorer existant compare les chaînes de catégorie exactement égales et ne
connaît pas ce contrat de dataset. Aucun changement de scorer n'est effectué.
Un futur adaptateur devra transmettre une catégorie fine validée ou s'abstenir
si la granularité est insuffisante. **Ne jamais transmettre `unknown` comme
catégorie comparable** : convertir ce statut en `None` à la frontière du scorer.
L'adaptateur n'est pas implémenté ici. Documenter séparément la couverture du
filtre et les catégories exclues.

## Relations complémentaires possibles

`tops`–`bottoms`, `dresses`–`footwear`, vêtements–`outerwear` et tenues–`bags`/
`accessories` sont des relations **possibles** de composition. Elles ne sont pas
des labels positifs automatiques. Occasion, coupe, saison, couleurs, superposition
et préférences déclarées peuvent modifier le jugement. Une tenue ne requiert
pas toutes les familles et peut utiliser plusieurs articles d'une même famille.

Deux hauts semblables peuvent être redondants ; un haut et un pantalon peuvent
être complémentaires sans être visuellement similaires. Inversement, une paire
de catégories distinctes peut être incompatible dans un contexte donné.

## Intégration avec DressMe et contexte local

Le namespace BO4 et les valeurs source sont conservés pour permettre une future
traduction vers les conventions communes, après concertation avec les autres BO.
Ne pas considérer ces chaînes comme des valeurs imposées au backend, à la vision
ou aux schémas des autres étudiants. L'adaptation restera dans BO4 et sera
versionnée, sans renommage des valeurs des partenaires.

Les articles ou usages locaux tunisiens non couverts restent `unknown` avec leur
description attestée. Une extension demandera des exemples autorisés et une
validation de vocabulaire, sans inférer une identité culturelle ou une préférence
religieuse depuis une image. Les tests de taxonomie ne constituent pas une
validation de représentativité.
