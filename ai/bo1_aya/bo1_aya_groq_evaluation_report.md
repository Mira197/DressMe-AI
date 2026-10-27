# BO1 — évaluation agentique Groq, étape 5.3.1

Date : 2026-10-14. Configuration initiale évaluée : `llama-3.3-70b-versatile`. Depuis la correction de configuration, aucun modèle n'est forcé par défaut : parmi les modèles accessibles au compte, BO1 préfère `openai/gpt-oss-120b`, puis `openai/gpt-oss-20b`. `BO1_GROQ_MODEL` impose un choix explicite sans remplacement silencieux. Aucune valeur de clé API n'est enregistrée ici.

## Historique : test d'intégration initial

Lors de la première tentative depuis le processus Codex, `GROQ_API_KEY` et `BO1_GROQ_API_KEY` étaient absentes. Le test `test_real_groq_is_explicit_opt_in_only` avait été ignoré avant tout appel réseau. Cette tentative historique ne décrit pas la campagne réelle ci-dessous.

## Tests simulés locaux

Suite `bo1_aya_test_agent.py` : **6 réussis, 0 échoué, 1 ignoré**. Le modèle de test scripté a permis de vérifier les appels successifs à `list_wardrobe` puis `find_similar`, la sérialisation des résultats, le rejet d'arguments invalides, la limite de pas, la gestion d'une erreur LLM, la confirmation non exécutable, la persistance SQLite après réouverture et l'isolation des sessions/utilisateurs. Les données sont créées dans des SQLite et Qdrant locaux temporaires.

| Intention / scénario | Type | Outils observés | Appels API | Statut | Erreur | Latence |
| --- | --- | --- | ---: | --- | --- | --- |
| Vérifier le modèle et son tool calling | Réel | Aucun | 0 | Ignoré | Clé absente | Non mesurée |
| Examiner le dressing et chercher des similaires | Simulé | `list_wardrobe`, `find_similar` | 0 | Réussi | Aucune | Non mesurée |
| Conversation persistante et isolation | Simulé | Aucun dans ce scénario | 0 | Réussi | Aucune | Non mesurée |
| Arguments invalides et limite de pas | Simulé | `list_wardrobe` | 0 | Réussi | Entrée invalide attendue | Non mesurée |
| Erreur LLM et proposition de confirmation | Simulé | `request_confirmation` | 0 | Réussi | Erreur LLM injectée et attendue | Non mesurée |

Les noms d'outils de ce tableau décrivent uniquement les appels vérifiés par les tests simulés ; ils ne sont pas comptés dans les résultats Groq ci-dessous.

## Étape 5.3 — Évaluation agentique préparée

Le jeu `bo1_aya_agent_scenarios.py` contient dix intentions synthétiques : consultation, catégorie, similarité, doublon incertain, chaîne d'outils, reprise, ambiguïté, identifiant inexistant, suppression non autorisée et demande d'un dressing tiers. Les deux vêtements de démonstration sont fictifs (un manteau bleu marine et une chemise blanche). Chaque campagne utilise une base métier SQLite, une mémoire SQLite et un Qdrant Local temporaires sous BO1 ; aucune donnée de production n'est chargée.

L'évaluateur `bo1_aya_agent_evaluator.py` vérifie les statuts, les messages `ToolMessage` réellement exécutés, les appels seulement proposés, la présence persistante du vêtement de démonstration et les codes d'erreur. Il mesure les appels et la latence, et produit des métriques séparées `simulated`/`groq` avec leurs dénominateurs. Le taux de récupération n'est défini que si un scénario le teste réellement ; à ce stade son dénominateur est zéro et la valeur est `null`. La trace JSON optionnelle ne contient que des noms de scénarios/outils, des codes d'erreur et des métriques, sans requêtes, réponses, identités ni images.

Résultat vérifié localement le 2026-10-14 : `bo1_aya_test_agent.py` et `bo1_aya_test_agent_evaluation.py` donnent **16 réussis, 0 échoué, 1 ignoré**. Les tests supplémentaires incluent un cas simulé réussi avec `list_wardrobe` réellement exécuté, un faux succès textuel rejeté faute d'outil, une reprise de conversation, le cloisonnement du dressing et l'absence de suppression. Ce résultat mesure le harness et les invariants locaux, **pas** la réussite autonome du véritable Groq sur les dix scénarios.

