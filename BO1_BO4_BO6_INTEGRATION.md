# BO1 + BO4 + BO6: technical coexistence

This integration branch combines the existing BO1 Aya, BO4 Farah and BO6 Planner applications. It does not implement data sharing or calls between the three modules. The BO4_BO6 source branch already contains its own existing optional adapters and integration code; these remain unchanged and have not been newly activated.

## Services and routes

| Feature | Frontend | Existing service |
| --- | --- | --- |
| BO1 wardrobe, Fashion Rooms, 3D Studio | `/wardrobe` | `http://127.0.0.1:8761/api/bo1-aya` |
| BO1 My 3D Closet | `/my-3d-closet`, linked from wardrobe | Same BO1 service; image previews are read-only |
| BO4 Smart Shopping | `/shopping` | `http://127.0.0.1:8764/bo4` |
| BO6 Life & Style Planner | `/planner` | `/api/planner` via Vite proxy to `http://127.0.0.1:8000` |

Use **http://localhost:8443** for the frontend. BO1 accepts that exact origin. BO4 must allow it with `BO4_FARAH_CORS_ORIGINS`; its provided script accepts `-FrontendPort 8443`. The BO6 frontend uses the existing relative proxy in development; Vite preview/production deployments need an equivalent reverse proxy. BO1 and BO4 call their own services directly. No production authentication system is introduced: BO1 retains its gated server-owned development principal; BO4 and BO6 retain their existing behavior.

## Setup

Node 24.20.0 and Python 3.12 were used for validation. Avoid combining Python dependencies: BO1 tested SQLAlchemy 2.1.4 and Transformers 5.19, whereas BO6 requires SQLAlchemy <2.1 and the BO4/BO6 AI requirements include Transformers <5 and Qdrant client <1.13. Use separate environments, for example:

```powershell
# From the integration worktree root; create the environments with Python 3.12.
python -m venv .venv_bo1
.\.venv_bo1\Scripts\python.exe -m pip install -r ai/bo1_aya/bo1_aya_requirements_api.txt
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
python -m venv .venv_bo4
# Full BO4 visual/AI dependencies are optional, large and version-sensitive:
.\.venv_bo4\Scripts\python.exe -m pip install -r requirements-ai.txt
cd frontend
npm.cmd ci
npm.cmd run dev -- --host localhost --port 8443
```

Start backends from the worktree root in separate terminals:

```powershell
# BO1: set BO1_ENABLE_DEV_API=1, GROQ_API_KEY or BO1_GROQ_API_KEY,
# and BO1_GROQ_MODEL in the environment or ignored root .env first.
.\.venv_bo1\Scripts\python.exe -m ai.bo1_aya.bo1_aya_api_server

# BO4: use its own environment and explicit frontend origin.
$env:BO4_FARAH_CORS_ORIGINS='http://localhost:8443'
.\.venv_bo4\Scripts\python.exe -m uvicorn ai.agents.bo4_farah_smart_shopping.bo4_farah_api:app --host 127.0.0.1 --port 8764 --no-access-log

# BO6 offline development only: independent SQLite, no AI or n8n.
.\scripts\start-backend.ps1 -DevelopmentOnly
```

BO6's complete AI/n8n/PostgreSQL setup and required variables remain in the original `README.md`; the offline mode is not a replacement for that setup. Do not reuse personal BO1 databases for tests. Existing local BO1 models, datasets and the V9-X sample are not committed; see `ai/bo1_aya/bo1_aya_README_INTEGRATION.md`. Missing weights leave corresponding analysis/3D features unavailable rather than supplying a fake result. BO4 Polyvore data and optional models must also be obtained under their own access and licensing rules. No model or dataset was downloaded during integration.

## What was changed

