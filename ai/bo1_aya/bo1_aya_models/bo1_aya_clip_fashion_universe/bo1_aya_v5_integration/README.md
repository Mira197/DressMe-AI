# BO1 Aya — TripoSR V5

## Modèle sélectionné
TripoSR fine-tuné V5 sur RGBench.

## Fichier principal
bo1_aya_v5_best.pt

## Utilisation
Installer le dépôt officiel TripoSR et ses dépendances.

from bo1_aya_v5_loader import load_bo1_aya_v5

model = load_bo1_aya_v5()

## Benchmark
Évaluation sur 4 vêtements de validation (16 vues).

- Original : RGB MSE 0.147223
- V4 : RGB MSE 0.142020
- V5 : RGB MSE 0.129886

La Chamfer Distance reste exploratoire.
Le modèle V5 n'a pas encore démontré une
amélioration visuelle importante sur une photo réelle.

## Important
Ce checkpoint contient uniquement les poids adaptés
du post_processor et du decoder.
Il nécessite les poids du modèle TripoSR original.

## Intégration DressMe-AI
Backend Python : chargement du modèle + reconstruction GLB.
Frontend React : affichage du GLB avec Three.js.

Vérifier les licences du modèle et du dataset avant
toute utilisation commerciale.
