# Corpus BO6 v1

Ces 20 fiches sont des textes originaux de démonstration préparés pour DressMe. Elles constituent une base de règles métier à relire par le groupe, **pas des sources scientifiques ni des observations utilisateur validées**. `review_status: human_review_pending` reste volontairement présent tant que la relecture humaine n'a pas eu lieu.

Chaque fiche garde son identifiant, titre, texte, catégories et provenance. Aucun document utilisateur privé ni cours n'est copié dans ce corpus. Les principes reflètent les comportements du prototype ; les paramètres et limites sont documentés comme tels.

`python scripts/prepare_ai.py --rag-only` indexe deux collections E5 de 384 dimensions : `dressme_knowledge_windows` (250 tokens, chevauchement 40) et `dressme_knowledge_paragraphs` (paragraphes, maximum 250 tokens, sans chevauchement). Le tokenizer est celui de `intfloat/multilingual-e5-small`, les passages sont préfixés `passage:`, les recherches `query:`. Le titre est ajouté au premier paragraphe pour conserver son contexte. Les UUID de chunks sont reproductibles à partir de la stratégie, de l'identifiant documentaire et de l'indice du chunk.

CLIP utilise un cache séparé de 512 dimensions. Aucun vecteur image n'est inséré dans ces collections E5. Les appels n'inventent ni vecteurs ni passages lorsque le modèle ou Qdrant est absent.

La comparaison Recall@5 utilise 20 requêtes annotées manuellement dans `data/evaluation/rag_queries.json`. Les annotations sont un petit jeu de démonstration à relire : elles ne justifient aucune conclusion générale sur la qualité du système. Les rapports enregistrent les passages retrouvés et les latences réelles.
