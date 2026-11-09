# Architecture BO6 / DSO6

Image générée avec l’outil imagegen intégré. Schéma logique : les services associés ne sont pas tous hébergés dans le processus FastAPI.

## Prompt initial

Use case: infographic-diagram.
Create a polished French architecture diagram for a university presentation, landscape 16:9, high resolution, large extremely legible typography, white background, burgundy headings, teal accents, light grey rounded cards, restrained flat line icons. Simple and calm, no decorative clothing photos, no fake logos. The audience is a student and professor; show only the following system, with generous spacing and short labels. Render all French accents correctly.

Title at top: "DressMe — BO6 / DSO6"
Subtitle: "Life & Style Planner"

Composition: three zones across the image. Left small user interface zone; large central backend zone; right small storage zone.
LEFT: card "Interface React" with small person / screen icon, subtitle "Saisir une demande • Voir les résultats". A small pill below reads "Événement • Semaine • Valise • Plan B".
CENTER: a large pale rounded boundary titled "Backend FastAPI · Python". At the top INSIDE this boundary show a small box "n8n" with subtitle "Coordonne les deux étapes". Below it draw two side-by-side agent cards with ONE simple rightward arrow from the first to the second, labelled "contexte préparé". First card: "1. Agent Contexte" / "Comprendre la demande". Second card: "2. Agent Planification" / "Construire et expliquer le plan". Two thin downward arrows from n8n point to the two agent cards; label them collectively "appels aux agents". IMPORTANT the agent cards must clearly be inside the FastAPI boundary: n8n coordinates HTTP calls, agents execute in Python/FastAPI.
Under the two agents, INSIDE the large boundary, put their tools in two aligned small grouped cards, with short vertical connectors from each agent:
Under Contexte: heading "Outils de contexte"; two lines "Open-Meteo · météo" and "RAG : E5 + Qdrant · conseils".
Under Planification: heading "Outils de planification"; two lines "CLIP · images et styles" and "Python + OR-Tools · classement et optimisation".
Below both agent/tool columns, INSIDE the backend boundary, a shared horizontal card: "Ollama · Qwen2.5:3b" / "Modèle de langage partagé par les deux agents". Use two discreet dotted connectors up to the agent cards, no crossing important arrows; or a simple bracket connecting both agents to this shared model. The LLM is for interpretation/explanation, OR-Tools performs optimisation.
At bottom of the backend boundary, small input badge "Données d’entrée : garde-robe et tenues de démonstration". Do NOT show BO1 or BO2 services as connected.
RIGHT: cylinder/card "PostgreSQL" / "Plans • Sélections • Historique".
Between LEFT interface card and CENTER FastAPI boundary draw one clear bidirectional arrow labelled "Demande / Résultat".
Between CENTER FastAPI boundary and RIGHT PostgreSQL card draw one clear bidirectional arrow labelled "Enregistrer / Relire".
Do NOT connect React directly to PostgreSQL. No arrow from n8n straight to database. Do not imply everything is in Docker.
Small bottom footer outside the zones: "Services locaux via Docker : n8n, Ollama, Qdrant, PostgreSQL. Open-Meteo : service externe."
Keep diagram understandable, not over-technical: no ports, no JSON, no dimensions, no endpoints, no complex network symbols. Do not add extra components or features. Accurate spelling is essential.

## Correction finale

Edit the architecture diagram just generated. Preserve its clear layout, colors, all components and French text, and all arrows. Make one important technical clarification: the large center outline is a logical group of BO6 services, not a single FastAPI process. Replace the large heading "Backend FastAPI · Python" with "Traitement BO6 / DSO6" and immediately below add a readable subtitle "API FastAPI (Python) et services associés". Above or within the two agent cards add a discreet shared label "Agents exécutés dans FastAPI". This clarifies that n8n, Ollama and Qdrant are separate services used by FastAPI, not embedded inside the Python process. Keep all labels readable, enlarge the overall center group if necessary but preserve landscape and generous whitespace. No other changes.

