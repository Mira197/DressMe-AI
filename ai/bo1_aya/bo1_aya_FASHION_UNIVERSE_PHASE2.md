# BO1 Aya — Fashion Universe dans LangGraph : phase 2

## Périmètre et fichiers

Outil `classify_fashion_corner` ajouté à Aya existante. Les neuf outils
précédents restent disponibles : dix outils sont désormais enregistrés.
Le graphe et sa sélection d'outils par le modèle ne sont pas remplacés.

Fichiers modifiés, tous sous `ai/bo1_aya/` :

- `bo1_aya_tool_contracts.py` : entrée stricte et résultat Fashion ; refus des
  noms de corners dans la catégorie d'une mise à jour agentique.
- `bo1_aya_agent_tools.py` : enregistrement de l'outil supplémentaire.
- `bo1_aya_tools.py` : classification, cache privé au principal, doublons avec
  l'embedding déjà calculé, blocage des ajouts concernés par la révision.
- `bo1_aya_agent.py` : instructions, refus d'écriture dans un lot de consultation
  Fashion, conservation/restauration des références à réviser.
- `bo1_aya_agent_state.py` : références opaques restant à réviser dans l'état.
- `bo1_aya_test_agent.py` : assertion du registre adaptée de neuf à dix outils,
  sans suppression d'assertion sur les outils précédents.

Fichiers créés : `bo1_aya_test_fashion_agent.py` et le présent rapport.
Les trois composants de phase 1 sont réutilisés sans modification.

## Chemin réel

1. Le modèle conversationnel sélectionne l'outil avec un `image_ref` opaque.
2. Le résolveur de confiance, capturé côté serveur pour le principal, autorise
   l'image. Aucun `user_id`, chemin arbitraire ou nom de collection n'est accepté
   comme paramètre d'identité de l'outil.
3. Le runtime local de phase 1 encode l'image une fois ; le classificateur de
   phase 1 calcule le Top-2 à partir des 30 prompts exportés.
4. Le résultat structuré arrive dans un `ToolMessage`, que le même agent peut
   consulter au tour d'inférence suivant. Aucun nouvel agent n'est créé.
5. L'`analysis_id` retourné est accepté par le `check_duplicates` existant. Celui-ci
   réutilise l'embedding et Duplicate Radar, sans nouvelle inférence image.
   Il ne transforme pas un corner en catégorie métier.
6. Les références restant à réviser sont conservées dans le checkpoint existant.
   À la réouverture, elles sont réautorisées par le résolveur avant restauration
   du blocage. Elles ne constituent jamais des approbations.

Le chargeur partagé `ai/vision/` n'est ni modifié ni remplacé. Le runtime de
phase 1 reste paresseux, local et partagé en mémoire ; les simples lectures de
dressing ne chargent pas Fashion Universe.

## Décisions et sécurité

- **Non ambigu** : proposition Top-1, toujours `predicted_unverified`.
- **Ambigu** : deux propositions et demande explicite de choix, avec possibilité
  de les refuser. Aucune approbation n'est déduite du texte conversationnel.
- **Voisin déjà présent** : le moteur de doublons existant reste consultatif,
  filtré par principal puis revalidé via le dressing. Aucun doublon n'est affirmé
  comme certain, aucune copie n'est ajoutée automatiquement.
- **Hors taxonomie possible** : aucun détecteur open-set calibré n'existe ici.
  `taxonomy_membership=unverified` et `out_of_taxonomy_detection=not_calibrated`
  sont donc retournés même avec une grande marge. L'agent doit demander une
  vérification humaine et permettre « aucun / inconnu ».

Le champ de phase 1 `classification.requires_human_validation` décrit uniquement
la règle d'ambiguïté de marge. Le champ métier externe
`requires_human_validation=True` couvre aussi l'appartenance non vérifiée à la
taxonomie. `storage_allowed=False` est constant.

L'identifiant Fashion n'est pas une analyse vestimentaire enregistrable. Appeler
`analyze_garment` ensuite, ou réutiliser une analyse antérieure de la même image,
ne contourne pas le refus d'ajout. Les chemins autorisés sont normalisés afin
qu'un alias ne contourne pas ce contrôle.

