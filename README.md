# DressMe-AI

## Overview

DressMe-AI is an integrated fashion application combining wardrobe management, personal styling, color analysis, smart shopping, visual fashion discovery, and outfit planning. A shared React frontend exposes the six business objectives, while their APIs and AI pipelines remain independently deployable. Local files, SQLite, PostgreSQL, Qdrant, model assets, and optional external services are used according to each objective.

## Main Modules

| BO | Module | Main Role |
| --- | --- | --- |
| BO1 | Smart Wardrobe Management | Manage garments, analyze wardrobe images, search similar items, and optionally generate 3D previews |
| BO2 | AI Personal Stylist | Retrieve garments, maintain stylist conversations, recommend outfits, and manage favorites |
| BO3 | Personal Color Analysis | Analyze facial and hair colors, build a color profile, retrieve similar profiles, and optionally request hair previews |
| BO4 | Smart Shopping | Analyze candidate products, compare outfits, and provide budget and compatibility guidance |
| BO5 | Visual Fashion Discovery | Search a local catalogue with text, images, filters, and multi-garment detection |
| BO6 | Smart Outfit Planning | Plan outfits for events or weeks using weather, constraints, retrieval, agents, and optimization |

## Architecture

The frontend is a React/Vite application with client-side navigation. The backend is a set of FastAPI applications rather than one mandatory monolithic process:

- BO1 runs the Aya wardrobe API on port `8761`.
- BO2, BO3, BO4, and BO5 have independent services on ports `8762`–`8765`.
- BO6 uses the planner API on port `8000`.
- Vite proxies `/api/bo2`, `/color-analysis`, `/api/discovery`, and general `/api` requests to the corresponding local services.
- AI components include LangGraph agents, LLM providers, CLIP/FashionCLIP vision, face analysis, embeddings, Qdrant retrieval, and OR-Tools optimization where applicable.
- Storage is service-specific. The integration does not imply shared databases, automatic BO-to-BO synchronization, or one common Python environment.

```mermaid
flowchart LR
    U[User] --> F[React + Vite frontend :8443]
    F --> B1[BO1 Aya API :8761]
    F --> B2[BO2 Stylist API :8762]
    F --> B3[BO3 Color API :8763]
    F --> B4[BO4 Shopping API :8764]
    F --> B5[BO5 Discovery API :8765]
    F --> B6[BO6 Planner API :8000]
    B1 --> S1[SQLite + local Qdrant]
    B2 --> S2[Qdrant + local JSON]
    B3 --> S3[Qdrant + optional HairCLIP]
    B4 --> S4[Qdrant + local BO4 storage]
    B5 --> S5[Local catalogue/files + Qdrant]
    B6 --> S6[(PostgreSQL or SQLite)]
    B6 --> R[RAG / CLIP / Ollama]
    B6 --> N[n8n optional]
    B6 --> W[Open-Meteo]
```

## Technologies

### Frontend

- React 19 and React DOM
- TypeScript 5.7
- Vite 8 and `@vitejs/plugin-react`
- Tailwind CSS 4
- Three.js 0.186, React Three Fiber, and Drei for BO1 3D views
- Lucide React

### Backend

- Python
- FastAPI
- Uvicorn
- Pydantic and `pydantic-settings`
- SQLAlchemy, asyncpg, aiosqlite, and Alembic
- HTTPX, Requests, Pillow, OpenCV, NumPy, Pandas, and scikit-learn
- OR-Tools

### AI / Machine Learning

- PyTorch and TorchVision
- Hugging Face Transformers
- `openai/clip-vit-base-patch32` for shared CLIP image/text embeddings
- `patrickjohncyh/fashion-clip` for BO5 FashionCLIP embeddings
- `IDEA-Research/grounding-dino-tiny` for BO5 garment detection
- `vivym/face-parsing-bisenet` for optional BO3 face parsing
- MediaPipe Face Mesh for optional BO3 landmarks
- Sentence Transformers, including `sentence-transformers/all-MiniLM-L6-v2` and `intfloat/multilingual-e5-small`
- Project-trained or fitted centroid/classification heads where documented
- Rule-based scoring, compatibility heuristics, and optimization logic in addition to ML models

