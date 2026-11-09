# BO1 Aya — team setup and integration boundary

This branch contains the isolated Smart Wardrobe, Fashion Rooms, Aya, 3D Studio and independent My 3D Closet. It has not been merged with BO4_BO6. Sources are included; personal wardrobes, generated assets, model weights and local environments are not.

## Setup

Validated local versions: Python 3.12 (64 bit), Node.js 24.20.0, React 19, Vite 8. Use Node 22.12+ or 24. Create a dedicated environment rather than changing another BO's packages:

```powershell
py -3.12 -m venv ai/bo1_aya/bo1_aya_venv
.\ai\bo1_aya\bo1_aya_venv\Scripts\python.exe -m pip install -r ai/bo1_aya/bo1_aya_requirements_api.txt
cd frontend
npm.cmd ci
npm.cmd run dev -- --host localhost --port 8443
```

The API dependency list is pinned to the tested installed versions; a clean installation on another machine has not been performed during preparation. Platform-specific native 3D packages must not be installed into the common backend environment.

From the repository root, configure these **names** in your ignored root `.env` or process environment. Never commit values:

- `BO1_ENABLE_DEV_API=1` (explicit development activation)
- `GROQ_API_KEY` or `BO1_GROQ_API_KEY` (your own key)
- `BO1_GROQ_MODEL=openai/gpt-oss-120b` (must be available to that account; no silent fallback)
- Optional frontend `VITE_BO1_API_URL` is not assumed: inspect the client `BO1_AYA_API_ORIGIN` before configuring any override. Default is loopback 8761.

```powershell
.\ai\bo1_aya\bo1_aya_venv\Scripts\python.exe -m ai.bo1_aya.bo1_aya_api_server
```

The server binds **127.0.0.1:8761**, one worker. Root dotenv loading preserves explicit process variables. CORS is limited to `http://localhost:8443`. SQLite schema initialization is additive through the existing BO1 database initializer; do not import personal development databases. The API creates isolated storage under `ai/bo1_aya/.cache/bo1_aya_dev_api/`, including business/memory SQLite, images and Qdrant Local. The CLI has different storage. Do not run two processes against the same Qdrant Local directory.

## Models are optional external prerequisites, not Git files

- Image analysis/Fashion classification uses the existing local export at `ai/bo1_aya/bo1_aya_models/bo1_aya_clip_fashion_universe/bo1_aya_clip_model/` and the versioned 15-corner JSON configuration. Request the authorized exported weights/processor from the BO1 maintainer; do not substitute another model or edit shared `ai/vision`. Install the tested `torch==2.8.0` CPU build from PyTorch's official index and `transformers==5.19.0` in the BO1 environment only when needed. No model is downloaded automatically by BO1's local runtime.
- List/detail/collection reads and the photo-based closet do not require a loaded CLIP or reconstruction model. Image analysis, visual/text retrieval and new Fashion suggestions do require the local CLIP export. Aya chat requires Groq and uses the existing LangGraph tools; live tests cost API calls and are opt-in.
- Real 3D generation is optional and heavyweight. `bo1_aya_3d_studio_service.py` checks actual readiness. Full V5 export must be supplied separately at `bo1_aya_models/bo1_aya_triposr_v5_full_deploy/`, including `model/model.ckpt`, `model/config.yaml`, DINO config and original `source/tsr` plus export `inference.py`. The small `bo1_aya_v5_best.pt` overlay alone is not a standalone model. Obtain your existing trained export from its owner; original base TripoSR assets are subject to their original licence/access terms. Do not download a replacement fine-tuned checkpoint.
- V9 uses that frozen base/export plus the exact existing V7 and V9-G overlays checked in `bo1_aya_v9_service.py`; use `BO1_3D_ENGINE=v9` only after those assets are provisioned. No checkpoint is published by this commit. V5 remains a separate engine.
- Install optional `rembg`, `onnxruntime`, `trimesh`, `scipy`, `omegaconf`, `einops`, `imageio` and compatible `torchmcubes`/TripoSR dependencies in a dedicated environment. Native Windows compilation may require Visual Studio C++ tools/CMake/Ninja. Consult the existing Studio guide and exported bundle's dependency manifest. Do not assume a GPU binary works with CPU PyTorch.
- `BO1_3D_DEVICE`, `BO1_3D_ALLOW_CPU`, `BO1_3D_REMBG_MODEL`, `BO1_TRIPOSR_BASE_DIR`, `BO1_TRIPOSR_DINO_CONFIG` and `BO1_V9_TEXTURE_STRATEGY` are operator settings; consult the service implementation for supported values. CPU inference is experimental, slow and memory-heavy; 24 GiB system RAM does not guarantee sufficient free memory. Low-memory machines should use wardrobe/collections/photo previews and leave generation unavailable. CUDA builds and sufficient VRAM are separate prerequisites, not guaranteed by this repository.
- The V9-X floral reference is an optional completed asset at `bo1_aya_models/BO1_AYA_COMPLETE_MODEL/v9x_final.glb`, not an inference checkpoint. Missing assets produce unavailable states, never fabricated success.
- No dataset is needed for normal wardrobe browsing. Experimental notebooks and real-image benchmark datasets are not runtime requirements and are not claimed reproducible without their separately authorized images/weights.

## Verified read interfaces for BO4 / BO6

