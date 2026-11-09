# Réparer ma semaine — BO6

Depuis une semaine terminée et réalisable, ouvrir « Réparer ma semaine ». Cocher les pièces indisponibles et les activités dont la tenue doit rester identique. Lancer la réparation pour enregistrer une nouvelle version ; l’original reste dans l’historique.

Les exclusions concernent uniquement ce plan. Catalogue et tenues candidates restent inchangés. La météo et les références documentaires sont reprises du parent sans actualisation. Les exclusions précédentes restent actives.

Le solveur minimise d’abord le nombre d’activités dont l’identifiant de tenue change, puis maximise le score habituel avec sa pénalité de répétition. Une pondération dominante borne le gain maximal de qualité pour assurer cet ordre. Une variante avec un autre identifiant compte comme un changement. Le minimum est prouvé uniquement avec OPTIMAL. Une sélection manuelle retire cette preuve ; les verrous restent applicables.

Une tenue verrouillée contenant une pièce exclue peut rendre la réparation impossible. Aucune contrainte n’est relâchée. Reprendre le parent dans l’historique pour changer les verrous. Un délai sans solution reste UNKNOWN.

API : `POST /api/planner/jobs/{id}/repair`, avec `unavailable_item_ids` et `locked_event_ids`. Les choix sauvegardés au lancement servent de référence. Identifiants inconnus ou répétés rejetés. Événement et valise ne sont pas pris en charge. L’export JSON inclut référence, verrous et changements ; la fiche imprimable conserve les tenues finales.

Démo : calculer une semaine, exclure une pièce utilisée possédant une alternative, conserver une autre activité et montrer les changements. Puis verrouiller une tenue contenant la pièce exclue pour montrer le conflit. Les résultats dépendent du catalogue.

Validation : minimum comparé à une énumération exhaustive des candidats, exclusions, verrous, conflit, contexte conservé, original inchangé et persistance.