### Generative AI / Agents / RAG

- LangGraph and LangChain components
- Groq integrations for BO1, BO2, BO3, and optional BO4 provider paths
- Ollama for the BO6 local agent runtime
- Qdrant-backed vector retrieval
- E5 embeddings for BO6 knowledge retrieval
- BO6 bounded agents that call validated application tools; the agents do not replace the planner's Python calculations

### Data / Storage

- Qdrant local storage or Qdrant Cloud, depending on the service configuration
- PostgreSQL for the full BO6 deployment
- SQLite for BO1 data and BO6 offline development
- JSON files for BO2 favorites and Style DNA
- Local image, catalogue, model-cache, and generated-asset directories

### Automation / External Services

- n8n for the full BO6 planner executor
- Hugging Face datasets/model downloads
- Open-Meteo geocoding and forecast APIs for BO6 weather context
- Optional HairCLIP HTTP service for BO3 hair previews
- Optional Groq API access
- Optional external BO1 3D assets and V5/V9 runtime dependencies

## Models & AI Components by BO

| BO | Models / AI Components | Role |
| --- | --- | --- |
| BO1 | Local BO1 CLIP export; Groq model `openai/gpt-oss-120b`; LangGraph tools; optional TripoSR V5/V9 assets | Garment analysis, visual/text retrieval, Aya chat, and optional 3D reconstruction. The CLIP export and 3D weights are external/local prerequisites, not guaranteed repository assets. |
| BO2 | `openai/clip-vit-base-patch32` shared 512-dimensional CLIP embeddings; Groq `openai/gpt-oss-120b` with `openai/gpt-oss-20b` fallback; LangGraph; Qdrant | Garment retrieval and stylist tool calling. Retrieval uses vector similarity and catalogue filters. Development VTO can use the documented deterministic mock mode. |
| BO3 | `openai/clip-vit-base-patch32` 512-dimensional image profiles; `sentence-transformers/all-MiniLM-L6-v2` 384-dimensional profile embeddings; BiSeNet; optional MediaPipe; optional HairCLIP service; optional Groq `llama-3.1-8b-instant`; Qdrant | Face/hair region analysis, profile similarity, palette generation, structured reasoning, and optional hair previews. Geometric fallbacks exist when optional components are unavailable. |
| BO4 | `openai/clip-vit-base-patch32`; local compatibility/ranking logic; Qdrant; optional Groq tool-calling provider | Product image analysis, visual indexing, comparison, and shopping guidance. The local provider is a deterministic technical tool driver, not a cloud LLM. No fixed BO4 Groq model name is asserted because the repository reads it from configuration. |
| BO5 | FashionCLIP `patrickjohncyh/fashion-clip` (revision `7e3ba62ce16b379a1ab479346b66f192e76f51b7`); Grounding DINO Tiny `IDEA-Research/grounding-dino-tiny` (revision `a2bb814dd30d776dcf7e30523b00659f4f141c71`); trained catalogue type head; Fashionpedia-trained heads; Qdrant | Text/image retrieval, garment detection, type/style suggestions, and catalogue filtering. FashionCLIP and Grounding DINO remain pretrained; the type and real-photo heads are project-trained or fitted components and are not general accuracy guarantees. |
| BO6 | Ollama model `qwen2.5:3b`; E5 `intfloat/multilingual-e5-small` (384 dimensions); `openai/clip-vit-base-patch32` (512 dimensions); OR-Tools CP-SAT; n8n optional | Weather/context retrieval, visual scoring, controlled explanations, and constraint-based outfit or packing plans. The solver and ranking are explicit heuristics/optimization, not learned outfit-quality metrics. |

