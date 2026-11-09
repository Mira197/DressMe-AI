# BO4 Farah — fondations du Smart Shopping Agent

## Responsabilité et frontières

BO4 aide à évaluer un achat qui complète la garde-robe et respecte le budget.
L'objectif scientifique est de confronter la similarité visuelle et la compatibilité
avec la garde-robe. Cette étape définit uniquement les contrats logiciels : aucun
modèle, score, recommandation automatique, graphe ou système RAG n'est exécuté.

Tout le code BO4 réside dans `ai/agents/bo4_farah_smart_shopping/`.
Les autres BO, le backend, le frontend, la vision commune, le RAG commun et la
configuration globale restent sous la responsabilité de leurs propriétaires.
BO4 pourra consommer leurs interfaces, sans modifier leurs implémentations.
Il ne gère ni l'inventaire de la garde-robe ni les achats effectifs.

## Fichiers

| Fichier | Rôle |
| --- | --- |
| `bo4_farah_config.py` | Configuration Pydantic Settings, indépendante et instanciée explicitement. |
| `bo4_farah_schemas.py` | Contrats validés pour produit, garde-robe, budget, requête et décision. |
| `bo4_farah_state.py` | État `TypedDict`, traces d'outils et fabrique d'état indépendante par exécution. |
| `tests/bo4_farah_test_foundations.py` | Tests hors ligne des contraintes et de l'absence d'accès à l'infrastructure. |
| `bo4_farah_README.md` | Périmètre, choix techniques et interfaces futures. |

Les packages namespace Python permettent ces imports sans créer de `__init__.py`.
Exécuter depuis la racine du dépôt pour résoudre le namespace `ai`.

## Configuration et isolation RAG

`BO4FarahSettings()` lit les variables du processus portant exactement les noms
des champs. Aucun objet de configuration n'est créé à l'import. Les valeurs sont :

| Variable | Valeur par défaut |
| --- | --- |
| `BO4_AGENT_NAME` | `bo4_farah_smart_shopping` |
| `BO4_QDRANT_COLLECTION` | `dressme_bo4_farah_shopping_knowledge` |
| `QDRANT_URL` | `None` |
| `QDRANT_API_KEY` | `None`, protégée par `SecretStr` si fournie |
| `BO4_CLIP_MODEL_NAME` | `openai/clip-vit-base-patch32` |
| `BO4_SIMILARITY_THRESHOLD` | `0.85`, paramètre initial à calibrer |

La lecture automatique de `.env` est désactivée pour éviter de dépendre du
répertoire courant. Si nécessaire, l'appelant peut utiliser
`BO4FarahSettings(_env_file=".env")` depuis la racine ; les variables du processus
restent prioritaires. Les champs globaux non utilisés sont ignorés. Ni URL ni clé
ne sont nécessaires à la validation des données ou à la construction d'état.
Aucun secret du dépôt n'est copié dans BO4.

Le nom de collection est un `Literal` et la configuration est immuable : toute
tentative de sélectionner une autre collection échoue. C'est une isolation
logique de configuration, pas une restriction des permissions du serveur Qdrant.
Le futur adaptateur BO4 devra encapsuler le client et utiliser cette collection
pour toutes ses opérations, sans accepter un nom de collection fourni par
l'appelant. Il devra traiter une collection absente explicitement. Aucune
création, ingestion, suppression, réinitialisation ou recréation n'est présente
ici. Les opérations destructives futures nécessiteront une validation explicite.

Le client commun n'est pas importé : il construit un client à l'import et charge
la configuration backend, qui exige aussi `DATABASE_URL`. La configuration BO4
réutilise les noms d'environnement existants sans cette dépendance.

## Contrats et justification

Pydantic 2 interdit les champs supplémentaires et valide aussi les affectations.
Les identifiants et textes renseignés sont des chaînes non vides. Les images sont
des chemins ou références opaques : les contrats ne lisent aucun fichier et ne
téléchargent rien. Les catégories, couleurs et styles restent des textes tant
qu'une taxonomie partagée n'a pas été validée.

