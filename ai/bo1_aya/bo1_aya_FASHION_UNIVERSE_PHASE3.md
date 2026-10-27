# BO1 Aya — Phase 3 : persistance Fashion et validation humaine

## Audit et périmètre

L'audit a confirmé que `WardrobeService` coordonne les ajouts SQLite/Qdrant,
que les requêtes métier filtrent les articles actifs par `AuthenticatedUser`,
et que `ConfirmationRepository.decide()` approuve une suppression logique.
Cette confirmation de suppression n'a donc pas été détournée pour Fashion.

La phase ajoute un registre Fashion séparé et une interruption LangGraph dédiée.
Elle ne crée aucun article et ne valide pas implicitement un ajout. Un article
doit déjà exister, appartenir au principal et avoir une photo vérifiée par un
résolveur configuré côté serveur. L'ajout initial continue d'utiliser le parcours
métier existant, avec ses validations humaines et son indexation habituelle.

Aucun frontend, endpoint HTTP, modèle CLIP, fichier `ai/vision/`, autre BO ou
orchestrateur commun n'a été modifié. Les dix outils précédents restent présents ;
`request_fashion_confirmation` est le onzième outil, sans capacité d'approbation.

## Fichiers

Créés, tous sous `ai/bo1_aya/` :

- `bo1_aya_fashion_review_contracts.py`
- `bo1_aya_fashion_review_repository.py`
- `bo1_aya_test_fashion_persistence.py`
- Le présent rapport.

Modifiés dans le même répertoire :

- `bo1_aya_models.py`
- `bo1_aya_database.py`
- `bo1_aya_tool_contracts.py`
- `bo1_aya_agent_tools.py`
- `bo1_aya_tools.py`
- `bo1_aya_agent_state.py`
- `bo1_aya_contracts.py`
- `bo1_aya_agent.py`
- `bo1_aya_agent_runner.py`
- `bo1_aya_test_agent.py`
- `bo1_aya_test_fashion_agent.py`
- `bo1_aya_test_wardrobe_storage.py`

Les assertions historiques de registre et de tables ont été étendues pour les
nouveaux objets, sans supprimer les contrôles précédents.

## Schéma additionnel

Une seule nouvelle table : **`bo1_aya_fashion_reviews`**.

| Groupe | Colonnes / contenu |
|---|---|
| Identité | confirmation_id, garment_id (clé étrangère), user_id |
| Portée | thread_id, session_id, request_id, expected_version |
| Révisions | review_version, monotone par article et propriétaire |
| Photo | source_image_sha256 |
| Proposition immuable | proposal JSON : univers/corner Top-1, Top-2, scores, marge, ambiguïté, version |
| Configuration | config_version |
| Doublons | duplicate_snapshot JSON : candidats et avertissements, ou indisponibilité explicite |
| Décision | status, decision, final_universe, final_corner |
| Dates UTC | created_at, expires_at, decided_at, confirmed_at |

États : `pending`, `rejected`, `expired`, `consumed`. Une approbation atomique
consomme le challenge et conserve le choix confirmé. `reject` et `cancel` sont
distingués par `decision`, sans classement final. La proposition CLIP reste
`predicted` même lorsque le choix humain est enregistré séparément.

Contraintes : unicité propriétaire/requête, unicité propriétaire/article/révision
et index unique partiel interdisant deux propositions pendantes pour le même
article. L'appartenance au propriétaire est vérifiée dans chaque opération.
Les clés étrangères sont activées sur les connexions BO1.

La migration est additive, transactionnelle et idempotente. Avant l'ajout de la
table à une base historique BO1, `initialize()` sauvegarde la base par l'API de
backup SQLite, compatible WAL. Une table Fashion préexistante incompatible
provoque un arrêt explicite, sans suppression ni reconstruction destructive.
Aucun backfill et aucune modification des catégories historiques.