Les appels frères de ToolNode pouvant être parallèles, un lot contenant Fashion
et `add_garment`/`update_garment` refuse les écritures avant leur exécution.
Il s'agit d'un contrôle des opérations, pas d'un routeur à mots-clés.

Les confirmations sécurisées existantes concernent notamment la suppression ;
elles ne sont pas détournées pour confirmer un corner. Cette phase n'ajoute
aucun outil d'approbation, aucune reprise de confirmation Fashion et aucune
persistance métier des corners. Le classement confirmé reste hors périmètre.
Les parcours historiques sur des images hors révision Fashion restent inchangés.

## Démonstration réellement exécutée

La démonstration utilise le **vrai LangGraph et le vrai CLIP local**, avec un
**modèle conversationnel simulé** qui émet l'appel d'outil. Aucun appel Groq n'est
fait et cette démonstration ne prouve pas les décisions d'un véritable LLM.

Photographie : `bo1_aya_veste_noire.png`, dans les images de démonstration BO1.

| Champ | Valeur observée |
|---|---|
| Outil exécuté | classify_fashion_corner |
| Univers | Wardrobe Studio |
| Top-1 | Outerwear Lab — 0.31137715568382995 |
| Top-2 | Knit & Tops — 0.2558694444216248 |
| Marge | 0.05550771126220516 |
| Ambiguïté | false |
| Statut de classification | predicted_unverified |
| Appartenance à la taxonomie | unverified |
| Enregistrement permis | false |

Une seule photographie réelle a été utilisée. Les tests ambigus, les doublons
et les refus emploient des données synthétiques clairement identifiées, sans
mesure de précision du modèle sur les 15 corners.

## Tests et contrôles

Validation regroupée : **99 réussis, 0 échoué, 0 ignoré**. Elle comprend :

- 23 cas phase 2, dont une intégration CLIP réelle via LangGraph ;
- les tests phase 1 et trois intégrations réelles de phase 1 ;
- les tests vision, attributs, fondations et expérimentation des prompts ;
- trois contrôles existants ciblés sur les contrats d'identité et le modèle Groq.

Les tests phase 2 interdisent explicitement l'ouverture des services SQLite,
mémoire SQLite et Qdrant ainsi que la construction d'un QdrantClient. Le graphe
utilise `InMemorySaver` ; les dépôts de dressing et de vecteurs sont simulés.
Les états, outils, sérialisation et exécution LangGraph sont réels.

Les tests historiques qui créent des collections Qdrant temporaires ne sont pas
relancés afin de respecter l'interdiction de créer une collection dans cette
phase. L'assertion de leur registre a néanmoins été mise à jour.

Lors de la validation regroupée, les empreintes SHA-256 de 13 fichiers de stockage
SQLite/Qdrant des espaces API et CLI BO1 ont été comparées avant/après : inchangées.
Aucun schéma, table, collection, endpoint ou composant React n'est modifié.

## Reproduire la démonstration depuis PowerShell

Depuis la racine du dépôt :

```powershell
$env:HF_HUB_OFFLINE = "1"
$env:TRANSFORMERS_OFFLINE = "1"
$env:BO1_RUN_FASHION_AGENT_INTEGRATION = "1"
& .\ai\bo1_aya\bo1_aya_venv\Scripts\python.exe -B -m pytest ai/bo1_aya/bo1_aya_test_fashion_agent.py::test_real_local_fashion_classification_through_aya_without_stores_or_groq -v -s -p no:cacheprovider
```

Le résultat porte le marqueur explicite
`REAL_CLIP_REAL_LANGGRAPH_SIMULATED_LLM`. Aucun secret n'est nécessaire.

## Limites

Pas de persistance métier ni affichage React des corners ; pas de confirmation
de rangement exécutable ; pas de détection fiable des produits inconnus ; pas
d'évaluation du raisonnement Groq réel. Les métadonnées de classification restent
des propositions et ne remplacent jamais `shirt`, `jacket` ou `jeans`.