## BO Details

### BO1 — Smart Wardrobe Management

Main capabilities:

- Store and browse garments, wardrobe insights, Fashion Rooms, and a separate My 3D Closet.
- Analyze uploaded garment images, confirm attributes, search by text/image, and inspect similar or duplicate candidates.
- Use Aya chat and optional 3D Studio reconstruction.

Technologies and models:

- FastAPI API on `127.0.0.1:8761`, SQLite, and local Qdrant storage.
- Local BO1 CLIP export for analysis and retrieval.
- Groq plus LangGraph for Aya chat when configured.
- TripoSR V5/V9 and associated assets are optional, heavyweight, and not supplied by the repository.

### BO2 — AI Personal Stylist

Main capabilities:

- Multi-turn stylist chat and structured outfit recommendations.
- Qdrant catalogue search with production, pilot, and hybrid modes.
- Favorites, Style DNA, and development VTO behavior.

Technologies and models:

- Isolated FastAPI service on port `8762`.
- CLIP 512-dimensional vectors, Qdrant, LangGraph, and Groq tool calling.
- Favorites and Style DNA use BO2-local JSON files.
- VTO defaults to or can be explicitly configured for a mock/development mode.

### BO3 — Personal Color Analysis

Main capabilities:

- Upload an image, validate capture quality, analyze facial regions, and produce a palette.
- Retrieve similar color profiles and resolve palette names to HEX values.
- Optionally request HairCLIP previews.

Technologies and models:

- Independent FastAPI service on port `8763`.
- CLIP image profiles, MiniLM profile embeddings, BiSeNet, and optional MediaPipe.
- Qdrant retrieval, optional Groq reasoning, and local fallback paths.

### BO4 — Smart Shopping

Main capabilities:

- Import or upload candidate products.
- Run image identification, outfit evaluation, comparison, and type-aware Studio flows.
- Apply budget and compatibility policies without treating similarity as purchase probability.

Technologies and models:

- FastAPI service on port `8764`.
- CLIP and Qdrant visual retrieval, local ranking/compatibility logic, and optional Groq with explicit server permission and consent.
- Polyvore data and optional model assets require authorized local access.

### BO5 — Visual Fashion Discovery

Main capabilities:

- Search a local catalogue by text, image, or mixed query.
- Detect multiple garments in inspiration images and search selected pieces.
- Edit product colours and run local catalogue colour audits.

Technologies and models:

- FastAPI service on port `8765`.
- FashionCLIP embeddings and Qdrant cosine search.
- Grounding DINO Tiny detection, heuristic colour processing, and trained/fitted catalogue and Fashionpedia heads.
- The Ashraq catalogue import and model downloads are optional runtime preparation steps.

### BO6 — Smart Outfit Planning

Main capabilities:

- Plan event, week, and packing modes from a catalogue snapshot.
- Apply occasion, weather, availability, preference, variety, and repair constraints.
- Export plans and evidence; revise or repair completed plans.

Technologies and models:

- FastAPI service on port `8000`.
- PostgreSQL plus Docker Compose for the full mode, or isolated SQLite offline development mode.
- OR-Tools CP-SAT, optional CLIP visual scores, E5/Qdrant RAG, Ollama agents, and optional n8n execution.
- Open-Meteo is used for forecast context when manual weather is not supplied.

## Project Structure

```text
ai/          BO-specific AI logic, agents, embeddings, retrieval, vision, and recommendations
backend/     FastAPI applications, BO APIs, planner, services, and schemas
frontend/    React/Vite application and BO pages
data/        Catalogue, contracts, evaluation queries, and planner knowledge
models/      Optional/local model caches and fitted model artefacts
qdrant_storage/ Local Qdrant storage used by local pipelines
scripts/     Setup, ingestion, training, checks, and test helpers
tests/       Shared backend and integration tests
docs/        Repository documentation
prompts/     BO6 agent prompts and prompt documentation
workflows/   n8n workflow files
```

