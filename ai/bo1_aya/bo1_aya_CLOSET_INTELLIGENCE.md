# BO1 Aya — Closet Intelligence (phase 5C)

Aya dispose de l'outil de lecture `get_wardrobe_insights`. Il est ajouté aux huit outils BO1 existants, sans nouveau graphe ni routeur à mots-clés. LangGraph laisse le modèle lié aux outils sélectionner `get_wardrobe_insights` ; les tests hors réseau emploient un modèle simulé qui choisit cet outil. Aucun appel Groq réel n'a validé ce comportement à cette phase.

## Trajet des données et sécurité

`BO1AgentRunner` capture le `AuthenticatedUser` fourni par le serveur ; `BO1Tools` ne reçoit aucun `user_id` dans l'entrée du modèle. L'entrée `GetWardrobeInsightsInput` accepte uniquement `season: spring | summer | autumn | winter | null`. L'outil appelle `WardrobeService.list_active_for_insights(principal)`, puis le moteur 5A `calculate_insights`. Le repository lit les seules lignes SQLite actives du principal. Le résultat est `ToolResult[WardrobeInsights]`, avec les mêmes `dna` et `xray` que `GET /api/bo1-aya/wardrobe/insights`. Les taux `null`, dénominateurs, informations indisponibles et réserves de calibration sont conservés.

Un succès de cet outil met à jour `last_read_wardrobe_revision` dans l'état LangGraph ; le runner vérifie la révision avant de rendre la réponse. Le checkpoint SQLite conserve le fil conversationnel. Le chat React existant affiche déjà le texte de l'agent via son contrat `AgentResponse.message` ; aucun contrat frontend ou partagé n'a été changé. Les actions de modification et de suppression restent dans les outils et confirmations existants ; `get_wardrobe_insights` ne peut pas les déclencher.

## Interprétation autorisée

Les distributions et comptes viennent des métadonnées SQLite actives. `all_seasons` contribue une fois au total unique et à la compatibilité avec une saison choisie. La complétude est un taux de champs renseignés parmi les champs applicables, pas une mesure de vérité visuelle ; `null` veut dire « données insuffisantes », pas 0 %. `predicted_to_verify` désigne des attributs prédits par CLIP et non confirmés. Un statut SQLite `indexed` n'atteste pas la présence actuelle du vecteur Qdrant. Les concentrations sont descriptives et non calibrées. Aucun candidat de doublon global n'est calculé dans cette route ; aucune précision du Duplicate Radar n'est mesurée ici. Prix, fréquence de port et historique d'achats sont indisponibles.

## Démonstration locale

Après lancement de l'API BO1 isolée avec sa configuration habituelle, ouvrir `/wardrobe`, puis Aya Chat. Demander « Aya, analyse mon dressing », « Quelles couleurs sont les plus représentées ? » ou « Quelles fiches sont incomplètes ? ». Dans Wardrobe DNA & X-Ray, comparer la réponse avec la même base BO1 via `GET /api/bo1-aya/wardrobe/insights` ; pour une saison, comparer avec `?season=winter`. Les données doivent provenir du dressing de développement BO1, jamais d'un autre BO ni du cache d'évaluation. Le véritable modèle Groq n'a pas été appelé pendant l'implémentation ; la sélection effective par ce modèle devra être vérifiée séparément avec autorisation explicite.

Les instructions système imposent une réponse fondée sur l'outil. Comme toute réponse rédigée librement par un LLM, elles ne constituent pas une preuve mathématique que chaque phrase est correcte ; une validation automatique de la prose nécessiterait un contrat supplémentaire, non développé ici. Le runner ne déduit aucun chiffre depuis le texte du LLM à l'aide d'expressions régulières.
