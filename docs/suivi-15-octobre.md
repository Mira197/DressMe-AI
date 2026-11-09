# Suivi du 15 octobre — BO6

## Déroulé conseillé (5 minutes)

Sur ce PC, les essais IA ont pris environ trois à sept minutes selon le catalogue et l'essai. Préparer les trois résultats à l'avance et les ouvrir depuis « Vos derniers plans ». Lancer une nouvelle demande avant le passage si une exécution en direct est souhaitée. Les mesures et leurs limites figurent dans [la validation initiale](validation-10-octobre.md) et [l'avancée du 11 octobre](avancee-11-octobre.md).

1. Présenter BO6 : tenues adaptées aux activités et valise compacte. Expliquer la garde-robe de démonstration et les fournisseurs futurs BO1/BO2.
2. Ouvrir l'événement enregistré, montrer trois propositions et leur météo/provenance. Enregistrer une alternative, recharger et montrer la persistance.
3. Ouvrir la semaine calculée de trois activités ; montrer la vue calendrier et expliquer la pénalité de répétition. Une sélection manuelle peut créer une répétition, signalée dans les cartes.
4. Ouvrir la valise université/travail/dîner avec cinq pièces maximum : trois pièces suffisent. Montrer la couverture et la checklist : cocher une pièce, attendre la confirmation puis recharger pour montrer sa sauvegarde côté serveur. Présenter aussi l'exemple d'impossibilité et préciser son mode d'exécution.
5. Ouvrir « Preuves techniques de ce plan » et, si utile, l'exécution n8n. Montrer les deux agents, les outils, les références RAG et la contribution CLIP. La fiche imprimable reprend les choix sauvegardés ; les preuves JSON se téléchargent depuis cet écran.

## Ce qu'il faut pouvoir expliquer

- E5 et CLIP sont des réseaux préentraînés ; leurs embeddings sont dans des espaces différents.
- RAG retrouve du texte ; le LLM interprète/explique ; les règles et CP-SAT contrôlent classement et contraintes.
- La valise minimise d'abord les pièces, puis maximise les scores. L'optimalité est relative aux tenues candidates et aux contraintes définies : douze combinaisons pour la démo originale, dix pour la capsule produits. La checklist de préparation est enregistrée séparément et ne modifie pas l'optimalité.
- Les poids sont une baseline explicite, pas un modèle de ranking entraîné. Les photos et fiches demandent une validation par le groupe.
- Le workflow est automatique de bout en bout. Les scripts de préparation des caches/index ne constituent pas le parcours utilisateur.

## Preuves à apporter

Workflow exporté, instructions README, prompts v1/v2, au moins un avant/après réellement mesuré par agent, Recall@5 des deux stratégies, comparaison ranking avec/sans CLIP, latence des agents, résultat des tests et un exemple d'erreur traitée.

La démonstration entièrement IA nécessite Ollama, Qdrant et n8n opérationnels. Le mode `-DevelopmentOnly` est un outil de développement explicitement identifié ; ne pas le présenter comme une exécution de ces modèles ou du workflow.