The `ai/` tree contains the intelligent logic: RAG, agents, embeddings, retrieval, computer vision, recommendation logic, and BO-specific AI pipelines.

## Installation

### Prerequisites

- Node.js 22.12+ or 24; the integration guide was validated with Node 24.20.0.
- Python 3.12.
- Docker and Docker Compose for the full BO6 PostgreSQL/Qdrant/Ollama/n8n setup.
- Model weights, datasets, and external credentials only when the selected BO requires them.

Create local configuration without committing secrets:

```powershell
.\scripts\bootstrap.ps1
```

Install the shared backend environment:

```powershell
py -3.12 -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
```

The repository intentionally provides BO-specific environments because dependencies conflict:

```powershell
py -3.12 -m venv .venv-bo1
.\.venv-bo1\Scripts\python.exe -m pip install -r requirements-bo1-local.txt

py -3.12 -m venv .venv-bo2
.\.venv-bo2\Scripts\python.exe -m pip install -r requirements-bo2-runtime.txt

py -3.12 -m venv .venv-bo3
.\.venv-bo3\Scripts\python.exe -m pip install -r requirements-bo3.txt

py -3.12 -m venv .venv-bo4
.\.venv-bo4\Scripts\python.exe -m pip install -r requirements-bo4.txt

py -3.12 -m venv .venv-bo5
.\.venv-bo5\Scripts\python.exe -m pip install -r requirements-bo5.txt
```

`requirements-ai.txt` contains the optional AI/RAG additions used by the shared/full environment. `requirements-bo5-training.txt` is for the documented BO5 Fashionpedia training workflow. BO1 3D dependencies and model exports are separate optional prerequisites. Downloaded models may be required on first use; the repository does not guarantee that weights or datasets are present.

Install the frontend:

```powershell
npm.cmd --prefix frontend ci
```

## Running the Project

Start only the services required by the routes you want to use. Run each command in a separate terminal from the repository root.

| Service | Port | Command |
| --- | ---: | --- |
| Frontend | 8443 | `npm.cmd --prefix frontend run dev -- --host localhost --port 8443` |
| BO1 wardrobe | 8761 | `.\.venv-bo1\Scripts\python.exe -m ai.bo1_aya.bo1_aya_api_server` |
| BO2 stylist | 8762 | `.\.venv-bo2\Scripts\python.exe -m uvicorn backend.app.bo2_main:app --host 127.0.0.1 --port 8762` |
| BO3 colors | 8763 | `.\.venv-bo3\Scripts\python.exe -m uvicorn backend.app.bo3_main:app --host 127.0.0.1 --port 8763` |
| BO4 shopping | 8764 | `.\.venv-bo4\Scripts\python.exe -m uvicorn ai.agents.bo4_farah_smart_shopping.bo4_farah_api:app --host 127.0.0.1 --port 8764 --no-access-log` |
| BO5 discovery | 8765 | `.\.venv-bo5\Scripts\python.exe -m uvicorn backend.app.bo5_main:app --host 127.0.0.1 --port 8765` |
| BO6 planner, offline | 8000 | `.\scripts\start-backend.ps1 -DevelopmentOnly` |
| BO6 planner, configured | 8000 | `.\.venv\Scripts\python.exe -m uvicorn backend.app.main:app --host 0.0.0.0 --port 8000 --workers 1` |

For BO6 full mode, configure `.env`, start the services in `compose.yaml`, import the workflow under `workflows/bo6-planner.json` into n8n, and use the configured PostgreSQL/Qdrant/Ollama/n8n endpoints. The offline command deliberately disables AI and uses SQLite; it is not equivalent to the full mode.

## Application Routes

