# Digital Garment Passport — architecture et séquence proposées (phase 6A)

Document de conception uniquement ; aucun composant, endpoint, outil, schéma ou flux Groq n'est modifié en 6A. L'[audit des sources](bo1_aya_DIGITAL_PASSPORT_AUDIT.md) détaille les faits et contrats disponibles.

## Composition React proposée

`bo1_aya_WardrobePage` reste le propriétaire de l'état `{selectedPassportId: string | null}` et du composant modal/panneau partagé **sans modifier celui-ci**. Depuis Classic View, `onOpen` ouvrira le passeport au lieu du détail sommaire ; AI Gallery transmettra un callback `onOpenPassport(garment_id)` depuis son panneau détail. Duplicate Radar transmettra le même callback pour un candidat sélectionné, après revalidation ; Aya Spotlight pourra offrir une entrée seulement depuis sa `gallery_selection` structurée, après présence dans les vêtements actifs. Aucun nouveau chemin global ni ID visible.

Composants BO1 envisagés : `bo1_aya_DigitalGarmentPassport` (chargement, erreurs, fermeture et focus), `bo1_aya_PassportIdentity` (photo, libellé, attributs), `bo1_aya_PassportAIAnalysis` (provenance/Unknown/not_applicable sans faux scores), `bo1_aya_PassportVisualFingerprint` (indexation SQLite, similarité et Radar sur demande), `bo1_aya_PassportAyaActions` (ouverture du chat lié à une cible vérifiée **seulement après 6D**), `bo1_aya_PassportLifecycle` (dates courantes, aucun historique imaginé). Palette crème/bordeaux/rose pâle, libellés français, scores cosinus nommés comme tels.

### Contrat de props et chargement envisagés

- Parent : `{garmentId: string, onClose(): void, onAskAya?(): void}` ; le parent conserve un ID technique interne, jamais un libellé ambigu comme clé d'accès. Les sous-composants reçoivent un `BO1AyaGarment` validé et, pour le fingerprint, des réponses de voisinage séparées ; pas de prop `user_id` fournie par React.
- À l'ouverture et lors d'un changement de sélection : `getGarment(garmentId, AbortSignal)` via le client existant, état `loading | ready | unavailable | error`. Vérifier que `metadata.garment_id` correspond à l'ID demandé. Annuler l'ancienne requête et ignorer une réponse tardive (génération/requête courante). Ne pas rendre une fiche stale après 404 ; proposer retour au dressing et actualisation.
- Image : `image_url` du détail, avec fallback si GET image 404. Ne pas supposer que l'URL garantit le fichier. Ne jamais exposer le chemin local, le digest ou le vecteur.
- Fingerprint : recherche **sur demande**, `similar(id, topK)` et `duplicateRadar(id, topK, signal)` seulement après détail actif, et nouvelle revalidation de la source/candidats. Différencier absence de voisins (200), source indisponible (404/409), Qdrant indisponible (503), erreur réseau et réponse tardive. Un `indexing_status=indexed` ne sera pas présenté comme preuve directe de présence Qdrant.
- Interaction : bouton et fermeture au clavier, focus initial puis restitution au déclencheur, noms accessibles, états `role=status/alert`, mode responsive/réduction de mouvement. La sélection se referme si le vêtement disparaît de la liste après suppression, changement de principal ou rafraîchissement. Aucune mutation automatique.

## Aya × passeport : limite actuelle et extension minimale à autoriser en 6D

La route POST `/chat` accepte aujourd'hui uniquement `{session_id, message}`. `AgentRequest` et `BO1AgentState` contiennent déjà `garment_id` optionnel, mais l'API ne l'alimente pas et le nœud agent ne l'utilise pas pour informer le modèle. Le texte « ce vêtement » ne suffit donc pas à sélectionner une ligne déterministe. Aya reste libre de choisir ses neuf outils ; il ne faut ni routeur de mots-clés, ni UUID visible dans la prose, ni confiance accordée à un libellé.

