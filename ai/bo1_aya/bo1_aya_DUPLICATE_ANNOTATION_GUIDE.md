# BO1 Aya — saisie des photos et des paires (4D-B1.1)

Les fichiers `bo1_aya_duplicate_photo_inventory.json` et `bo1_aya_duplicate_pair_annotations.json` sont des **modèles vides**. Ils ne contiennent ni photo ni paire réelle. `bo1_aya_duplicate_annotation_workflow.py` construit un manifeste 4D-A uniquement avec les lignes validées ; s'il n'y en a aucune, il échoue sans créer de sortie. Aucun calcul CLIP, accès SQLite/Qdrant ou calibration n'est effectué.

## Procédure

1. Après avoir obtenu l'autorisation d'utiliser les photographies pour une évaluation BO1, placez-les dans un dossier **BO1** dédié, par exemple `ai/bo1_aya/bo1_aya_pilot_images/`. Ne copiez pas les 113 images du cache comme vérité terrain. Conservez hors du manifeste les documents originaux d'autorisation, avec accès adapté ; les champs `rights_evidence` et `identity_evidence` doivent permettre de retrouver les preuves sans exposer d'informations personnelles.
2. Pour chaque photo, ajoutez une ligne à `photos` avec `product_id` anonymisé stable (même ID pour les vues du même produit), `photo_id` unique, `image` relatif au dossier des images, `category` humaine, `view_angle` descriptif (`front`, `back`, `side`, etc.), `provenance`, `rights`, les deux preuves, `identity_verified`, `rights_verified`, `human_validation_status` et `split`. Laissez `pending`, `unverified` et `false` tant que la vérification humaine n'est pas faite. N'utilisez jamais une ressemblance CLIP pour attribuer une identité.
3. Attribuez **toutes** les photos d'un même `product_id` à `calibration` ou à `test`, jamais aux deux. Figez les groupes `test` avant tout réglage.
4. Dans `pairs`, référencez deux `photo_id` différents. Les labels autorisés sont `same_item`, `similar_but_different`, `different_item`, `uncertain_label`. Gardez `annotation_status: pending` et `reference_label: null` tant que la décision humaine n'est pas terminée. Pour valider, ajoutez la note, deux annotations humaines et, en cas de désaccord, une note d'adjudication. Si l'identité n'est pas vérifiable, ne validez pas la photo : `uncertain_label` ne remplace pas la preuve de droits ou d'identité.
5. Construisez le manifeste depuis la racine du dépôt avec l'interpréteur BO1 :

```powershell
.\ai\bo1_aya\bo1_aya_venv\Scripts\python.exe -m ai.bo1_aya.bo1_aya_duplicate_annotation_workflow --inventory ai\bo1_aya\bo1_aya_duplicate_photo_inventory.json --annotations ai\bo1_aya\bo1_aya_duplicate_pair_annotations.json --image-root ai\bo1_aya\bo1_aya_pilot_images --output ai\bo1_aya\bo1_aya_pilot_pair_manifest.json
```

Le script refuse d'écraser une sortie existante. Il contrôle les identifiants/photos dupliqués, les paires A-B/B-A, les images absentes ou invalides, les droits, les contradictions de catégorie et d'identité, ainsi que les fuites entre `calibration` et `test`. Il appelle enfin le validateur 4D-A réel. Une déclaration `rights_verified: true` n'est **pas** une preuve juridique automatisée : la vérification humaine et ses justificatifs restent indispensables.

## Exemple fictif de saisie — ne pas ajouter aux fichiers réels

```json
{
  "schema_version": 1,
  "photos": [
    {"product_id":"example_product_a","photo_id":"example_front","image":"example_front.jpg","category":"jacket","view_angle":"front","provenance":"fictional unit-test photographer","rights":"authorized_for_evaluation","rights_evidence":"fictional test fixture only","identity_evidence":"fictional test fixture only","identity_verified":true,"rights_verified":true,"human_validation_status":"validated","split":"calibration"},
    {"product_id":"example_product_a","photo_id":"example_back","image":"example_back.jpg","category":"jacket","view_angle":"back","provenance":"fictional unit-test photographer","rights":"authorized_for_evaluation","rights_evidence":"fictional test fixture only","identity_evidence":"fictional test fixture only","identity_verified":true,"rights_verified":true,"human_validation_status":"validated","split":"calibration"}
  ]
}
```

```json
{
  "schema_version": 1,
  "pairs": [{"pair_id":"example_pair","photo_id_a":"example_front","photo_id_b":"example_back","reference_label":"same_item","annotation_status":"validated","annotation_note":"fictional two-view identity check","annotator_1_label":"same_item","annotator_2_label":"same_item","adjudication_note":null}]
}
```

Ces noms de fichiers et preuves sont fictifs : cet exemple sert seulement à comprendre le format. Ne le copiez pas dans un manifeste réel. Les fichiers de saisie vides actuels restent à compléter avec des photographies autorisées, des preuves de droits, des identités de produit vérifiées et des annotations humaines.
