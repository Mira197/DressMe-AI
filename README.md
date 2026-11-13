<div align="center">

# DressMe AI — BO2

### *An Intelligent, Personalized Fashion Recommendation and AI Styling Platform*

**A full-stack AI platform combining CLIP-based visual semantic retrieval, multi-factor outfit scoring, an agentic LangGraph stylist chatbot, and an integrated Virtual Try-On pipeline.**

---

![Python](https://img.shields.io/badge/Python-3.11%2B-3670A0?style=flat&logo=python&logoColor=white)
![FastAPI](https://img.shields.io/badge/FastAPI-0.100%2B-009688?style=flat&logo=fastapi&logoColor=white)
![React](https://img.shields.io/badge/React-19-61DAFB?style=flat&logo=react&logoColor=black)
![TypeScript](https://img.shields.io/badge/TypeScript-5.7-3178C6?style=flat&logo=typescript&logoColor=white)
![LangGraph](https://img.shields.io/badge/LangGraph-Agent-412B4B?style=flat)
![Qdrant](https://img.shields.io/badge/Qdrant-Vector%20DB-DC143C?style=flat)
![CLIP](https://img.shields.io/badge/CLIP-ViT--B%2F32-orange?style=flat)
![Groq](https://img.shields.io/badge/Groq-LLM%20Inference-FF6B35?style=flat)
![Cloudinary](https://img.shields.io/badge/Cloudinary-Image%20CDN-3448C5?style=flat)
![Vite](https://img.shields.io/badge/Vite-8.0-646CFF?style=flat&logo=vite&logoColor=white)

</div>

---

## Table of Contents

1. [Project Overview](#1-project-overview)
2. [System Architecture](#2-system-architecture)
3. [How the Recommendation Engine Works](#3-how-the-recommendation-engine-works)
4. [AI Stylist Chatbot](#4-ai-stylist-chatbot)
5. [Style DNA & User Personalization](#5-style-dna--user-personalization)
6. [Saved Looks & Favorites](#6-saved-looks--favorites)
7. [Virtual Try-On (VTO)](#7-virtual-try-on-vto)
8. [Additional Application Features](#8-additional-application-features)
9. [Dataset Exploration & Preparation](#9-dataset-exploration--preparation)
10. [AI Models & Technology Stack](#10-ai-models--technology-stack)
11. [Project Structure](#11-project-structure)
12. [Installation & Local Setup](#12-installation--local-setup)
13. [Evaluation & Validation](#13-evaluation--validation)
14. [Current Limitations & Roadmap](#14-current-limitations--roadmap)
15. [Academic Context](#15-academic-context)

---

## 1. Project Overview

**DressMe AI — BO2** is an academic AI and Data Science engineering project that solves a common challenge: selecting daily outfits that are cohesive, occasion-appropriate, seasonally viable, and aligned with individual personal style.

The platform bridges fashion domain rules and machine learning through:

- **Semantic Vector Retrieval**: 512-dimensional CLIP ViT-B/32 embeddings stored in a Qdrant Cloud vector database, enabling multi-category garment search grounded in visual fashion semantics.
- **Multi-Factor Heuristic Scoring Engine**: Simultaneous evaluation of visual harmony, color coordination, occasion suitability, Style DNA alignment, and seasonal fit across combinatorial outfit candidates.
- **Conversational AI Stylist Agent**: An agentic chat assistant built with LangGraph and hosted on Groq (`openai/gpt-oss-120b`), leveraging tool calling to retrieve live user preferences and query the recommendation engine.
- **Virtual Try-On Pipeline**: Integration with the Leffa diffusion model via Hugging Face Spaces supporting upper-body, lower-body, and sequential full-outfit try-on, supplemented by a local mock mode for quota-safe testing.
- **Persistent Personalization (Style DNA)**: An editable user profile that controls hard filters (gender), soft scoring preferences (color palette, lifestyle, aesthetics, patterns), and hard exclusions (disliked colors).

---

## 2. System Architecture

DressMe AI — BO2 operates as a decoupled client-server system connecting a React frontend, a FastAPI backend, vector search, an LLM agent, and external media/inference providers.

```mermaid
graph TD
    User["👤 User (Browser)"]

    subgraph Frontend["Frontend — React 19 · TypeScript · Vite"]
        App["App.tsx (Route & Navigation)"]
        StylistUI["AI Stylist (OutfitCard & StylistChat)"]
        StyleDNAUI["Style DNA Editor (StyleDna_bo2)"]
        SavedUI["Saved Looks Page (SavedLooksPage_bo2)"]
        VTOUI["Virtual Try-On Modal (TryOnModal_bo2)"]
    end

    subgraph Backend["Backend — FastAPI · Python 3.11"]
        Router["API Routers (/api/bo2/*)"]
        Service["bo2_service.py (Session & Agent Bridge)"]
        FavService["favorites_service_bo2.py (JSON Persistence)"]
        VTOService["vto_service_bo2.py (Leffa Client & Security)"]
    end

    subgraph AI_Engine["AI & Recommendation Engine"]
        Agent["LangGraph Agent (agent_bo2.py)"]
        Tools["Agent Tools (tools_bo2.py)"]
        Recommender["Recommender Core (recommender_bo2.py)"]
        Retrieval["Vector Retrieval (retrieval_bo2.py)"]
        Profile["Profile Engine (profile_bo2.py)"]
        CLIP["CLIP ViT-B/32 Encoder"]
    end

    subgraph External["External Infrastructure"]
        Qdrant["Qdrant Cloud (Vector DB)"]
        Groq["Groq API (gpt-oss-120b LLM)"]
        Cloudinary["Cloudinary CDN (Garment Images)"]
        LeffaSpace["Hugging Face Spaces (Leffa VTO ZeroGPU)"]
    end

    User --> Frontend
    Frontend -- REST API --> Router
    Router --> Service --> Agent --> Groq
    Agent --> Tools --> Recommender
    Router --> Recommender
    Recommender --> Retrieval --> CLIP
    Retrieval --> Qdrant
    Profile --> Recommender
    Router --> FavService
    Router --> VTOService --> LeffaSpace
    Cloudinary -. Image URLs .-> Frontend
```

### End-to-End Chat & Recommendation Request Flow

1. The user inputs a natural language prompt in the AI Stylist chat (e.g., *"Suggest a warm evening outfit for dinner"*).
2. The frontend sends `POST /api/bo2/chat` with `{message, session_id, catalog_mode: "pilot_v3"}`.
3. FastAPI forwards the payload to `bo2_service.process_chat()`, which initializes or resumes the conversation within the compiled LangGraph agent.
4. The LLM determines whether conversational advice is sufficient or if tools are needed. For styling requests, it invokes `recommend_outfits_bo2_tool`.
5. The tool triggers `recommend_outfits_bo2()`, executing CLIP query encoding, Qdrant candidate retrieval, combinatorial generation, multi-factor scoring, and MMR diversity reranking.
6. Structured Top-3 outfit data returns to the agent; the LLM synthesizes a concise, stylist-toned response grounded exclusively in the returned garments.
7. Backend sanitizers remove markdown table artifacts and engineering jargon.
8. The frontend displays the natural-language response in the chat and populates the **AI Stylist Picks** tab with 2D collages, garment metadata, and match percentages.

---

## 3. How the Recommendation Engine Works

The recommendation engine (`ai/stylist_bo2/recommender_bo2.py`) is deterministic, explainable, and executed synchronously per request.

```mermaid
flowchart TD
    A([User Request / Context\nOccasion · Season · Style DNA]) --> B[Occasion-Specific Query Formulation]
    B --> C[CLIP ViT-B/32 Text Embedding\n512-dim normalized vector]
    C --> D[Qdrant Semantic Candidate Retrieval\nPer-category filtered search]
    D --> E[Children & Gender Safety Validation]
    E --> F{Disliked Colors?}
    F -- Yes --> G[Disliked-Color Hard Exclusion Filter]
    F -- No --> H[Occasion Candidate Pre-ranking]
    G --> H
    H --> I[Footwear Formality & Appropriateness Filter]
    I --> J[Combinatorial Outfit Generation\nTops × Bottoms × Footwear × Outerwear × Accessories]
    J --> K[Multi-Factor Weighted Scoring\nVisual · Color · Occasion · Profile · Season]
    K --> L[Occasion Floor Filter\nDiscard sub-threshold formal outfits]
    L --> M[MMR-Inspired Diversity Reranking\nPenalize repeated items & silhouettes]
    M --> N[Disliked-Color Validation Check]
    N --> O([Top-3 Curated Outfits\nScores · Explanations · Style Chips])
```

### Step 1 — Context & Query Formulation
The active profile (`UserProfileBO2`) supplies style archetypes, preferred colors, disliked colors, gender, and season. An occasion-tailored prompt is generated:
- *Evening*: `"fall elegant evening chic minimal dinner party outfit"`
- *Work*: `"fall professional work office tailored outfit"`
- *University*: `"fall university campus smart casual minimal outfit"`
- *Casual*: `"fall everyday casual stylish minimal outfit"`

### Step 2 — Candidate Retrieval & Safety Filtering
- Each category (`tops`, `bottoms`, `footwear`, `outerwear`, `accessories`) is queried in Qdrant using the 512-dimensional CLIP embedding with category, gender, and season filters.
- **Fallback Tiers**: If initial results are sparse, the season filter is relaxed, followed by text query relaxation, while preserving strict gender boundaries.
- **Children's Garment Exclusion**: Garments identified as children's wear via tags (`age_group=Children`, `Boys`, `Girls`) or linguistic heuristics in title/brand are dropped.
- **Disliked-Color Hard Exclusion**: Garments matching any user disliked color (across primary or secondary colors, with alias expansion) are eliminated from candidate pools before pairing.

### Step 3 — Combinatorial Outfit Generation
Candidates are pre-sorted by occasion suitability. The engine tests combinations across categories (up to 24 tops × 24 bottoms × 4 footwear options × 2 outerwear options × 3 accessory options). Footwear rules exclude casual pieces (sneakers, flip-flops, boat shoes) from formal/evening occasions and enforce gender-appropriate styles.

### Step 4 — Multi-Factor Scoring

Each valid combination is evaluated across five explainable criteria:

$$\mathbf{Final\ Score} = w_V \cdot S_V + w_C \cdot S_C + w_O \cdot S_O + w_P \cdot S_P + w_S \cdot S_S$$

| Criterion | Symbol | Weight | Scoring Method | Implementation Details |
|---|:---:|:---:|---|---|
| **Occasion Suitability** | $S_O$ | **0.30** | Rule-based article & formality matching | Preferred article: 0.95, neutral: 0.65, avoided: 0.10. Formal/Party tags provide a +0.08 bonus in Evening. Critical violations cap score at 0.35. |
| **Visual Harmony** | $S_V$ | **0.20** | Pairwise CLIP embedding cosine similarity | Measures aesthetic compatibility across garment vectors; raw cross-category similarities $[0.25, 0.60]$ are calibrated to $[0.30, 1.0]$. |
| **Profile Alignment** | $S_P$ | **0.20** | Style DNA & personal preference match | Base 0.30 + $0.40 \cdot \text{color\_ratio}$ + $0.20 \cdot \text{article\_ratio}$ − $0.35 \cdot \text{disliked\_ratio}$ + lifestyle boost (+0.08–0.10) + archetype bonus (up to +0.06) + pattern adjustment. |
| **Color Harmony** | $S_C$ | **0.15** | Palette coordination & neutral balance | All neutrals: 0.95; 1 color accent: 0.90; 2 balanced accents: 0.78; clashing: 0.55. Any secondary disliked color hit incurs a −0.35 penalty. |
| **Season Suitability** | $S_S$ | **0.15** | Seasonal weather & fabric relevance | Exact/All-season tag: 1.0; heavy knitwear/coats in Summer capped at 0.40; swimwear/sandals in Winter capped at 0.35. Exact season match bonus: +0.03. |

- **Occasion Floor Filter**: For elevated occasions, candidates with $S_O < 0.50$ (Evening) or $S_O < 0.45$ (Work) are discarded if sufficient alternatives exist.
- **Match Percentage**: Displayed in UI as $\text{round}(\text{Final Score} \times 100)\%$.

### Step 5 — Diversity-Aware Reranking (MMR-Inspired)
To prevent the Top-3 recommendations from showing near-identical looks, candidate combinations are reranked greedily:
- **Near-duplicate penalty**: Outfits sharing $\ge 2$ garments with an already selected look are skipped during the primary selection pass.
- **Component diversity penalties**: Penalties are applied for repeated shoes (−0.06), tops (−0.05), bottoms (−0.04), outerwear/accessories (−0.02), and identical top+bottom silhouettes (−0.06).
- **Final Safety Check**: Any outfit retaining a disliked color through edge-case fallbacks is dropped.

### Step 6 — Explanation & UI Presentation
For each selected outfit, the system produces:
- A curated look title (e.g., *"Campus Polished Edit"*, *"Dinner in the City"*).
- Structured sub-scores for visual harmony, color, occasion, profile, and season.
- Natural-language stylist rationales explaining garment pairings and color balance.
- Up to three style chips (e.g., `"Your signature neutral palette"`, `"Ideal for Evening"`).

---

## 4. AI Stylist Chatbot

The conversational stylist provides natural-language outfit guidance while grounding responses in the recommendation engine.

```
User Message → LangGraph Agent (llm_node) ⇄ ToolNode (tools_bo2.py) → Final Response
```

- **Core Orchestration**: Implemented with LangGraph `StateGraph` containing an LLM decision node and a prebuilt `ToolNode`.
- **Primary LLM**: `openai/gpt-oss-120b` via Groq (temperature 0.3, max tokens 2048), with automatic fallback to `openai/gpt-oss-20b`.
- **Tool Suite**:
  1. `get_user_profile_bo2`: Fetches active user style archetypes and preferences.
  2. `recommend_outfits_bo2_tool`: Executes the recommendation engine over the curated **Pilot V3 catalog** (`dressme_garments_pilot_v3_bo2`).
  3. `search_garments_bo2_tool`: Performs targeted garment search by description.
- **Conversational State & UI Isolation**:
  - Maintained across turns via `session_id`.
  - Chat-generated recommendations populate an independent **AI Stylist Picks** tab, preserving the cache and state of standard occasion tabs (*Casual*, *Work*, *University*, *Evening*).
- **Token Efficiency**:
  - Context optimization replaces large tool payloads from completed turns with 8-token stubs (`{"status":"completed","tool":"..."}`).
  - Only the active turn retains full JSON fidelity, preventing context window bloat and respecting Groq rate limits.
- **Stylist Voice & Sanitization**:
  - Responses highlight the top look by name, explain coordination using clean checkmarks (✓), provide an actionable styling tip, and invite refinement.
  - Backend cleaning strips ASCII tables, pipe characters, and engineering metrics (`visual_harmony`, `occasion_suitability`).

---

## 5. Style DNA & User Personalization

The user profile (`UserProfileBO2`) models personal style and persists locally via atomic temp-file swaps to `ai/stylist_bo2/synthetic_user_profile_bo2.json`.

| Profile Field | Type | Impact on System | Usage Description |
|---|:---:|:---:|---|
| `gender` | `str` | **Hard Filter** | Applied to Qdrant queries; filters catalog items to target demographic or Unisex. |
| `disliked_colors` | `List[str]` | **Hard Exclusion & Penalty** | Excludes garments from candidate retrieval; applies −0.35 penalty in color harmony. |
| `preferred_colors` | `List[str]` | **Scoring Bonus** | Rewards matching items (+0.40 weight ratio) using bidirectional alias matching. |
| `style_dna` | `List[str]` | **Scoring Bonus** | Adds up to +0.06 bonus when garment article types reflect style archetypes. |
| `current_season` | `str` | **Retrieval & Scoring** | Establishes baseline season for query formulation and seasonal weather logic. |
| `favorite_article_types`| `List[str]` | **Scoring Bonus** | Rewards presence of staple items (+0.20 weight ratio). |
| `lifestyle` | `str` | **Scoring Bonus** | Boosts relevance score (+0.08–0.10) when active occasion matches lifestyle profile. |
| `pattern_preference` | `str` | **Scoring Modifier** | Penalizes prints (−0.15) for solid lovers; rewards preferred patterns (+0.06). |
| `preferred_patterns` | `List[str]` | **Scoring Modifier** | Identifies specific favored prints (e.g., Floral, Striped, Plaid). |
| `body_shape` | `str` | *Stored Only* | Captured for future fit modeling; no garment-level 3D fit metadata currently exists. |
| `height_cm` | `int` | *Stored Only* | Stored for future sizing logic. |
| `preferred_fit` | `str` | *Stored Only* | Informational attribute. |
| `hair_color` | `str` | *Stored Only* | Reserved for future colorimetry analysis. |
| `notes` | `str` | Contextual Prompting | Included in tool context for free-form stylist guidance. |

**Endpoints**: `GET /api/bo2/profile` (fetch current profile), `PUT /api/bo2/profile` (validate and persist updates).

---

## 6. Saved Looks & Favorites

The favorites system allows users to persist recommended outfits without re-invoking the recommendation engine or LLM.

- **Persistence Layer**: Handled by `favorites_service_bo2.py` with atomic, thread-safe writes to `backend/data/saved_outfits_bo2.json`.
- **Deterministic Deduplication**: Computes a SHA-256 hash of sorted, normalized garment identifiers (`category:name:image_url`). Outfits with identical garment compositions are recognized as duplicates regardless of assigned session IDs.
- **Frontend Management**: Users can toggle favorites directly from outfit cards (♡ button) or view, manage, and remove them on the **My Saved Looks** page (`SavedLooksPage_bo2.tsx`).
- **Endpoints**:
  - `GET /api/bo2/favorites` — Retrieve all saved outfits (newest first).
  - `POST /api/bo2/favorites` — Persist an outfit recommendation.
  - `DELETE /api/bo2/favorites/{favorite_id}` — Remove outfit from saved storage.
  - `GET /api/bo2/favorites/check/{outfit_id}` — Check if an outfit is currently saved.

---

## 7. Virtual Try-On (VTO)

The platform includes an integrated Virtual Try-On workflow enabling users to visualize garments on personal or reference photos.

### Application Integration (Active Backend)
- **Model**: **Leffa** (`franciszzj/Leffa`) via Gradio Client on Hugging Face Spaces.
  - *Upper Body*: VITON-HD backbone (`upper_body`).
  - *Lower Body*: DressCode backbone (`lower_body`).
  - *Full Outfit*: Sequential two-stage inference (Stage 1 applies upper garment; Stage 2 applies lower garment onto Stage 1 output).
- **Image Preprocessing & Security**:
  - Input images validated for dimensions, format (JPEG, PNG, WebP), and payload size (≤ 10 MB).
  - Centered and padded onto a 768×1024 white canvas preserving original aspect ratio.
  - Garment URLs fetched with SSRF protection (private IP blocking, loopback guard, DNS rebinding checks).
- **Execution Modes**:
  - **Mock Mode** (`DRESSME_VTO_MOCK_MODE=true`, default in development): Generates synthetic watermarked preview images without consuming GPU resources or external tokens.
  - **Real Mode** (`DRESSME_VTO_MOCK_MODE=false`): Executes inference against the remote Hugging Face ZeroGPU Space using `HF_TOKEN`. Real-mode execution depends on external Hugging Face queue and GPU capacity.
- **Endpoints**: `GET /api/bo2/vto/health`, `POST /api/bo2/vto/try-on`.

### Experimental VTO Baselines (Offline)
- **CatVTON**: Successfully tested during development in Google Colab on a Tesla T4 GPU (`zhengchong/CatVTON` mix-48k-1024 with SD 1.5 inpainting backbone at 1024×768 resolution). Generated validated sample outputs (`pair_01_garment2288_result_bo2.png`, etc.) preserved in `virtual_tryon_bo2/vto_results_bo2/`. Serves as an offline benchmark; not connected to the live web application.
- **IDM-VTON**: Evaluated in exploratory scripts (`scripts/test_idm_vton_bo2.py`).

---

## 8. Additional Application Features

The frontend SPA contains dedicated pages serving different aspects of the wardrobe experience.

| Feature / Page | Route | Current Implementation Status | Description |
|---|:---:|:---:|---|
| **AI Stylist** | `/stylist` | **Full Backend & AI Integration** | Occasion recommendations, interactive chat, AI Stylist Picks tab, 2D flat-lay collage, and Style DNA editor. |
| **My Saved Looks** | `/saved` | **Full Backend Integration** | Displays outfits persisted in `saved_outfits_bo2.json`; supports deletion and direct VTO launching. |
| **Virtual Try-On** | Modal | **Full Backend Integration** | Interactive photo upload, mode selection, and try-on rendering via FastAPI Leffa/Mock service. |
| **My Wardrobe** | `/wardrobe` | *Frontend / Prototype* | Filterable garment browser with search and category counts; operates on client-side demo data and `localStorage`. |
| **Smart Shopping** | `/shopping` | *Frontend / Prototype* | Evaluates sample garments against a demo wardrobe; includes a budget slider and duplicate detection mock. External URL scraping is not connected. |
| **Discover Looks** | `/discover` | *Frontend / Prototype* | Curated editorial fashion looks with a prototype "recreate this look" interface comparing owned vs. missing pieces. |
| **Style Planner** | `/planner` | *Frontend / Prototype* | Weekly calendar interface with event outfit assignment and packing list checklist; uses mock weather data. |
| **My Colors** | `/colors` | *Frontend / Prototype* | Interactive palette viewer demonstrating a "Soft Autumn" color profile. Demonstrates design concept; personal colorimetry algorithm is not implemented. |

---

## 9. Dataset Exploration & Preparation

### Catalog Distribution (Pilot V3 Collection)

The primary catalog used for AI styling recommendations is **Pilot V3** (`dressme_garments_pilot_v3_bo2`), comprising **1,000 verified garments** hosted in Qdrant Cloud.

| Source Dataset | Count | Percentage | Collection Role |
|---|:---:|:---:|---|
| **ZooClaw Fashion Evaluation** (`srpone/zooclaw-fashion-eval`) | 844 | 84.4% | Luxury apparel with high-resolution packshot imagery |
| **H&M Personalized Recommendations** (`tomytjandra/h-and-m-fashion-caption`) | 156 | 15.6% | Packshots with joined tabular metadata |
| **Total** | **1,000** | **100.0%** | **Clean catalog with 0% Myntra/Ashraq contamination** |

```
Category Breakdown:
• Tops        : 370 garments (37.0%)
• Bottoms     : 310 garments (31.0%)
• Outerwear   : 190 garments (19.0%)
• Accessories : 128 garments (12.8%)
• Footwear    :   2 garments ( 0.2%) [Authentic pieces from ZooClaw]

Demographic Distribution:
• Women       : 437 garments (43.7%)
• Unisex      : 320 garments (32.0%)
• Men         : 243 garments (24.3%)

Seasonal Distribution:
• All season   : 644 garments (64.4%)
• Fall/Winter  : 301 garments (30.1%)
• Spring/Summer:  55 garments ( 5.5%)
```

> **Footwear Scarcity Note**: An exhaustive audit of the authorized open datasets revealed that footwear was intentionally excluded from the H&M caption dataset and represented $<0.1\%$ of the ZooClaw corpus. Rather than fabricating synthetic data, the catalog preserves data integrity with the 2 genuine pairs available (*Cheri Wedge* and *Aritzia Boat Shoe*), while the recommender applies a fallback tier to assemble complete looks across all occasions.

### Preprocessing & Quality Pipeline
1. **Metadata Cleaning & Normalization**: Canonical category alignment, season harmonizing (`Fall/Winter`, `Spring/Summer`, `All season`), and demographic tag standardizing.
2. **Visual Metadata Enrichment via Qwen2.5-VL**:
   - `Qwen2.5-VL-3B-Instruct` was used offline to audit and enrich garment imagery.
   - Identified and resolved default-black color anomalies across 645 unique garments.
   - Extracted secondary accent colors (e.g., navy stripes on cream shirts).
   - Standardized pattern taxonomy (`Solid`, `Striped`, `Floral`, `Plaid`, `Graphic`, `Textured`, `Animal Print`).
3. **Children's Garment Detection**: Flagged and removed children's wear based on demographic tags and text patterns.
4. **Deduplication**: MD5 deterministic ID namespace hashing combined with source key checks (`{source_dataset}:{original_id}`) guarantees idempotent ingestion without duplicate points.
5. **Embedding & CDN Hosting**:
   - Garments embedded into 512-dimensional vectors using CLIP ViT-B/32.
   - All 1,000 garment images uploaded to Cloudinary CDN; secure HTTPS URLs stored in Qdrant payloads.

---

## 10. AI Models & Technology Stack

### Models Deployed & Evaluated

| Model | Architecture / Task | Environment | Status in Project |
|---|---|---|---|
| **CLIP ViT-B/32** | Vision-language dual encoder (512-dim) | Runtime (CPU/GPU) | **Active** — Text query encoding and pre-computed visual embeddings for Qdrant. |
| **Groq LLM** (`openai/gpt-oss-120b`) | Large language model for conversational agent | Runtime (Cloud API) | **Active** — Chatbot reasoning, tool calling, and stylist response synthesis. |
| **Leffa** | Diffusion-based virtual try-on (VITON-HD & DressCode) | Runtime / Cloud | **Active** — Upper, lower, and full-outfit VTO via HF Spaces Gradio client. |
| **Qwen2.5-VL-3B-Instruct** | Multimodal vision-language model | Offline Preprocessing | **Complete** — Visual attribute enrichment, color correction, pattern detection. |
| **CatVTON** | Diffusion inpainting try-on (SD 1.5) | Offline Experiment | **Tested** — Validated in Google Colab (Tesla T4); offline benchmark. |
| **IDM-VTON** | Diffusion try-on model | Offline Experiment | **Tested** — Evaluated in offline test scripts. |

### Technology Stack Summary

| Layer | Technologies | Purpose |
|---|---|---|
| **Frontend** | React 19, TypeScript 5.7, Vite 8, Tailwind CSS 4, Lucide React | Single-page application, interactive styling UI, responsive design. |
| **Backend Framework** | FastAPI, Uvicorn, Pydantic v2, Python-Multipart | Asynchronous REST API, request validation, CORS, routing. |
| **Agent Orchestration**| LangGraph, LangChain Core, LangChain-Groq | Conversational agent graph, state management, tool invocation. |
| **Vector Database** | Qdrant Cloud (`qdrant-client`) | Vector similarity search, payload metadata filtering. |
| **Deep Learning & Vision**| PyTorch, Transformers, Pillow, imagehash | CLIP feature extraction, image preprocessing, perceptual hashing. |
| **Storage & Hosting** | Cloudinary CDN, Local Atomic JSON | Asset hosting, user profile and saved looks persistence. |
| **Testing & Quality** | Pytest, Oxlint | Backend unit testing, catalog validation, frontend verification. |

---

## 11. Project Structure

```
DressMe-AI/
├── ai/
│   ├── stylist_bo2/                   # Core AI styling engine
│   │   ├── agent_bo2.py               # LangGraph stylist agent definition
│   │   ├── tools_bo2.py               # LangChain tool interfaces
│   │   ├── recommender_bo2.py         # Multi-factor scoring & ranking engine
│   │   ├── retrieval_bo2.py           # Qdrant search & CLIP text encoder
│   │   ├── profile_bo2.py             # UserProfileBO2 schema & persistence
│   │   ├── metadata_validator_bo2.py  # Children detection & color rules
│   │   ├── deduplication_bo2.py       # pHash & ID deduplication utilities
│   │   ├── ingest_catalog_v3_bo2.py   # Pilot V3 catalog ingestion script
│   │   └── synthetic_user_profile_bo2.json # Persisted user profile
│   ├── rag/qdrant_client.py           # Shared Qdrant client singleton
│   └── vision/clip_model.py           # Shared CLIP model and processor loader
├── backend/app/
│   ├── main.py                        # FastAPI application entrypoint & middleware
│   ├── api/bo2/
│   │   ├── router.py                  # Endpoints: /chat, /recommendations, /profile
│   │   ├── favorites_router_bo2.py    # Endpoints: /favorites CRUD
│   │   ├── vto_router_bo2.py          # Endpoints: /vto/health, /vto/try-on
│   │   └── schemas*.py                # Pydantic request and response schemas
│   ├── services/
│   │   ├── bo2_service.py             # Chat session management & agent bridge
│   │   ├── favorites_service_bo2.py   # Thread-safe JSON persistence for saved looks
│   │   └── vto_service_bo2.py         # Leffa VTO client, security, and mock mode
│   └── core/config.py                 # Core environment configuration
├── frontend/src/
│   ├── App.tsx                        # Main application layout & page routing
│   ├── OutfitCard_bo2.tsx             # Outfit card with rank selector & actions
│   ├── OutfitCollage_bo2.tsx          # 2D flat-lay garment collage component
│   ├── StylistChat_bo2.tsx            # Chat interface with formatted message bubbles
│   ├── StyleDna_bo2.tsx               # Style DNA profile editor component
│   ├── TryOnModal_bo2.tsx             # Virtual Try-On modal dialog
│   ├── SavedLooksPage_bo2.tsx         # My Saved Looks management page
│   ├── useStylist_bo2.ts              # Custom hook for chat & recommendation state
│   └── data.ts                        # Static demo assets & wardrobe items
├── scripts/                           # Validation suites & offline experiments
│   ├── test_catalog_v3_bo2.py         # Pilot V3 catalog validation (14 checks)
│   ├── test_phase6_4_chat_integration_bo2.py # Chat & agent integration tests
│   └── vto_outputs_bo2/               # Sample outputs from offline VTO runs
├── virtual_tryon_bo2/                 # CatVTON Colab notebook & output results
├── requirements.txt                   # Core application dependencies
└── requirements_bo2.txt               # BO2 extensions (LangGraph, Groq, Cloudinary)
```

---

## 12. Installation & Local Setup

### Prerequisites
- Python 3.11+
- Node.js 18+ and npm
- Git
- API Keys: Qdrant Cloud, Groq API, Cloudinary, and optionally Hugging Face

### 1. Clone the Repository
```bash
git clone https://github.com/Mira197/DressMe-AI.git
cd DressMe-AI
```

### 2. Configure Python Virtual Environment
```bash
python -m venv .venv

# Windows (PowerShell)
.venv\Scripts\Activate.ps1

# Linux / macOS
source .venv/bin/activate
```

### 3. Install Dependencies
```bash
pip install -r requirements.txt
pip install -r requirements_bo2.txt
```

### 4. Set Environment Variables

Create `.env` in the project root:
```env
DATABASE_URL=postgresql+asyncpg://postgres:YOUR_PASSWORD@localhost:5432/dressme
QDRANT_URL=https://your-cluster.qdrant.io
QDRANT_API_KEY=your_qdrant_api_key
```

Create `.env.bo2` in the project root:
```env
GROQ_API_KEY=gsk_your_groq_api_key

# Virtual Try-On Settings
HF_TOKEN=hf_your_huggingface_token
DRESSME_VTO_MOCK_MODE=true             # Set to 'false' for live ZeroGPU inference

# Cloudinary CDN Settings
CLOUDINARY_CLOUD_NAME=your_cloud_name
CLOUDINARY_API_KEY=your_cloudinary_key
CLOUDINARY_API_SECRET=your_cloudinary_secret
```

### 5. Launch the FastAPI Backend
```bash
uvicorn backend.app.main:app --reload --host 0.0.0.0 --port 8000
```
- API Base: `http://localhost:8000`
- Swagger Docs: `http://localhost:8000/docs`

### 6. Launch the React Frontend
```bash
cd frontend
npm install
npm run dev
```
- Frontend UI: `http://localhost:5173`

---

## 13. Evaluation & Validation

### Automated Validation Suites

| Test Suite | File | Checks | Status | Scope |
|---|---|:---:|:---:|---|
| **Catalog V3 Audit** | `scripts/test_catalog_v3_bo2.py` | 14 | **14 / 14 Passed** | 1,000 garments, category distribution, valid Cloudinary URLs, 0% unknown colors. |
| **Chat & Agent Integration** | `scripts/test_phase6_4_chat_integration_bo2.py` | 4 | **4 / 4 Passed** | Pilot V3 enforcement, tab state isolation, tone validation, general query routing. |
| **Conversational Polish** | `scripts/test_phase6_4_3_polish_bo2.py` | 4 | **4 / 4 Passed** | Absence of raw markdown tables/jargon, response brevity (<110 words). |
| **Favorites Service** | `tests/test_favorites_bo2.py` | 5 | **5 / 5 Passed** | Save, list, delete, duplicate detection, and schema validation. |
| **Token Optimization** | `scripts/test_token_optimization_bo2.py` | 3 | **3 / 3 Passed** | Multi-turn session context preservation within Groq rate limits. |
| **Frontend Production Build** | `npm run build` | — | **0 Errors** | 1,904 modules compiled cleanly in Vite. |

### Evaluation Methodology & Transparency
- **Heuristic Nature**: The scoring weights ($w_O=0.30, w_V=0.20, w_P=0.20, w_C=0.15, w_S=0.15$) are based on fashion-domain rules and empirical calibration. They represent an explainable multi-criteria scoring function, not a model trained on supervised user satisfaction data.
- **Visual Harmony Calibration**: CLIP pairwise cosine similarity for disparate garments naturally falls in the $[0.25, 0.60]$ interval; the engine normalizes this to $[0.30, 1.0]$ to produce meaningful spread across candidates.
- **VTO Status**: Single and sequential try-on flows execute through the backend service; real inference reliability depends on external Hugging Face ZeroGPU queue availability.

---

## 14. Current Limitations & Roadmap

### Known Limitations
- **Catalog Footwear Depth**: Authorized datasets contain only 2 genuine footwear items. Complete outfits are generated via fallback logic, but footwear variety in Pilot V3 is minimal.
- **Garment-Level Fit Attributes**: Attributes such as `body_shape` and `preferred_fit` are stored in Style DNA but do not influence ranking because the catalog lacks structural 3D garment fit measurements.
- **External Shopping & Live Feeds**: Smart Shopping and Style Planner operate on prototype demo data rather than live merchant scrapers or external calendar APIs.
- **Single Profile Context**: The application is configured around a single user profile (`Nour`); multi-tenant user authentication is not implemented.

### Future Roadmap
- [ ] Integrate user feedback signals (likes/dislikes) to train a learned-to-rank re-ranking model.
- [ ] Ingest additional open-source footwear packshots to eliminate catalog imbalance.
- [ ] Deploy a dedicated, self-hosted Leffa inference container to remove ZeroGPU queue dependencies.
- [ ] Implement multi-tenant authentication and dynamic user profile management.

---

## 15. Academic Context

**DressMe AI — BO2** is an academic AI and Data Science engineering project developed at **Esprit School of Engineering**, Tunisia (2026).

The project demonstrates practical implementation of:
- Multimodal visual retrieval with vector databases (CLIP + Qdrant).
- Multi-criteria decision analysis applied to fashion compatibility.
- Agentic LLM orchestration with structured tool calling (LangGraph + Groq).
- Diffusion-based Virtual Try-On integration (Leffa / CatVTON).
- Automated dataset cleansing, multimodal attribute enrichment (Qwen2.5-VL), and deduplication.

---

<div align="center">

*DressMe AI — BO2 · Academic AI & Data Science Engineering Project · 2026*

</div>
