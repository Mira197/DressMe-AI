# Fashion Universe — phase 4A : API BO1

## Audit et architecture

Routes ajoutées à l'application `create_app()` existante, pas de second serveur
ni de second agent. Le principal de développement reste fixé côté serveur,
avec activation `BO1_ENABLE_DEV_API=1`, origine CORS `http://localhost:8443`
et lancement sur `127.0.0.1:8761` par le serveur existant.
Ce mode local n'est pas une authentification de production multi-utilisateurs.
L'injection Python d'un autre `AuthenticatedUser` sert aux tests ; aucune requête
HTTP ne peut sélectionner son propriétaire.

Le classificateur est celui des phases 1–2, porté par le même `BO1Tools` du
runner et son runtime CLIP local paresseux partagé. Les scores restent les
moyennes des deux similarités cosinus, pas des probabilités. La proposition
Top-2 ne démontre ni l'appartenance à la taxonomie ni l'identité d'un produit.
L'obligation de vérification humaine reste vraie même sans ambiguïté de marge.

La demande HTTP réutilise `BO1Tools.request_fashion_confirmation()`, Duplicate
Radar et `FashionReviewRepository.propose()`. La réservation SQL atomique
précède l'édition du checkpoint pour éviter qu'une demande concurrente rejetée
ne bloque une autre session. Le même nœud LangGraph `fashion_confirm` reprend
la proposition idempotente puis interrompt le thread. Aucun appel LLM n'est
nécessaire à ces routes. Les décisions passent exclusivement par
`resume_fashion_confirmation()` et la lecture par `confirmed_for_article()`.

## Routes

Préfixe : `/api/bo1-aya/garments/{garment_id}/fashion`.

| Méthode | Suffixe | Usage |
|---|---|---|
| POST | `/classify` | Classifier la photo stockée de l'article actif appartenant au principal |
| GET | `/proposals/{analysis_id}?session_id=…` | Proposition temporaire vérifiée et quinze choix |
| POST | `/confirmations` | Créer la demande dédiée et interrompre LangGraph |
| GET | `/confirmations/{confirmation_id}?session_id=…` | Statut SQL, effectif expiré et contrôle de validité si pending |
| POST | `/confirmations/{confirmation_id}/decision` | Approbation structurée : approve, reject ou cancel |
| POST | `/confirmations/{confirmation_id}/recover` | Livrer au checkpoint une décision SQL déjà enregistrée ; aucune seconde décision |
| GET | `/confirmed` | Classement confirmé actuel ; `200 null` si aucun |

`approve` avec un corner différent de la proposition constitue une correction
manuelle. Aucune opération n'ajoute de vêtement, ne remplace sa catégorie métier
ou n'écrit de vecteur Qdrant.

## Exemples JSON (illustratifs, identifiants fictifs)

POST `…/fashion/classify` :

```json
{"session_id":"11111111-1111-4111-8111-111111111111"}
```

Extrait de réponse de classification (valeurs du classificateur **simulé** des
tests, pas une évaluation de reconnaissance réelle ; la réponse inclut également
`expires_at`, `corners` et les autres champs du contrat) :

```json
{
  "analysis_id":"22222222-2222-4222-8222-222222222222",
  "garment_id":"33333333-3333-4333-8333-333333333333",
  "session_id":"11111111-1111-4111-8111-111111111111",
  "classification":{
    "prediction":{"universe":"Wardrobe Studio","corner":"Denim & Bottoms","score":0.6},
    "second_prediction":{"universe":"Wardrobe Studio","corner":"Knit & Tops","score":0.5},
    "score_margin":0.1,
    "ambiguous":false,
    "requires_human_validation":true,
    "score_semantics":"mean_cosine_similarity"
  }
}
```

POST `…/fashion/confirmations` :

```json
{
  "session_id":"11111111-1111-4111-8111-111111111111",
  "analysis_id":"22222222-2222-4222-8222-222222222222"
}
```

Réponse : `PublicFashionReview` avec `status: "pending"`, `confirmation_id`,
article/session, proposition, quinze corners, expiration, snapshot des candidats
Duplicate Radar et valeurs finales nulles. Aucun classement n'est encore confirmé.

POST `…/fashion/confirmations/44444444-4444-4444-8444-444444444444/decision`
(correction explicite de Denim & Bottoms vers Knit & Tops) :

