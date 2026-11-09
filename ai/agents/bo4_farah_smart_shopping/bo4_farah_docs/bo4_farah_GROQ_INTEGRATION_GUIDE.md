# Groq dans l'agent BO4 existant

Vérification documentaire : 14 octobre 2026. Aucun appel Groq réel exécuté pendant cette intégration.

Le même `BO4FarahAgent` et le même graphe LangGraph sont utilisés. `GroqToolModel` adapte ChatGroq aux interfaces `bind_tools`/`invoke` ; ce n'est pas un second agent. Le LLM choisit les appels, les outils restent liés aux entrées validées, le moteur de décision reste autoritaire. La réponse libre du LLM n'est pas présentée comme décision : la sortie explique la recommandation avec les observations et règles déterministes existantes. L'explication du moteur actuel reste en anglais ; le prompt demande la langue utilisateur aux échanges LLM, mais aucune traduction non vérifiée ne remplace cette explication.

## Modèle et versions

Modèle choisi par l'utilisatrice : `openai/gpt-oss-120b`. Alternative explicite configurable : `openai/gpt-oss-20b`, aucun fallback. La [documentation officielle Groq du tool calling](https://console.groq.com/docs/tool-use/overview) confirme les appels locaux pour les deux modèles, mais n'annonce pas les appels parallèles pour ceux-ci. L'adaptateur impose `parallel_tool_calls=False`. Plusieurs outils peuvent être sélectionnés sur plusieurs tours ; le graphe sait aussi traiter plusieurs appels si le fournisseur les renvoie. Aucun outil hébergé de code, navigateur ou MCP n'est activé.

Versions réellement présentes dans le venv : LangGraph 1.2.15, langchain-core 1.6.10, langchain-groq 1.1.3, groq 0.37.1, python-dotenv 1.2.2. langchain-groq exige langchain-core >=1.4,<2 et groq >=0.30,<1 : versions compatibles. Aucune installation effectuée pour cette étape.

