# BO4 Farah — provenance et renommages

Date : 13 octobre 2026. Sources déclarées : [Polyvore mvasil](https://huggingface.co/datasets/mvasil/polyvore-outfits) et [ABO Amazon](https://amazon-berkeley-objects.s3.us-east-1.amazonaws.com/index.html).
Révisions exactes et empreintes éditeur non vérifiées. Les empreintes locales prouvent l'intégrité du renommage, pas l'origine ou une permission.

| Nom officiel | Nom local | Opération | SHA256 |
| --- | --- | --- | --- |
| train.json | bo4_farah_train.json | renamed | 0A7C0F8DC60F420D133881F68FAB7132966A09ED2102312E60EE603E96E4667C |
| valid.json | bo4_farah_valid.json | renamed | E3B3E2DCA09333F84BE8106D7922066C484605C301300314AE8E3C2EC46C7304 |
| test.json | bo4_farah_test.json | renamed | DF650429C987D73B5D089F80F33AE33904DC03078D11091CA0F33F7C05BEF076 |
| fill_in_blank_train.json | bo4_farah_fill_in_blank_train.json | renamed | CD56C762994625327CF5D7145027633DC5B8B65CACE50CC78258DA3BA71CF391 |
| fill_in_blank_valid.json | bo4_farah_fill_in_blank_valid.json | renamed | 9179442A35D8E6E874E279836B899868FD8C287A253281C9BA62AADA5AC2CE7D |
| fill_in_blank_test.json | bo4_farah_fill_in_blank_test.json | renamed | 0D12E1747D60565F78D8BA38C4626C9BC2AB19D8FD0C4C536A92E716027A46A5 |
| categories.csv | bo4_farah_categories.csv | renamed | 01B2B11463E28761E23F629ECE3FE0C0C8C8275B075DAF04AA2FC0869D27964D |
| polyvore_item_metadata.json | bo4_farah_polyvore_item_metadata.json | renamed | D5E7A3CE1506BC3E64EACFCB29C26F360C39BBA96522F7D316AE8EE9F2D2EA58 |
| compatibility_train.txt | bo4_farah_compatibility_train.txt | renamed | 4366744FE7F3416711AA58C169BA94AE415859A260124053CE6A424B43C562E0 |
| compatibility_valid.txt | bo4_farah_compatibility_valid.txt | renamed | 67739342A3CB0A0347C5BDA688C989426203DF9C0C690C33FA40B3D1C7AF0966 |
| compatibility_test.txt | bo4_farah_compatibility_test.txt | renamed | 7464EF2CD5502AE2E3AC7E80A0981DA131137C52C9A191A93E5FB1BF08172C0E |
| abo-listings.tar | bo4_farah_abo-listings.tar | already_named | B7F7CEACB328FA5AB6E143B88E1F948443A877CFC95B67FF09C8EBABD50644E3 |

Les onze fichiers Polyvore ont été renommés sous data/bo4_farah_polyvore/, avec SHA256 avant/après identiques. Aucun fichier manquant ni conflit de destination dans cette liste. ABO était déjà nommé correctement sous data/bo4_farah_abo/ : aucun second renommage. Son inventaire a été vérifié avant lecture des JSONL compressés ; aucune extraction, aucun pickle.

Aucun script Python préexistant n'utilisait les anciens noms. Les rapports antérieurs restent des constats historiques ; le nouveau diagnostic est dans bo4_farah_REAL_DATA_READINESS.md. Une future extraction devra conserver les noms sources dans la provenance et préfixer les copies locales bo4_farah_, sans altérer les métadonnées.


## Vérification publique du 20 octobre 2026 — Colab

Les 12 fichiers locaux (9 annotations disjoint, catégories, métadonnées et Parquet validation) correspondent aux objets Git/LFS de `mvasil/polyvore-outfits`, configuration `disjoint`, révision `22cc0c748c293a598e1df561a76abe96273cb76a`. Comparaison Git blob SHA1 pour les fichiers ordinaires ; pour LFS, reconstruction du pointeur standard depuis SHA256 et taille locale, puis comparaison de son Git blob avec l’OID publié. Tous les contrôles concordent. Cela atteste le contenu à cette révision, pas la date d’acquisition ni les droits. Métadonnées publiques seulement, sans authentification et sans téléchargement des données.

Fichiers source absents : `data/disjoint/train.parquet` (680584657 octets), `data/disjoint/test.parquet` (659098449 octets), soit 1339683106 octets. Validation présente : 138855820 octets, 14657 IDs/images, correspondance exacte au JSON valid et aucune référence métadonnée manquante. Train/test JSON sont des annotations, pas des fichiers d’images. La raison historique de l’acquisition partielle n’est pas enregistrée.

Les chevauchements et labels contradictoires appartiennent donc bien aux fichiers publiés à cette révision : pas de mélange local démontré. La carte publique affirme des partitions disjointes mais l’observation les contredit. Les conditions affichent simultanément recherche académique/non lucrative et CC BY 4.0 commercial ; la couverture des droits tiers et du traitement Colab doit être clarifiée.

Une simulation d’exclusion non appliquée (priorité test, puis validation, puis train ; toutes les références contexte/options vérifiées) conserve 8806 / 2915 / 15118 questions FITB. Ce serait un protocole BO4 dérivé, pas le benchmark officiel inchangé. Les doublons d’images entre partitions restent à contrôler après acquisition. Aucune autorisation de resplit, aucun relabeling, aucun entraînement ni transfert cloud.

Sources : [révision](https://huggingface.co/datasets/mvasil/polyvore-outfits/tree/22cc0c748c293a598e1df561a76abe96273cb76a), [images disjoint](https://huggingface.co/datasets/mvasil/polyvore-outfits/tree/22cc0c748c293a598e1df561a76abe96273cb76a/data/disjoint), [conditions](https://huggingface.co/datasets/mvasil/polyvore-outfits).