Proposition **non implémentée**, soumise à autorisation spécifique : ajouter à `ChatInput` un `selected_garment_id: UUID | None` (ID de sélection, **jamais preuve d'autorisation**). Le serveur revaliderait à chaque tour `GarmentRepository.get_garment(principal, id)` (actif et appartenant au principal), transmettrait l'ID vérifié au runner et un contexte interne borné au modèle indiquant la fiche courante. Les outils garderaient leurs propres vérifications de propriétaire. Pour une correction ciblée, la couche déterministe devrait en outre lier l'ID de l'appel `update_garment` à la cible vérifiée ou exiger une sélection explicite de la nouvelle cible ; une sélection seule n'autorise ni suppression ni mise à jour d'une autre pièce. Une règle de confirmation humaine des **nouvelles valeurs** et de leur provenance serait à définir : l'outil actuel retire la provenance des champs modifiés, il ne les marque pas `confirmed`. Les suppressions restent exclusivement dans le flux `request_confirmation` → interruption LangGraph → décision authentifiée, jamais par le LLM ou par un « oui ».

Le passage de la sélection entre Classic, Gallery, Radar et chat devra préserver `session_id` et la mémoire existante, invalider la cible si elle n'est plus active, et résister aux réponses asynchrones périmées. Une `gallery_selection` d'Aya est déjà vérifiée côté serveur mais ne constitue pas une autorisation de mutation.

## Décisions et demandes d'autorisation futures

**6B en lecture seule peut réutiliser les endpoints actuels.** Aucune nouvelle route backend n'est requise pour la photo, les attributs, la provenance et les dates courantes. Avant 6C/6D, demander une autorisation explicite si l'on veut :

1. Une preuve d'existence du vecteur distincte du statut SQLite : contrat minimal potentiel `GET /garments/{id}/fingerprint-status` retournant seulement `{vector_present: boolean | null, checked_at: UTC}` après vérification SQL du principal et lecture Qdrant bornée ; jamais les 512 valeurs ni le digest. `null` en panne Qdrant, sans affirmer `false`.
2. Une correction humaine directe : contrat BO1 de mise à jour avec champs autorisés, version attendue, contrôle du propriétaire, validation des valeurs et provenance explicite. Le `update_garment` agentique existant ne suffit pas pour qualifier une valeur de « confirmée par l'utilisateur ». Aucun endpoint de ce type en 6A.
3. Le ciblage structuré du chat décrit ci-dessus, avec vérification déterministe côté serveur et tests d'isolement. Ne pas faire de l'ID un secret ou une identité.
4. Un historique : seulement après création autorisée d'un journal d'événements/version, avec modèle de confidentialité et migration ; il n'existe pas aujourd'hui.

## Roadmap et critères de validation

| Phase | Travail envisagé | Critère de sortie |
|---|---|---|
| 6B — UI | Fiche BO1 en lecture seule, photo, sept attributs et provenances, dates et statut SQLite ; entrées Classic et Gallery | Contrat `getGarment` réel, 404/fichier manquant/réponses tardives gérés, aucune fausse donnée ni ID visible |
| 6C — Visual Fingerprint | Réutiliser `similar` et `duplicateRadar` avec Top-K borné, scores cosinus et réserves heuristiques | Cas 200 vide, 404, 409, 503, réseau, propriétaire et candidats supprimés testés ; pas de seuil nouveau |
| 6D — Aya × passeport | **Après autorisation** du ciblage structuré et de la politique de correction ; LangGraph garde le choix des outils | Source/ cible vérifiées à chaque tour, aucune mutation hors cible, mémoire et confirmations inchangées |
| 6E — validation | Tests BO1 backend/frontend, TypeScript/build, clavier/lecteur d'écran, responsive, isolations et incohérences de stockage | Tests sur bases temporaires ; aucune donnée réelle modifiée, aucun appel Groq non autorisé |

Risques principaux : `image_url` sans fichier, métadonnées SQL « indexed » mais point Qdrant manquant, provenances absentes après modification, scores pris pour des probabilités, libellés non uniques, fuite d'ID/principal et course entre sélection, requête et suppression. La conception les traite par revalidation serveur, états d'erreur explicites et séparation stricte entre faits SQLite, signaux CLIP/Radar et explications LLM.
