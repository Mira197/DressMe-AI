# Contrat de connexion BO1 / BO2 au planner BO6

Le branchement est préparé et testé avec des exports et réponses HTTP simulés. Les véritables URLs et données des collègues ne sont pas encore fournies. Il ne faut donc pas présenter ces tests comme une connexion aux services réels du groupe.

## Entrées attendues

BO1 fournit un objet JSON `{ "garments": [...] }`. BO2 fournit `{ "outfits": [...] }`. Chaque export peut provenir d'un fichier JSON local ou d'un endpoint HTTP(S) explicitement configuré. Les schémas partageables sont dans `data/contracts/bo1-wardrobe.schema.json` et `data/contracts/bo2-outfits.schema.json`.

Exemple illustratif de BO1 (les URLs photo sont des placeholders à remplacer) :

```json
{
  "garments": [
    { "id": "top-1", "name": "Haut blanc", "category": "top", "styles": ["casual"], "available": true, "image_url": "https://photos.example/top.jpg" },
    { "id": "bottom-1", "name": "Jean", "category": "bottom", "styles": ["casual"], "available": true, "image_url": "https://photos.example/jeans.jpg" },
    { "id": "shoes-1", "name": "Baskets", "category": "shoes", "styles": ["casual"], "available": true, "image_url": "https://photos.example/shoes.jpg" }
  ]
}
```

Les catégories acceptées sont `top`, `bottom`, `dress`, `shoes`, `layer`, `accessory`. `available` est obligatoire et doit être un booléen JSON. Chaque photo utilise une URL absolue HTTP(S), sans identifiants dans l'URL. Les champs externes supplémentaires sont ignorés : aucun chemin de fichier fourni par un service n'est utilisé.

Exemple BO2 correspondant :

```json
{
  "outfits": [
    {
      "id": "look-1", "name": "Haut et jean", "item_ids": ["top-1", "bottom-1", "shoes-1"],
      "styles": ["casual"], "occasions": ["university", "casual"],
      "temperature_min_c": 18, "temperature_max_c": 28,
      "waterproof": false, "windproof": false, "formal_appropriate": false
    }
  ]
}
```

Les occasions sont `university`, `work`, `casual`, `dinner`, `formal`, `outdoor`. Les identifiants doivent être uniques et les tenues référencer exclusivement les pièces BO1. Chaque tenue comporte des chaussures et une robe ou un haut avec un bas. Une plage de confort inversée est rejetée. Les trois attributs de protection/formalité valent `false` s'ils manquent ; le planner n'invente aucune protection.

BO1 et BO2 doivent préciser comment leurs métadonnées sont produites et validées. Ces attributs servent aux contraintes métier ; leur présence dans un JSON ne prouve pas leur exactitude.

## Import et configuration

Depuis la racine du projet, avec deux vrais exports locaux :

```powershell
.\.venv\Scripts\python.exe -m scripts.import_partner_catalog --wardrobe '.cache/bo1-export.json' --outfits '.cache/bo2-export.json' --photo-host 'domaine-reel-des-photos.example'
```

Remplacer le domaine par le hostname exact des photos autorisées. L'option `--photo-host` est répétable ; les wildcards ne sont pas utilisées. Ne pas lancer l'exemple avant d'avoir fourni les fichiers et remplacé le domaine.

Pour des API, `--wardrobe` et `--outfits` acceptent les URLs exactes des endpoints convenus avec les collègues. Elles peuvent aussi être placées dans `.env` sous `BO1_WARDROBE_SOURCE` et `BO2_OUTFITS_SOURCE`. Si les API exigent un bearer token, utiliser `BO1_API_TOKEN` et `BO2_API_TOKEN` dans `.env`, jamais dans Git ni dans une URL. Privilégier HTTPS pour une API distante.

```powershell
# Avec les sources réelles déjà configurées dans .env :
.\.venv\Scripts\python.exe -m scripts.import_partner_catalog --photo-host 'domaine-reel-des-photos.example'
```

Les tokens sont transmis uniquement à l'endpoint d'export correspondant, jamais aux serveurs de photos. Les redirections ne sont pas suivies. Taille maximale d'un export : 2 Mio ; d'une photo : 10 Mio ; formats JPEG/PNG/WebP et 25 millions de pixels maximum. Le contrat limite les exports à 100 vêtements et 200 tenues.

Les photos doivent être accessibles sans ces bearer tokens, éventuellement via des URLs signées sur les domaines autorisés. Synchroniser lorsque les calculs sont terminés : une modification de photos pendant un job peut rendre son snapshot de photos indisponible.

L'import valide toutes les références et photos avant de remplacer le catalogue. Une erreur conserve le catalogue précédemment publié ; des fichiers de cache non publiés peuvent rester. Les détails bruts des erreurs et les secrets ne sont pas affichés par la commande.

Après succès, recharger le planner : « Garde-robe BO1 / tenues BO2 » apparaît dans le sélecteur. Les photos sont locales et réellement encodables par CLIP. L'import ne lance aucun entraînement et ne remplace pas la garde-robe originale ou le catalogue produits.

## Stockage et limites

- `data/catalogs/partners.json` et `.cache/partner-catalog/` sont ignorés par Git. Le premier peut contenir une garde-robe personnelle ; seuls les schémas sont destinés à être partagés.
- Synchronisation manuelle : relancer l'import lorsque BO1/BO2 changent. Les disponibilités correspondent à l'instant de cet import, pas à un suivi en direct.
- Chaque nouveau job conserve une copie des métadonnées. Les anciennes URLs exigent l'empreinte initiale : si l'import change ou retire la photo correspondante, l'ancien plan affiche une photo indisponible, sans substitution silencieuse.
- Les autres BO n'ont pas besoin de reprendre nos huit vêtements de démo : leurs identifiants sont validés dans leur propre catalogue.

Tests de contrat, import, limites de téléchargement, catalogue et planification :

```powershell
.\.venv\Scripts\python.exe -m pytest tests/test_partner_catalog.py -q
```

Ces tests utilisent des réponses HTTP contrôlées et des petites images synthétiques. Ils prouvent le fonctionnement de l'adaptateur, pas la qualité des modèles BO1/BO2.