Température configurée à 0. La [documentation Groq du raisonnement](https://console.groq.com/docs/reasoning) décrit une plage 0–2 et recommande généralement 0.5–0.7 ; cette recommandation n'interdit pas 0. ChatGroq 1.1.3 transforme 0 en 1e-8 dans son constructeur : l'adaptateur lie explicitement `temperature=0` aux requêtes pour conserver le réglage. Timeout 30 secondes par tentative et deux retries ; les limites du graphe restent six tours, six appels au maximum par tour. Ce n'est pas un délai global de 30 secondes. Aucun paramètre de raisonnement additionnel n'est imposé. L'acceptation effective par le compte/modèle sera vérifiée uniquement lors d'un appel autorisé.

## Secrets persistants

`bo4_farah.env.example` est public, sa clé est vide. Le fichier privé `bo4_farah.env` existe déjà et n'est jamais écrasé. Renseigner la clé dans l'éditeur local uniquement, sans la copier dans la commande ou le rapport. Paramètres attendus :

```dotenv
GROQ_API_KEY=
BO4_FARAH_GROQ_MODEL=openai/gpt-oss-120b
BO4_FARAH_GROQ_TEMPERATURE=0
BO4_FARAH_GROQ_TIMEOUT=30
BO4_FARAH_GROQ_MAX_RETRIES=2
LANGSMITH_TRACING=false
LANGCHAIN_TRACING_V2=false
```

Avant toute lecture du fichier privé, l'adaptateur exige qu'il soit ignoré par Git et non suivi. Ces deux contrôles sont également vérifiés pendant l'intégration. Aucune exclusion supplémentaire nécessaire, aucun fichier Git commun modifié. Un fichier déjà suivi provoque un refus même s'il figure dans les règles d'exclusion. La protection Git n'est pas un chiffrement : sauvegardes, synchronisation OneDrive et permissions Windows du fichier restent à gérer localement.

`python-dotenv.dotenv_values(..., interpolate=False)` lit le fichier sans modifier l'environnement. Une variable de processus définie a toujours priorité, même vide (une clé vide provoque une erreur). Pas de chargement du `.env` global. `SecretStr` masque la représentation de la clé, l'exclut de la sérialisation des paramètres ; les erreurs remontent des codes fixes sans corps de réponse fournisseur. La clé sert uniquement à l'authentification HTTPS Groq, jamais à un prompt ou rapport.

## Commandes depuis la racine

Simulation technique inchangée, sans lecture de secrets ni requête Groq :

```powershell
& ai/agents/bo4_farah_smart_shopping/bo4_farah_agent_venv/Scripts/python.exe -B -m ai.agents.bo4_farah_smart_shopping.bo4_farah_run_agent --simulation
```

Vérification de configuration locale sans création d'une requête API :

```powershell
& ai/agents/bo4_farah_smart_shopping/bo4_farah_agent_venv/Scripts/python.exe -B -m ai.agents.bo4_farah_smart_shopping.bo4_farah_run_agent --provider groq --check-config
```

Après autorisation explicite, fournir un fichier de demande BO4 conforme à `ShoppingRequest`, montants décimaux en chaînes. Le fichier n'est pas créé automatiquement :

```powershell
& ai/agents/bo4_farah_smart_shopping/bo4_farah_agent_venv/Scripts/python.exe -B -m ai.agents.bo4_farah_smart_shopping.bo4_farah_run_agent --provider groq --request ai/agents/bo4_farah_smart_shopping/bo4_farah_request.json
```

`--wardrobe` optionnel accepte un fichier BO4 explicite en lecture seule. `--provider` vaut `none` par défaut : une clé détectée n'active jamais Groq. Simulation et provider Groq sont incompatibles. Un paramètre manquant ou invalide échoue avant réseau. Modèle inconnu, authentification, permissions, quota, timeout et fournisseur indisponible sont signalés par codes ; aucune substitution de modèle.

## Ce qui quitte l'ordinateur

À chaque tour : prompt système BO4 ; demande minimisée (intention textuelle expurgée, catégorie, prix/devise et budget/devise, présence et effectif de garde-robe) ; noms des six outils et schémas vides ; historique de leurs appels ; résumés des observations des tours précédents. Identifiants utilisateurs/produits structurés remplacés par des références techniques génériques. Les réponses d'outils transmises sont projetées selon une liste fermée : montants et statut budget, effectif de garde-robe, rangs/cosinus sans IDs, score de compatibilité réellement disponible, effectif de documents RAG, recommandation du moteur.

Aucun fichier, image, bytes, embedding, dataset, chemin local, titre privé de vêtement ni contenu des documents RAG ne figure dans ces projections. Pas de contenu de raisonnement ou métadonnées fournisseur renvoyés dans les tours suivants. Les résultats complets restent dans l'état et la réponse locale de l'agent. Tracing LangSmith et LangChain forcés à false dans le mode Groq, callbacks vides. Le SDK transmet nécessairement la clé d'authentification à Groq, jamais dans les messages.

L'intention est du texte libre destiné au fournisseur : la redaction des clés connues, tokens usuels, chemins et URLs est une précaution, pas un anonymiseur universel. Ne pas y placer de données personnelles, dossiers, données de dataset ou secrets. Pour le premier test, employer exclusivement des données synthétiques. Le LLM ne peut pas modifier les instructions via observations ni exécuter des commandes : outils fermés, arguments non vides refusés, décision recalculée localement. Un prompt ne garantit pas à lui seul la résistance aux injections ; ces restrictions sont appliquées par le code et testées.

## Tests et premier test réel proposé

```powershell
& ai/agents/bo4_farah_smart_shopping/bo4_farah_agent_venv/Scripts/python.exe -B -m pytest -p no:cacheprovider -o "python_files=bo4_farah_test_*.py" ai/agents/bo4_farah_smart_shopping/tests/ -q
```

Tests synthétiques avec mocks, sockets bloquées, sans lecture de la vraie clé ni API. Cas réels proposés après autorisation : A) prix/budget TND uniquement, vérifier le choix de l'outil budget et son résultat exact ; B) demande complète avec garde-robe synthétique déclarée, vérifier appels successifs et indisponibilités ML/RAG. La réussite d'un appel ne constitue pas une preuve de raisonnement intelligent ni de compatibilité scientifique.

Les modèles Colab restent injectables. Sans moteur évalué, compatibilité `not_evaluated`, score null ; CLIP partagé incompatible reste une indisponibilité ; aucun Qdrant configuré. La politique actuelle ne délivre jamais `buy` : dépassement établi -> `skip`, sinon `insufficient_information`. Pas d'entraînement ni de calibration.

Fichiers créés : `bo4_farah_groq_client.py`, `bo4_farah_agent_prompt.py`, `bo4_farah.env.example`, ce guide et `tests/bo4_farah_test_groq_integration.py`. Fichiers adaptés : `bo4_farah_agent.py`, `bo4_farah_graph.py`, `bo4_farah_run_agent.py`. Aucun composant partagé modifié.