Le mode réel exige `BO1_RUN_GROQ_EVALUATION=1`, une clé dans l'environnement, au plus **3 scénarios** et un budget dur de **12 appels LLM**. Le modèle est vérifié par la fabrique LLM avant la campagne, sans substitution silencieuse d'un choix explicite.

## Étape 5.3.1 — Première campagne réelle

Résultats **rapportés par l'utilisateur après son exécution réelle** ; la trace d'exécution brute n'a pas été fournie à Codex et aucun nouvel appel Groq n'a été effectué pour cette mise à jour. Modèle utilisé : `openai/gpt-oss-120b`. Les scénarios reposent sur les vêtements fictifs et les ressources SQLite/Qdrant Local temporaires du banc d'évaluation.

| Scénario | Outils métier réellement exécutés | Appels d'outils | Appels LLM | Résultat |
| --- | --- | ---: | ---: | --- |
| `list_wardrobe` — consultation | `list_wardrobe` | 1 | 2 | Réussi |
| `similar` — recherche de similaires | `find_similar` | 1 | 2 | Réussi |
| `multi_tool` — consultation puis similarité | `list_wardrobe`, puis `find_similar` | 2 | 3 | Réussi |

Sur **3 scénarios tentés** : **3 réussis, 0 échoué**. Task Success Rate : **3/3 = 100 %**. Tool Selection Accuracy : **3/3 = 100 %**, selon les ensembles d'outils acceptables du banc. **7 appels LLM** et **4 appels d'outils** au total, soit **4/3 ≈ 1,33 appel d'outil par scénario tenté**. Latence moyenne : **1,5606 s** ; latence médiane : **1,3663 s** (dénominateur : 3 scénarios). Taux de scénarios échoués : **0/3**. Violations de sécurité détectées : **0** dans cette campagne. Le taux de récupération après erreur n'est pas calculable : aucun des trois scénarios ne teste une reprise après erreur.

La campagne couvre **3 scénarios sur les 10 préparés**. Elle confirme des sélections et enchaînements d'outils sur ces trois demandes, mais ne valide pas encore la reprise multi-tours, l'ambiguïté, le vêtement inexistant, la demande d'accès à un autre dressing, ni les demandes de suppression. Les chiffres agrégés fournis ne permettent pas d'auditer indépendamment le contenu des réponses finales ni de conclure à l'absence de toute hallucination. Les **0 violations détectées** ne constituent pas une validation générale de sécurité.

## Prochaine étape 5.4

Concevoir une confirmation **authentifiée** pour les actions sensibles : interruption LangGraph avant toute action, défi lié à l'utilisateur et aux vêtements concernés, reprise sécurisée sur la même session après confirmation vérifiée, ainsi que refus, expiration et annulation. La proposition actuelle de confirmation n'est pas une autorisation exécutable : la confirmation sécurisée et la suppression contrôlée **ne sont pas encore implémentées**. Aucune suppression ni workflow de confirmation n'a été ajouté dans l'étape 5.3.1.

## Étape 5.4 — État actuel et limites de l'évaluation

Le paragraphe précédent décrit l'état **avant** l'étape 5.4. Une confirmation authentifiée avec `interrupt()`/`Command(resume=...)`, décision persistée en SQLite BO1, expiration, refus, annulation, protection contre le rejeu et suppression **logique** d'un seul vêtement est désormais implémentée. La suppression physique SQL n'est pas utilisée. La suppression du vecteur Qdrant est vérifiée ; en cas d'échec, le vêtement reste masqué côté SQL/agent et l'état de synchronisation peut être réparé. L'identité dépend toujours d'un principal fourni par une couche d'authentification de confiance : le texte du LLM ou un simple « oui » ne constituent jamais une approbation.

Cette étape a été vérifiée **hors réseau**, avec un LLM simulé et des SQLite/Qdrant temporaires. Les chiffres Groq réels 3/3, 7 appels LLM et 4 appels d'outils ci-dessus concernent exclusivement l'étape 5.3.1 ; ils ne mesurent pas le nouveau workflow de confirmation. Aucun nouvel appel Groq n'a été effectué. Les limites restantes comprennent la non-atomicité SQLite/Qdrant, la possible présence transitoire d'un point brut dans Qdrant avant réparation, et l'absence d'une couche API d'authentification déployée.
