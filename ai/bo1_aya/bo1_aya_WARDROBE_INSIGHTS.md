# BO1 Aya — Wardrobe DNA et X-Ray, phase 5A

L'endpoint de développement `GET /api/bo1-aya/wardrobe/insights` est **en lecture seule**. Il réutilise le principal fixé côté serveur, le repository SQLite BO1 et sa règle `user_id = principal` + `deleted_at IS NULL`. Il ne prend aucun `user_id` comme filtre, ne charge ni Qdrant ni CLIP, et ne calcule aucun candidat de doublon. Paramètre facultatif : `season=spring|summer|autumn|winter`. La route `/wardrobe/insights` n'entre pas en conflit avec `/garments/{garment_id}`.

## Contrat JSON v1

```json
{
  "schema_version": 1,
  "dna": {
    "total_unique": 0,
    "distributions": {"category": {}, "color": {}, "season": {}, "style": {}, "pattern": {}, "sleeve_length": {}, "closure": {}},
    "all_seasons_count": 0,
    "selected_season": null,
    "compatible_with_selected_season": null,
    "coverage": {
      "category": {"known": 0, "missing_or_unknown": 0, "not_applicable": 0, "applicable": 0, "completeness_rate": null},
      "color": {"known": 0, "missing_or_unknown": 0, "not_applicable": 0, "applicable": 0, "completeness_rate": null},
      "season": {"known": 0, "missing_or_unknown": 0, "not_applicable": 0, "applicable": 0, "completeness_rate": null},
      "style": {"known": 0, "missing_or_unknown": 0, "not_applicable": 0, "applicable": 0, "completeness_rate": null},
      "pattern": {"known": 0, "missing_or_unknown": 0, "not_applicable": 0, "applicable": 0, "completeness_rate": null},
      "sleeve_length": {"known": 0, "missing_or_unknown": 0, "not_applicable": 0, "applicable": 0, "completeness_rate": null},
      "closure": {"known": 0, "missing_or_unknown": 0, "not_applicable": 0, "applicable": 0, "completeness_rate": null}
    },
    "overall_completeness_rate": null,
    "most_represented": {"category": [], "color": []}
  },
  "xray": {
    "garment_quality": [],
    "missing_attribute_garments": 0,
    "predicted_attribute_garments": 0,
    "non_indexed_garments": 0,
    "indexing_counts": {"pending": 0, "indexed": 0, "failed": 0},
    "descriptive_concentrations": [],
    "duplicate_candidates": null,
    "unavailable_information": ["Qdrant point presence is not verified by this SQLite-only endpoint.", "Global duplicate candidates are unavailable without a separate bounded vector search."]
  }
}
```

`garment_quality` contient, pour chaque fiche concernée, `garment_id`, `missing_or_unknown`, `predicted_to_verify` et `indexing_status`. Les identifiants servent au rapprochement côté application ; aucun `user_id` n'est exposé.

## Règles de comptage

- `total_unique` : nombre de lignes actives du principal, chacune une fois. Les distributions normalisent casse et espaces et excluent les valeurs manquantes. `all_seasons` est un seul compartiment de saison ; si `season` est choisi, `compatible_with_selected_season` compte une fois chaque vêtement dont la saison est choisie **ou** `all_seasons`.
- Pour chaque attribut : `known` = valeurs non vides autres que `unknown` et `not_applicable` ; `missing_or_unknown` = SQL `NULL`, blanc ou chaîne `unknown` ; `not_applicable` est un état distinct, exclu du dénominateur `applicable = total_unique - not_applicable`. `completeness_rate = known / applicable`, ou `null` si le dénominateur est zéro. `overall_completeness_rate = somme(known) / somme(applicable)` sur les sept attributs, ou `null` pour un dressing vide. Ce taux mesure le remplissage des métadonnées, **pas** leur exactitude visuelle.
- `most_represented` fournit toutes les ex æquo de catégorie/couleur, triées. `descriptive_concentrations` apparaît seulement si au moins cinq valeurs connues existent et si la modalité principale représente au moins 70 % de ces valeurs connues. Ce critère est une **heuristique descriptive non calibrée**, jamais une preuve de doublon ni un problème établi.
- X-Ray classe comme « à vérifier » les attributs enregistrés avec provenance `predicted`. Le statut `pending` ou `failed` est compté comme non indexé **selon SQLite** ; `indexed` ne certifie pas, à lui seul, l'existence actuelle du point Qdrant. La vérification globale des doublons est indisponible dans cette route pour éviter une recherche vectorielle par vêtement à chaque chargement. Une telle analyse demanderait un endpoint optionnel, borné et distinct.

## Test local

Après activation de l'API BO1 isolée selon `bo1_aya_architecture.md`, interroger depuis PowerShell :

```powershell
Invoke-RestMethod 'http://127.0.0.1:8000/api/bo1-aya/wardrobe/insights'
Invoke-RestMethod 'http://127.0.0.1:8000/api/bo1-aya/wardrobe/insights?season=winter'
```

Le port réel doit correspondre à celui du serveur BO1 lancé localement. La route ne fonctionne pas tant que le mode API de développement n'est pas explicitement activé. Les tests utilisent exclusivement des bases BO1 temporaires et un LLM simulé ; aucun chiffre de ce document ne décrit un dressing réel.