```json
{
  "confirmation_id":"44444444-4444-4444-8444-444444444444",
  "garment_id":"33333333-3333-4333-8333-333333333333",
  "session_id":"11111111-1111-4111-8111-111111111111",
  "decision":"approve",
  "universe":"Wardrobe Studio",
  "corner":"Knit & Tops",
  "acknowledge_duplicates":true
}
```

Réponse : même contrat, `status: "consumed"`, `final_universe: "Wardrobe Studio"`,
`final_corner: "Knit & Tops"` et date `confirmed_at`. Pour refuser, envoyer les
mêmes trois identifiants et `decision: "reject"`, sans univers/corner/acknowledgment.

## Sécurité et erreurs

- Appartenance SQL et visibilité active vérifiées pour chaque article ; absence
  et article étranger renvoient tous deux 404, sans fuite d'existence.
- La photo est dérivée côté serveur du nom associé à l'article. Chemins fournis
  par le client interdits ; résolution sous la racine isolée, validation réelle
  de l'image et empreinte recontrôlée par la logique métier avant approbation.
- Proposition HTTP liée à l'article et à la session, TTL quinze minutes,
  cache borné à cent entrées. Une autre session ne peut pas la réutiliser.
- Confirmations SQL de cinq minutes : propriétaire, session/thread, article,
  version, photo, état et concurrence restent contrôlés par le repository.
- Contrats stricts : pas de `user_id` ou de champs supplémentaires dans les
  corps JSON ; choix exact parmi quinze corners et acknowledgment explicite
  du Duplicate Radar exigés pour approve. Un simple « oui » n'approuve rien.
- Duplicate Radar reste consultatif. Ses candidats sont projetés via le contrat
  public existant : aucun propriétaire, chemin interne ou autre détail privé.
- Les réponses Fashion et Fashion du chat n'exposent pas `user_id`, `thread_id`,
  empreinte SHA256, chemin d'image ni erreurs techniques brutes.
- 404 : objet absent/inaccessible ou mauvaise session ; 409 : photo/version
  changée, conflit ou rejeu ; 410 : proposition/confirmation expirée ; 422 :
  décision mal formée ; 503 : classificateur local/persistance/reprise indisponible.
- Après une erreur de livraison au checkpoint, lire le statut SQL. Si la décision
  est enregistrée mais le graphe reste interrompu, utiliser `/recover` ; ne pas
  renvoyer l'approbation. La récupération réutilise la méthode existante sans
  réécrire la décision.

## Validation réellement exécutée

- Tests HTTP Fashion ciblés : **20 passed, 0 failed**.
- Suite backend BO1 complète, intégrations réelles désactivées :
  **341 passed, 0 failed, 10 skipped**, 44,11 secondes.
- Cas HTTP : classification synthétique, Top-2/marge/quinze choix, correction,
  refus/annulation, expiration, rejeu, propriétaire/session incorrects, article
  manquant/supprimé, image invalide/remplacée, doublons, concurrence, redémarrage,
  conservation des catégories, absence d'écriture vectorielle, erreur de
  checkpoint et récupération, interdiction de l'approbation conversationnelle.
- Les dix skips correspondent aux intégrations Groq/CLIP/retrieval volontairement
  non activées. Aucun appel Groq et aucune inférence CLIP réelle dans cette phase.
- Toutes les bases et collections des tests sont temporaires et indépendantes.
  Empreintes SHA256 des treize fichiers SQLite/Qdrant des stockages API/CLI de
  développement identiques avant/après. Aucun serveur de développement lancé.
- `git diff --check` réussi. Le statut Git conserve les changements antérieurs
  hors BO1 ; ils n'ont pas été modifiés ici. Git signale aussi des anciens dossiers
  temporaires inaccessibles, laissés intacts.

## Fichiers de cette phase et limites

Créés : `bo1_aya_fashion_api.py`, `bo1_aya_test_fashion_api.py`, ce rapport.
Modifiés : `bo1_aya_api.py`, `bo1_aya_agent_runner.py`, `bo1_aya_tools.py`.

Pas de modification React ni de schéma SQL ; aucune calibration de seuil.
Classification HTTP limitée aux photos déjà stockées d'articles existants.
Les propositions non confirmées disparaissent au redémarrage ; les demandes
interrompues et classements confirmés sont persistants. Serveur local à un worker,
verrou applicatif partagé avec le chat et contraintes SQLite pour la concurrence.
Un échec entre réservation SQL et création du checkpoint n'est pas une approbation
et laisse une proposition pending expirant naturellement ; `/recover` répare une
décision déjà commise, pas un checkpoint initial absent. La qualité réelle sur
quinze corners n'est pas réévaluée par ces tests simulés.