- Merge source parents: BO4_BO6 `4cfd4f4` and BO1_Aya `bd0c615`.
- `.gitignore`: combine both sets of local-data exclusions/BO4 tracked-model exceptions.
- `frontend/src/App.tsx`: keep BO1 wardrobe/closet routing and use the existing BO4 shopping and BO6 planner components at their original routes. The shared Try-On modal now keeps new BO4-origin Save Look results in the separate browser key `bo4_farah_try_on_looks`; other existing shared/BO1 looks retain `dressme-outfits`. This avoids a new implicit BO4 → BO1 data channel. Existing saved looks are not moved or deleted. BO4's shopping page does not currently provide a list of those separately saved try-on looks, so they no longer appear in BO1's Saved Outfits; this is an integration trade-off required by the requested isolation.
- `frontend/package.json` and lockfile: retain BO4/BO6 scripts and BO1's existing Three/Fiber/Drei versions. The BO6 Vite proxy remains intact.
- Two BO1 test-only adjustments: scope the BO1 copy audit to BO1 files rather than translating BO6's original French UI, and allow `BO1_AYA_TEST_PYTHON` to point to a separate BO1 interpreter for the existing cross-language contract test.

No BO4 or BO6 business logic, schemas, databases, models or internal workflows were changed.

## Validation actually performed

- Frontend `npm run typecheck` and production `npm run build`: passed; Vite reports a large 3D chunk warning.
- BO1 frontend suite: **254 passed**, using `BO1_AYA_TEST_PYTHON` to point to the existing BO1 interpreter; the cross-language test uses temporary storage and a synthetic classifier.
- BO1 API, restoration, storage, Fashion, duplicate and retrieval backend tests: **96 passed, 1 skipped** in the BO1 environment.
- BO6 planner API/engine/features/week repair/packing tests: **67 passed**, in the separate worktree `.venv`.
- BO4 API and foundation tests using the existing BO1 interpreter read-only: **104 passed, 1 failed**. The failing real Polyvore case route returns 503 because the dataset is absent in the clean worktree. No fixture or failure was removed.
- BO4 frontend contract and product-state scripts passed. Existing `bo4_farah_studio_selection_tests.cjs` fails because its fixture calls the unchanged Studio component without the required `selectedPreviews` prop. Neither BO4 component nor fixture was altered.
- Combined desktop/mobile headless Chrome: BO1 wardrobe, Fashion Rooms, Studio and independent closet; BO4 shopping; BO6 planner; no horizontal overflow detected at 1440 or 390 px. BO1 `/health`, BO4 `/bo4/health`, and BO6 demo `/api/planner/catalog?catalog_id=demo` returned success. BO1 was the previously running local service and was accessed read-only; BO4 ran without Groq and BO6 ran in isolated offline development mode. No 3D generation or user write was submitted. BO4 and BO6 product flows were not fully exercised against real external services.
- BO4 advisor/studio switches and BO6 week/packing switches were exercised in that browser run. A separate isolated-browser test invoked BO4's existing Try-On callback with a synthetic item, used the modal's sample preview/save controls and verified the BO4 key changed while `dressme-outfits` did not. It did not exercise BO4 image analysis or write to the user's browser profile.
- The original BO1 commit contains six files with extra blank lines at EOF. Standard `git diff --cached --check` reports these when the entire BO1 tree is added relative to BO4_BO6. The files were left byte-for-byte unchanged; `git -c core.whitespace=-blank-at-eof diff --cached --check` passes.

## Known blockers and limits

BO6's unchanged UI defaults to the `products` catalog. On this worktree that optional dataset is missing: the page displays its existing offline/error state even though the separate demo catalog endpoint responds. Its fallback selector can display the demo option while the React state still selects unavailable products. This is an existing BO6 behavior, not corrected here because the integration instructions prohibit changing module behavior. Configure the authorized dataset or approve a separate BO6 fix before claiming the default planner flow works.

BO4 Polyvore-specific flows likewise need the authorized dataset. The Studio component regression fixture failure needs separate BO4 ownership. Optional models/weights, Groq credentials and full n8n/PostgreSQL services were not provisioned. Browser checks establish routes and selected service reads, not a complete live purchase/AI/planning campaign. Existing BO6 French copy remains intact by request. Branch sources are not connected to each other's data.