Les montants sont des `Decimal` finis et positifs ou nuls. Fournir un `Decimal`
ou une chaîne décimale, par exemple `"19.990"` ; les flottants, booléens et entiers
bruts sont rejetés. Cela préserve les décimales lors des échanges JSON et évite
les erreurs binaires de calcul. Aucun arrondi universel à deux décimales n'est
imposé, notamment pour le TND. La devise suit la forme de trois lettres majuscules
de type ISO 4217 ; ce contrat ne valide pas un registre complet de devises.
Un montant peut être connu sans sa devise : le futur scoring devra alors demander
l'information manquante. Il ne devra comparer que des montants de même devise,
sans inventer de conversion ni traiter un budget nul comme un diviseur valide.

Les scores et la confiance sont finis dans `[0, 1]`, ou `None` s'ils ne sont pas
disponibles. Aucun score n'est produit par ces fondations. La similarité brute
CLIP ou Qdrant n'est pas automatiquement un tel score : une transformation et une
calibration devront être justifiées sur des données évaluées. Le seuil `0.85`
est un choix initial configurable, sans prétention de validation scientifique.

Les recommandations autorisées sont `buy`, `skip`, `consider` et
`insufficient_information`. Une décision exige une explication non vide, mais
n'impose pas de scores artificiels. L'état commence avec `decision=None`.
`wardrobe_items=None` indique une garde-robe indisponible ; `[]` une garde-robe
connue et vide. Les listes de traces vides signifient qu'aucun appel n'a eu lieu.

## État et intégration future

`create_bo4_farah_state(request)` construit un état sans accès externe et copie
les données d'entrée pour éviter les mutations entre exécutions. Les futures
fonctions de nœud pourront recevoir cet état et retourner des mises à jour
partielles. Les résultats d'outils gardent leur identifiant d'appel, arguments,
statut, résultat et erreur ; les étapes peuvent référencer cet identifiant.
Les connaissances récupérées conservent leur source et leur score brut.
`TypedDict` fournit un contrat statique compatible avec un futur `StateGraph`,
sans installer ni importer LangGraph. Il ne valide pas les dictionnaires à
l'exécution ; les données aux frontières doivent passer par Pydantic.
La mutation interne des listes n'est pas validée par Pydantic non plus.

Les listes de traces utilisent pour l'instant la sémantique de remplacement
par défaut : les futurs nœuds séquentiels devront fournir les listes complètes.
Des reducers seront nécessaires si des branches parallèles écrivent ces listes.
Aucune boucle agentique ni stratégie de choix d'outils n'est définie ici.

Le futur point d'entrée indépendant recevra un `ShoppingRequest` et produira un
`ShoppingDecision`. L'orchestrateur commun pourra appeler la même interface ;
BO4 n'importera pas l'orchestrateur. La disponibilité de la garde-robe, les
références utilisateur et les erreurs d'intégration devront être contractuelles.
Ce point d'entrée n'est pas encore implémenté à cette étape.

La vision commune pourra être appelée via `encode_image(image_path)` dans un
futur outil, avec import différé. L'audit confirme un embedding normalisé de
512 dimensions et le modèle `openai/clip-vit-base-patch32`. Le module CLIP
importe Torch et sélectionne son device dès l'import, même si le chargement des
poids est lazy ; aucune fondation BO4 ne l'importe. Un changement de modèle dans
la configuration ne changera pas à lui seul l'encodeur commun : il faudra alors
un adaptateur explicite et une validation de compatibilité des embeddings.

## Tests

Depuis la racine, avec Python disposant de Pydantic 2, Pydantic Settings et pytest :

```powershell
python -B -m pytest -p no:cacheprovider ai/agents/bo4_farah_smart_shopping/tests/bo4_farah_test_foundations.py -q
```

Cette commande évite les fichiers bytecode et le cache pytest. Aucun ajout aux
dépendances globales n'est requis dans l'environnement audité. Les tests nettoient
leurs variables de configuration avec `monkeypatch`. Un sous-processus neuf
interdit les imports Torch, Transformers, vision commune, Qdrant et backend,
ainsi que les connexions réseau, pendant les imports BO4 et la création d'état.
Les valeurs utilisées sont uniquement des fixtures de validation, pas des
résultats attribués à un modèle. Aucun GPU ni serveur Qdrant n'est nécessaire.

## Prochaine étape scientifique

Définir les conventions de scoring, les données d'évaluation et les métriques
avant d'implémenter les outils : distinguer redondance visuelle et complémentarité,
documenter le traitement des données manquantes et du budget, puis calibrer les
seuils. Les interfaces de ces fondations pourront évoluer après cette validation.