| BO | Frontend route | Main service |
| --- | --- | --- |
| BO1 | `/wardrobe` | `127.0.0.1:8761/api/bo1-aya` |
| BO1 | `/my-3d-closet` | BO1 service |
| BO2 | `/stylist` | `127.0.0.1:8762/api/bo2` |
| BO2 | `/saved` | BO2 favorites service |
| BO3 | `/colors` | `127.0.0.1:8763/color-analysis` |
| BO4 | `/shopping` | `127.0.0.1:8764/bo4` |
| BO5 | `/discover` | `127.0.0.1:8765/api/discovery` |
| BO6 | `/planner` | `127.0.0.1:8000/api/planner` |

Open `http://localhost:8443` after starting the frontend. The frontend redirects `/` to `/wardrobe`.

## RAG & AI Flow

Where a BO uses retrieval or AI, the general pattern is:

```text
User input
  -> validation and preprocessing
  -> embedding and/or vision analysis
  -> Qdrant retrieval or catalogue filtering
  -> RAG, agent, recommendation, or optimization logic
  -> structured result and UI explanation
```

- BO1 uses CLIP retrieval and an optional LangGraph/Groq stylist agent; its 3D pipeline is separate and optional.
- BO2 uses CLIP vector retrieval, Qdrant filters, and a LangGraph/Groq stylist agent.
- BO3 uses computer vision, CLIP/MiniLM profile representations, optional Qdrant profile retrieval, and optional LLM reasoning.
- BO4 uses local CLIP/Qdrant analysis and compatibility logic; Groq is optional and consent-gated.
- BO5 uses FashionCLIP, Grounding DINO, local heuristics, fitted heads, and Qdrant catalogue search. It is not a general RAG pipeline.
- BO6 uses E5/Qdrant RAG, optional CLIP visual scoring, bounded Ollama agents, weather retrieval, and OR-Tools CP-SAT optimization. n8n is an optional execution layer in full mode.

## Datasets

- `ashraq/fashion-product-images-small`: optional BO2/BO5 catalogue import source.
- Fashionpedia: documented BO5 real-photo training and evaluation source; the trained heads use frozen FashionCLIP embeddings.
- Polyvore-derived BO4 data: authorized local development/reference data for compatibility flows; it is not assumed to be present.
- `data/catalogs/products.json` and `data/knowledge/planner_cards.json`: repository-local BO6/demo catalogue and planner knowledge.

Dataset access, licensing, availability, and local preparation are prerequisites for the associated workflows. No dataset size or model-quality metric is implied by this list.

## Validation / Testing

Run the relevant checks from the repository root:

```powershell
python -m pytest -q
npm.cmd --prefix frontend run typecheck
npm.cmd --prefix frontend run build
```

BO1 also documents dedicated Python API/storage/retrieval tests and Node-based frontend tests in `ai/bo1_aya/bo1_aya_README_INTEGRATION.md`. BO5 documents its training/evaluation commands in `BO5_REAL_PHOTO_TRAINING.md`. Tests that use deterministic encoders, simulated agents, mock VTO, or offline services validate software behavior; they are not model-accuracy measurements.

## Limitations

- Several capabilities require external APIs or credentials, including Groq, Open-Meteo, optional HairCLIP, and optional Qdrant Cloud.
- Local vision, CLIP, FashionCLIP, Grounding DINO, face parsing, and 3D assets can be large and may require first-use downloads, authorized weights, CPU time, or compatible hardware.
- BO environments are intentionally separate because dependency versions conflict.
- BO6 full mode may require Docker, PostgreSQL, Qdrant, Ollama, n8n, an imported workflow, and matching `.env` configuration.
- BO1 3D generation, BO2 VTO, BO3 HairCLIP, and parts of BO4 are optional or mock/development-capable.
- Missing models, datasets, credentials, or services are surfaced as unavailable or fallback paths; the application does not fabricate successful analysis.
- Similarity scores, heuristic compatibility values, and planner scores are not probabilities, purchase guarantees, or general fashion-quality metrics.