There is **no new BO4/BO6 shared contract** in this branch. `docs/BO1-BO2-CONTRAT.md` and `data/contracts/` were absent during preparation, so no outfit-candidate contract can be asserted from them. Do not infer BO2 candidates or an orchestrator protocol.

Current BO1 HTTP routes (all under `/api/bo1-aya`):

| Method / route | Meaning |
| --- | --- |
| GET `/health` | Service status, not full model readiness |
| GET `/garments?offset=0&limit=100` | Active owner-scoped items; paginate until exhausted |
| GET `/garments/{id}` | Active item details; missing/foreign/deleted returns 404 |
| GET `/garments/{id}/image` | Owner-checked image bytes; may return 404 if missing |
| GET `/garments/{id}/fashion/confirmed` | Confirmed review object, or JSON null for no valid assignment; stale-image conflicts are not empty collections |
| GET `/garments/{id}/duplicates` | Advisory matches/relations, never proof of a duplicate |
| GET `/garments/{id}/similar` | Owner-filtered similarity results |
| GET `/wardrobe/insights` | Existing descriptive statistics; null rates remain null |
| POST `/search/text` | `{ "query": "white shirt", "top_k": 5 }`; results are similarity scores, not probabilities |
| POST `/images/analyze` | Raw validated image body and its actual MIME type; temporary draft only |
| POST `/images/{analysis_id}/confirm` | Explicit reviewed attributes; saves/restores, never silently edits an active conflicting item |
| POST `/garments/{id}/fashion/classify` | `{ "session_id": "<uuid>" }`; proposal, not assignment |
| POST `/garments/{id}/fashion/confirmations` | `{ "session_id": "<uuid>", "analysis_id": "<uuid>" }`; creates review |
| POST `/garments/{id}/fashion/confirmations/{confirmation_id}/decision` | Existing structured `FashionReviewDecision`; explicit choice + duplicate acknowledgment required |
| POST `/chat` | Existing agent request/session with server-side identity; consult `AgentRequest` |
| GET `/3d-studio/status` | Actual configured engine readiness |
| POST `/3d-studio/reconstruct` | Explicit uploaded-photo job; no automatic closet inference |

Read example (illustrative placeholders, not a real garment):

```json
{"metadata":{"garment_id":"<uuid>","category":"shirt","color":"white","style":null,"season":null,"attribute_provenance":{"category":"confirmed","color":"confirmed"}},"indexing_status":"indexed","updated_at":"<ISO timestamp>","image_url":"/api/bo1-aya/garments/<uuid>/image"}
```

Actual responses also carry the remaining declared metadata fields (pattern, sleeve length, closure, etc.); do not reconstruct schemas from this abbreviated example. Use `bo1_aya_api.py`, `bo1_aya_fashion_api.py`, Pydantic contracts and `frontend/src/types/bo1_aya_types.ts` as authoritative. IDs are stable UUIDs, never array indices. Categories and Fashion corners are different fields. Colors/styles may be null or predicted; preserve provenance. Collection choices are consumed server reviews with `final_corner`, `final_universe`, `confirmed_at` and configuration version. A CLIP proposal/category grouping is not a saved collection.

Deletion uses authenticated, expiring interrupt/resume confirmation. Deleted items are absent from list/detail/search; do not hard-delete database rows or resurrect them in another BO's cache. Re-upload restores only the owner-scoped deterministic identity and reindexes; incompatible active metadata remains a conflict. Confirmation responses add `addition_outcome` (`created`, `existing`, `restored`). Restore/version changes may invalidate older collection reviews; reread the confirmed endpoint. Unknown reads are not unassigned.

## Authentication and integration risks

This is a **development-only API with a fixed server-owned principal**, not production multi-user authentication. React/LLM must not supply a trusted `user_id`. Repository-level isolation is tested, but BO4/BO6 cannot safely share a production identity by copying this principal. Agree an authenticated shared identity contract before integration. No shared database/table/collection should be accessed directly by other BOs; use verified interfaces/adapters.

Additional risks: App routing changes can conflict with another branch's sidebar; keep the independent closet route and its fourth wardrobe tab. CORS/loopback origins differ in deployed environments. There is no garment-to-3D-job discovery contract; the closet verifies explicit existing model links against image hashes. Missing optional models disable dependent operations. Single-view reconstructions estimate hidden geometry; no geometric accuracy is promised. Do not convert nullable metadata into invented values or confirmed assignments.

## Validation commands

```powershell
.\ai\bo1_aya\bo1_aya_venv\Scripts\python.exe -m pytest ai/bo1_aya/bo1_aya_test_api.py ai/bo1_aya/bo1_aya_test_add_lifecycle.py ai/bo1_aya/bo1_aya_test_wardrobe_storage.py ai/bo1_aya/bo1_aya_test_fashion_api.py ai/bo1_aya/bo1_aya_test_fashion_persistence.py ai/bo1_aya/bo1_aya_test_duplicate_radar.py ai/bo1_aya/bo1_aya_test_multimodal_retrieval.py -q
cd frontend
$tests = Get-ChildItem src -Recurse -Filter '*.test.mjs' | ForEach-Object FullName
node --test $tests
npx.cmd tsc --noEmit --ignoreDeprecations 5.0
npm.cmd run build
```

Tests use temporary storage and simulated classifiers/LLMs. No live Groq or reconstruction campaign is authorized or needed for integration checks. Original optional asset/export guides remain available locally; never commit personal results, tokens or weight bundles to make a test pass.