La migration n'a été exécutée que sur des bases temporaires pendant cette phase.
La prochaine initialisation normale d'une base BO1 historique appliquera la
migration et créera sa sauvegarde ; cela n'a pas été déclenché sur les données
de développement au cours du travail.

## Workflow et frontières de confiance

1. Aya choisit `classify_fashion_corner`, qui réutilise la phase 1 et conserve
   l'empreinte de la photo effectivement analysée. Le fichier doit rester stable
   pendant l'analyse.
2. Aya peut demander `request_fashion_confirmation(analysis_id, garment_id)`.
   L'outil ne reçoit ni propriétaire ni choix final contrôlable par le LLM.
3. Le serveur vérifie l'article actif et associe la proposition à sa photo via
   `garment_image_resolver(principal, garment_id)`. Un simple nom fourni par le
   modèle n'est pas une preuve d'association.
4. L'outil réutilise `check_duplicates` et Duplicate Radar. L'article source est
   exclu des candidats. Une panne est enregistrée comme `unavailable`, jamais
   comme une recherche réussie sans voisins. Ces signaux restent consultatifs.
5. Le noeud **fashion_confirm** inscrit une proposition de cinq minutes puis
   appelle `interrupt()`. Le payload contient la proposition, les avertissements
   et les quinze choix exacts de correction.
6. Le runner renvoie `AgentResponse.fashion_review` et
   `fashion_corner_choices`, séparés des confirmations de suppression.
7. L'application authentifiée envoie un `FashionReviewDecision` structuré avec
   confirmation_id, session_id, garment_id, décision, univers/corner exacts et
   `acknowledge_duplicates=True` pour une approbation. Un refus n'a pas de choix
   final. Les champs supplémentaires et les faux couples sont rejetés.
8. `resume_fashion_confirmation(principal, decision)` vérifie l'interruption et
   la requête puis enregistre la décision sous `BEGIN IMMEDIATE`. Propriétaire,
   état, délai, version de l'article et empreinte de sa photo sont revérifiés.
9. `Command(resume=...)` ne fait que reprendre la conversation : le noeud relit
   la décision SQL authentique. Un `Command` forgé avant la décision SQL échoue.

Le LLM ne dispose d'aucun outil d'approbation. Un « oui » conversationnel ne
consomme pas le challenge et ne provoque aucune écriture. Les confirmations
Fashion et suppression ne peuvent pas être demandées dans le même lot.

Une confirmation Fashion n'est jamais un droit de créer une copie. Les blocages
contre l'ajout automatique de l'image via `add_garment` restent en place. Aucun
appel d'indexation, de mise à jour ou de suppression Qdrant n'est effectué pour
enregistrer le corner.

## Transactions, concurrence et récupération

Les écritures Fashion commencent par un verrou SQLite `BEGIN IMMEDIATE`, avant
la lecture d'état. Deux confirmations concurrentes ne peuvent pas consommer la
même proposition. Un seul challenge actif peut exister pour l'article. Les
requêtes de proposition sont idempotentes dans leur portée authentifiée.

Un échec SQL annule la décision et le classement. Une consommation réussie ne
peut pas être rejouée. Les versions de révision départagent aussi deux décisions
ayant le même timestamp ; la lecture ne dépend pas de l'ordre aléatoire des UUID.

SQLite métier et checkpoint LangGraph ne constituent pas une transaction commune.
Si la décision SQL est validée mais que l'écriture du checkpoint échoue,
`recover_fashion_resume()` reprend depuis cette décision déjà enregistrée, sans
la rejouer et sans réécrire le classement. Cette méthode reste réservée à la
couche authentifiée.

`confirmed_for_article(principal, garment_id)` retourne le dernier classement
consommé encore cohérent avec l'article actif, sa version et sa photo. L'historique
des propositions reste conservé, sans être présenté comme une validation actuelle.

## Tests réellement exécutés

- **34 tests ciblés phase 3 réussis**, avec de vrais SQLite temporaires, un vrai
  graphe LangGraph, des décisions structurées et des modèles conversationnels
  simulés. CLIP est simulé pour ces cas de contrôle, sans prétendre évaluer sa
  précision.
- Suite backend BO1 : **325 réussis, 0 échoué, 6 ignorés**.
- Les 6 ignorés : Groq réel (1), CLIP historique (3), CLI CLIP historique (1),
  retrieval réel (1), non activés pour cette campagne.
- Les intégrations Fashion locales des phases 1 et 2 ont été activées, hors ligne.
- Aucun appel Groq réel, téléchargement ou installation.

Couverture : clair/ambigu, correction entre les univers, refus/annulation,
expiration, rejeu, mauvais propriétaire/session/article, article supprimé ou
modifié, photo remplacée, candidats doublons et backend indisponible, rollback,
concurrence, réouverture du graphe, reprise après commit SQL avec échec checkpoint,
migration sauvegardée/idempotente/incompatible, conservation de `shirt`/`jeans`,
absence de mélange avec les confirmations de suppression.

Les tests ciblés interdisent l'ouverture ou la construction d'un client Qdrant.
Les tests historiques du reste de la suite utilisent leurs propres stockages
temporaires isolés ; aucune collection existante de développement n'est utilisée.
Une erreur initiale de nettoyage Windows dans la préparation d'un test a été
corrigée par la fermeture explicite des connexions sqlite3, sans masquer l'erreur.

Contrôles finaux : `git diff --check` réussi et statut Git examiné. Les fichiers
nouveaux/non suivis ont aussi été contrôlés pour les espaces de fin de ligne.
Les empreintes SHA-256 de **13 fichiers SQLite/Qdrant de développement API/CLI**
ont été vérifiées avant/après : inchangées. Les avertissements Git d'accès à
d'anciens répertoires temporaires étaient préexistants ; ils n'ont pas été
supprimés ni masqués. Les modifications préexistantes du frontend sont conservées.

## Utilisation par la future API BO1

Aucune route HTTP ni interface React n'est ajoutée ici. Le runner doit recevoir
un résolveur de photo d'article de confiance. Sans lui, la préparation Fashion
échoue fermée : elle n'accepte pas une association photo/article venant du chat.

La future couche HTTP pourra :

- exposer la proposition pendante et `fashion_corner_choices()` ;
- accepter uniquement un `FashionReviewDecision` final, pas des scores, une
  empreinte ou une proposition complète venant de React ;
- fournir le principal côté serveur puis appeler
  `runner.resume_fashion_confirmation(principal, decision)` ;
- exposer le classement courant par `confirmed_for_article()` ;
- lire `require_active()` pour présenter une proposition comme actuellement
  approuvable, au lieu de se fier au texte ou à un ancien message LangGraph ;
- projeter des DTO HTTP sans user_id/thread_id/empreinte internes et protéger
  les décisions avec l'authentification et les protections de requête adaptées.

Exemple d'appel côté application authentifiée, avec les valeurs issues de
l'interaction humaine dédiée, jamais d'un appel d'outil du LLM :

```python
decision = FashionReviewDecision(
    confirmation_id=pending.confirmation_id,
    session_id=session_id,
    garment_id=pending.garment_id,
    decision="approve",
    universe=human_selected_universe,
    corner=human_selected_corner,
    acknowledge_duplicates=human_acknowledged_warnings,
)
record = runner.resume_fashion_confirmation(authenticated_principal, decision)
```

Commande du test de bout en bout Python (sans Groq, sans Qdrant réel) :

```powershell
& .\ai\bo1_aya\bo1_aya_venv\Scripts\python.exe -B -m pytest ai/bo1_aya/bo1_aya_test_fashion_persistence.py -v -rs -p no:cacheprovider
```

Le classement n'autorise pas un article hors taxonomie automatiquement. L'utilisateur
peut refuser toutes les propositions ; les scores et la marge restent des signaux
non calibrés. L'affichage et les endpoints de validation restent une phase future.
