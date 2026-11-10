# BO1 AYA new-PC audit — 10 November 2026

Project: `C:\Users\ouech\Desktop\integration\DressMe-AI`; branch: `BO1_BO4_BO6`.

**Result:** BO1 is running on `127.0.0.1:8761` in its repaired `.venv-bo1`. V9 strict loading, real CPU reconstruction, local CLIP analysis, semantic-search requests, Groq/LangGraph chat and the four BO1 browser views work. Chrome verified that selecting a valid image enables the actual creation button. No readiness bypass, checkpoint substitution, or business-logic change was made.

The heavy assets were already supplied locally by the time this audit started. They were absent during the earlier clean-clone setup. They are not supplied by Git. No further essential model asset is currently missing from this workspace.

## Exact disabled-button cause

`frontend/src/components/bo1_aya/bo1_aya_FashionStudio3D.tsx` calls `bo1AyaWardrobeApi.studioStatus()` through `frontend/src/services/bo1_aya_wardrobeApi.ts`. It requests `GET http://127.0.0.1:8761/api/bo1-aya/3d-studio/status`. `register_3d_studio_routes` in `bo1_aya_3d_studio_api.py` returns `jobs.service.public_status()`.

The service is chosen by `configured_studio_service()` in `bo1_aya_3d_remote_service.py`: `BO1_3D_MODE=local`, `BO1_3D_ENGINE=v9` selects `BO1AyaV9Service`. Its status inherits the full-export/runtime checks in `BO1AyaTripoSRV5Service.status()`, then checks both V7 and V9-G overlays. `public_status()` actually loads the strict model and background-removal session before declaring availability.

At the beginning of this audit the live endpoint returned HTTP 200 with `available:false`, `model:triposr-v9`, `weights_found:true`, and exactly these blockers:

```text
Python: rembg
Python: trimesh
Python: omegaconf
Python: einops
Python: torchmcubes
Python: onnxruntime
```

The active server was launched from the shared `.venv`, while the dedicated `.venv-bo1` initially lacked the vision/3D runtime altogether. Existing process settings already selected V9, CPU and `material_aware`; those settings were not persisted in the root `.env`. Normal unconfigured startup defaults to V5 and does not permit CPU inference.

The primary button is disabled when any of `demo`, no selected file, `!status.available`, an active job/upload, or an unconfirmed request status applies. `BO1_STUDIO_REFERENCE_ONLY` is **false**, so the code is not intentionally locked into sample-only mode. Before image selection, a disabled button remains expected even after repairing the service. Sample mode deliberately disables generation.

## Inventory and restoration table

Paths below are relative to `ai/bo1_aya/` unless explicitly prefixed with repository-root notation. “Present” refers to the audited PC, not a fresh clone. Git status was checked with `git ls-files` and `git check-ignore --no-index`.

| File / Dependency | Expected Path | Status | Required For | Git Tracked? | How to Restore |
| --- | --- | --- | --- | --- | --- |
| BO1 API and frontend source | `bo1_aya_api.py`, `bo1_aya_3d_studio_api.py`, root `frontend/src/{pages,components,services}/bo1_aya*` | Present; API/browser checks passed | All BO1 views | Yes | Clone this branch; preserve existing source |
| Python 3.12.10 x64 | `C:\Users\ouech\Desktop\integration\Python312\python.exe` | Installed in earlier setup | Native CPython 3.12 ABI | No | Official signed Python Windows installer; no admin needed for per-user install |
| BO1 virtual environment | root `.venv-bo1/` | Repaired; pip check passes | Isolated runtime | No; currently visible as untracked | Recreate with Python 3.12 and BO1 requirements; never add to Git |
| BO1 API dependencies | `bo1_aya_requirements_api.txt` | Installed at pinned versions | FastAPI, SQLAlchemy, Qdrant Local, LangGraph, Groq | Manifest yes; installed packages no | `pip install -r requirements-bo1-local.txt` |
| PyTorch 2.8.0+cpu / torchvision 0.23.0+cpu | root `.venv-bo1/Lib/site-packages/` | Installed and functional | CLIP, V9, native extension ABI | No | Official PyTorch CPU index; commands below |
| Transformers 5.19.0 / HF Hub 2.2.0 | Same environment | Installed; real local CLIP smoke passes | CLIP and TSR tokenizer/runtime | No | Pinned BO1 local requirements |
| rembg 2.0.86 / ONNX Runtime 1.31.1 | Same environment | Installed; real segmentation succeeded | V9 foreground extraction | No | Pinned BO1 local requirements |
| trimesh 4.12.2, scipy 1.18.1, omegaconf 2.3.0, einops 0.8.2, imageio 2.38.1 | Same environment | Installed; reconstruction/export succeeded | Model configuration, geometry and texture processing | No | Pinned BO1 local requirements |
| Native torchmcubes extension | `bo1_aya_triposr_v9_full_deploy/dependencies/bo1_aya_native_cpu/torchmcubes_module.cp312-win_amd64.pyd` | Present; manifest SHA matches; actual CPU mesh extraction passes | TSR marching cubes | No; ignored deployment dependencies | Copy the exact compatible original bundle; other ABIs need a build from original source |
| Native torchmcubes wrapper and licence | Same native directory: `torchmcubes/__init__.py`, `LICENSE` | Present; manifest hashes match | Importing native extension / licensing | No; ignored | Copy alongside extension; startup adds directory to BO1 process only |
| Local CLIP weights | `bo1_aya_models/bo1_aya_clip_fashion_universe/bo1_aya_clip_model/model.safetensors` | Present, 605,156,676 bytes; image/text inference succeeded | Clothing analysis, Fashion proposals, embeddings/search | No; `*.safetensors` ignored | Copy the exact original BO1 export, not a substitute model |
| CLIP model/processor/tokenizer configuration | Same CLIP directory: `config.json`, `processor_config.json`, `tokenizer.json`, `tokenizer_config.json` | Present; real model load passes | CLIP preprocessing and 512D embeddings | Yes | Keep matching files from same authorized export; existing local files preserved |
| Fashion corner prompts/config | `bo1_aya_models/bo1_aya_clip_fashion_universe/bo1_aya_corner_config.json` | Present; exactly 15 corners validated by loader/tests | Fashion proposals and explicit collection confirmation | Yes | Matching original config; do not invent categories/prompts |
| Full frozen TSR carrier weights | `bo1_aya_models/bo1_aya_triposr_v5_full_deploy/model/model.ckpt` | Present, 1,677,297,119 bytes; manifest SHA matches; strict load passes | V9 frozen base, before exact overlays | No; `*.ckpt` ignored | Copy full original V5 export; base download alone does not recreate this complete carrier |
| TSR configuration | Same export: `model/config.yaml` | Present; manifest matches | Model architecture | No; local untracked export | Copy with full export |
| DINO local configuration | Same export: `dino_config/config.json` | Present; manifest matches | TSR image tokenizer | No; local untracked export | Copy with export; no separate DINO weight download required by this loader |
| Original TSR source and export loader | Same export: `source/tsr/`, `inference.py`, `source/LICENSE` | Present; exported dependencies/config load | Strict full-export initialization | No; local untracked export | Copy original source tree and loader together; retain licence |
| V7 overlay | `bo1_aya_models/bo1_aya_v7_best.pt` | Present; exact required SHA `3f1fb392595cc5245a240006f5de936bd86323f7a227959a878cde51eefdf7df` | V9 block 15, postprocessor, initial decoder | No; `*.pt` ignored | Copy original trained checkpoint; cannot regenerate by pip |
| V9-G overlay | `bo1_aya_models/BO1_AYA_V9X_PIPELINE_RECOVERY/checkpoints/V9G/bo1_aya_v9g_best.pt` | Present; exact required SHA `74565b12097e529fb24e1686b3a88fc052b141b2905878667fbbe2f0583350c3` | Final V9 decoder and depth factor | No; checkpoints ignored | Copy exact trained checkpoint; never substitute V9-E or V7 |
| U²-Net segmentation model | `bo1_aya_models/bo1_aya_u2net.onnx` | Present, 175,997,641 bytes; bundle manifest matches; real session ran | V9 background removal | No; `*.onnx` ignored | Copy supplied verified model; no download needed here |
| V9-X sample GLB | `bo1_aya_models/BO1_AYA_COMPLETE_MODEL/v9x_final.glb` | Present; frontend-pinned SHA `2ae670db6103df16857f37ce0dbf120d6ec332f1ea837cf2e36fd4fcd5e280a4`; renders | Optional “View Sample” only | No; BO1 model GLBs ignored | Copy exact original reference; not an inference checkpoint |
| Reference photograph and atlas | Same reference directory: `segmented.png`, `v9x_final_atlas.png` | Present; photograph used for genuine audit inference | Optional reference/audit material | Not tracked; directory metadata may appear untracked | Copy if wanted; embedded GLB textures do not require external atlas at playback |
| V5 partial overlay and loader | `bo1_aya_models/bo1_aya_clip_fashion_universe/bo1_aya_v5_integration/{bo1_aya_v5_best.pt,bo1_aya_v5_loader.py}` | Present; partial overlay is **not required** by current full-export V9 path | Legacy V5 path only | Weight ignored; loader tracked | Copy original V5 overlay only for legacy V5; insufficient for V9 |
| V9-E / “last” checkpoints | `BO1_AYA_V9X_PIPELINE_RECOVERY/checkpoints/` under models | Present; not loaded by current V9 service | Experiments/research only | No; ignored | Optional original research backup, not runtime dependency |
| `.pth`, `.bin`, `.obj` model formats | No such file is required by the current safetensors/full-export V9 loader | No missing requirement found | Alternative formats/research only | Generally ignored or untracked | Do not download alternatives to silence an unrelated check |
| Groq key and model setting | root ignored `.env`: `BO1_GROQ_API_KEY` or `GROQ_API_KEY`, `BO1_GROQ_MODEL` | Key present without disclosure; live chat completed | Aya assistant; key also gates API creation | No; `.env` ignored | Restore privately from account; never put key in commands/logs/Git |
| Local service settings | root `scripts/start-bo1-local.ps1`, `scripts/bo1-local-server.py` | Added and matching tested configuration | Correct BO1 interpreter, CPU opt-in, V9 engine, native path | New source files, uncommitted | Use provided launcher; root `.env` secrets remain unchanged |
| Original wardrobe database and images | `.cache/bo1_aya_dev_api/{bo1_aya_business.sqlite3,bo1_aya_images/}`; CLI uses a different location | Local files present; original-PC personal contents cannot be inferred | Existing wardrobe, stored Fashion confirmations, image previews | No; `.cache/` ignored | Only if history is wanted: offline coherent backup including images; do not overwrite live data |
| Agent memory/checkpoints | `.cache/bo1_aya_dev_api/bo1_aya_memory.sqlite3` | Present; original-PC conversations not imported | Previous chat/interrupt history; not needed for fresh startup | No; ignored | Optional consistent offline backup, separate from new-PC validation data |
| Qdrant Local storage | `.cache/bo1_aya_dev_api/bo1_aya_qdrant_data/` | Present; current validation uses a separate new directory | Indexed similarity results | No; ignored | Consistent offline backup, or authorized reindex from actual matching images/records; never invent items |
| New-PC validation storage | `.cache/bo1_aya_new_pc_verified_20261110/` | Created separately; zero saved garments; fresh chat/reconstruction evidence | Safe current verification environment | No; ignored | Regenerable; original storage remains untouched and inactive |
| React / Three / Fiber / Drei | root `frontend/package.json` and installed `frontend/node_modules/` | Installed; typecheck/build and real Chrome canvas checks pass | Studio viewer and My 3D Closet | Manifests yes; node_modules ignored | `npm.cmd --prefix frontend ci` |
| Fashion benchmark dataset | `.cache/bo1_aya_dataset_cache/` | Absent; optional | Research sampling/evaluation only, not user-photo runtime | No; ignored | Existing loader references `ashraq/fashion-product-images-small` at pinned revision `3859c76db2f6f3d3b9a3863345e3ccdbff75879d`; obtain only for authorized research |
| CUDA toolchain/runtime | GPU-specific environment | CPU execution verified; CUDA not tested | Optional GPU acceleration | No | A separate compatible CUDA/native build requires separate validation; installed driver alone is insufficient |

## What was not transferred by a plain Git clone

For another fresh PC, copy these exact authorized artifacts from the original PC or its original deployment archive:

1. Complete `bo1_aya_clip_model/` export, including `model.safetensors`, with matching corner configuration.
2. Complete `bo1_aya_triposr_v5_full_deploy/` export, including its 1.68 GB checkpoint, architecture, configs, source, loader and licence.
3. `bo1_aya_v7_best.pt`.
4. `BO1_AYA_V9X_PIPELINE_RECOVERY/checkpoints/V9G/bo1_aya_v9g_best.pt`.
5. `bo1_aya_u2net.onnx`.
6. Compatible `bo1_aya_native_cpu/` directory from the V9 deployment bundle.
7. Optional pinned `BO1_AYA_COMPLETE_MODEL/v9x_final.glb` sample.

**All seven are now present here.** No model download was needed during this audit. Pip dependencies are downloadable; privately trained checkpoints and personal wardrobe contents are not recreated by installing packages. The deployment ZIP's nested `ai/bo1_aya/...` files must reach the canonical paths above: merely keeping an archive or nested duplicate directory is insufficient.

Personal history is optional for a fresh working application. If needed later, transfer business SQLite, memory SQLite, Qdrant Local, image originals, 3D job manifests/outputs and any relevant browser-local saved history as a deliberate consistent backup, with all writers stopped. Do not copy only a SQLite file over an active service or silently merge the two wardrobes. This audit performed no such migration.

## Validation actually performed

| Feature | Result | Scope / limitation |
| --- | --- | --- |
| Dependency consistency | `pip check`: no broken requirements | Isolated BO1 only |
| BO1/Fashion API and real local CLIP tests | **48 passed** | Includes real model smoke, API/Fashion confirmation tests with temporary storage, V9 overlay/order tests. Pytest warns that `asyncio_mode` is unknown because BO1 does not install the optional pytest-asyncio plugin; tests still pass |
| Frontend | Typecheck and production build pass | Existing >500 kB 3D chunk warning remains |
| Health, wardrobe, insights | HTTP 200 | Empty new-PC validation wardrobe; no personal record imported |
| Image analysis | HTTP 200; actual CLIP predicted `dress` | Supplied floral photograph; ambiguous attributes correctly remain null/review-required; not an accuracy benchmark |
| Semantic search | HTTP 200 | Actual text embeddings; empty results expected with no indexed saved garments |
| Similar Items | Backend retrieval contract tests cover the underlying mechanism | No live saved item exists for a meaningful per-item hit list; not claimed as a populated live test |
| Fashion Rooms | Four rooms render with zero confirmed items | No fake collection added; explicit confirmation API tested using temporary test storage |
| Aya / Groq / LangGraph | HTTP 200, status `completed`, real `list_wardrobe` tool selection | Genuine configured-provider request; no private photo sent to Groq. Reply was French despite English prompt, so the existing English-copy frontend can replace it with its fallback message; language behavior was not changed |
| V9 readiness | HTTP 200, `available:true`, `loaded:true`, `model:triposr-v9`, `device:cpu`, `missing:[]` | Actual strict loader/session initialization, not file-presence alone |
| Genuine reconstruction | POST 202 → completed; downloaded valid GLB with verified provenance | Fresh inference from already supplied `segmented.png`; not a new independent garment photograph, and no reference GLB reuse |
| Creation button | **Enabled after selecting a valid photo** | Chrome isolated profile; no frontend readiness override |
| Sample preview | Pinned reference renders in actual Three/Fiber canvas | Clearly identified as sample, separate from real generated result |
| My 3D Closet | Route and interactive room load without JS page errors | Empty wardrobe. Per-item photographs/models require saved items and explicit verified model associations; generating a GLB does not automatically populate the closet |

Reconstruction job: `b45c063d-be57-4361-9e3d-c6b0b7ffcc7a`.

- Engine: exact V7 + V9-G, CPU, existing `material_aware` strategy.
- Reported reconstruction time: **23.264 seconds**, excluding cold readiness/model initialization; one observation only.
- Output: **2,564,932 bytes**, 45,504 exported vertices, 15,168 faces.
- GLB SHA-256: `8a806bbd3fe405110539739442bd8714547a6b903ba14d98ed438f297effed44`.
- New generated output is served at `http://127.0.0.1:8761/api/bo1-aya/3d-studio/models/b45c063d-be57-4361-9e3d-c6b0b7ffcc7a.glb`.
- Audit copy: root `.cache/bo1-audit/genuine-v9-output.glb`.
- Current material heuristic correctly refused speculative enhancement of the patterned photo; its report labels the hidden surface as a prediction. Geometry/texture algorithms were not edited.

Machine has approximately 16 GB RAM and an 8.5 GB pagefile. A preflight that loaded V9 while a separate real CLIP test process was also active hit Windows paging error **1455** on loading another CLIP instance. After avoiding duplicate concurrent model loads, real V9 reconstruction and subsequent CLIP/API checks succeeded in the running service. CPU mode remains memory-heavy; do not treat a successful run as unlimited capacity. No pagefile/admin settings were changed. The RTX 3050 has 4 GB VRAM; this audit does not claim a compatible CUDA inference path.

Evidence is stored locally in root `.cache/bo1-audit/{inventory.json,preflight.json,live-validation.json,features.json,browser.json}` and screenshots. `preflight.json` deliberately retains the earlier paging error; successful later live reports are separate. The manifest verifies all bundled deployment files. Canonical runtime service/compat source differs from the bundle only in Windows line endings, while runtime V9 service/texturing also contain this branch's existing newer texture options. No older bundled algorithm was copied over branch code.

## Exact PowerShell restoration / startup commands

These are for future restoration; the dependencies and assets are already installed on this PC. No command contains an API key.

```powershell
Set-Location -LiteralPath 'C:\Users\ouech\Desktop\integration\DressMe-AI'

# Only for a fresh environment; preserve the existing environment if present.
if (-not (Test-Path -LiteralPath '.venv-bo1\Scripts\python.exe')) {
    & 'C:\Users\ouech\Desktop\integration\Python312\python.exe' -m venv .venv-bo1
}
& '.\.venv-bo1\Scripts\python.exe' -m pip install torch==2.8.0 torchvision==0.23.0 --index-url https://download.pytorch.org/whl/cpu
& '.\.venv-bo1\Scripts\python.exe' -m pip install -r requirements-bo1-local.txt
& '.\.venv-bo1\Scripts\python.exe' -m pip check
```

For a fresh clone whose original-PC assets are on an external drive, replace only the example source path below. The helper copies only missing deployment assets, skips byte-identical files and refuses to overwrite different existing files. It never copies `.env`, databases or business source. The source must include the original V9 native dependency directory.

```powershell
powershell.exe -NoProfile -ExecutionPolicy Bypass -File .\scripts\restore-bo1-assets.ps1 -SourceBo1 'E:\DressMe-AI\ai\bo1_aya'
```

Keep a real Groq key privately in ignored root `.env`, using `BO1_GROQ_API_KEY` or `GROQ_API_KEY`, plus `BO1_GROQ_MODEL=openai/gpt-oss-120b` if available to that account. Do not print `.env` or embed the key in shell history. Existing credentials on this PC were retained.

Start BO1 in a separate terminal after closing any previous BO1 terminal. The launcher refuses occupied port 8761 and does not stop any process. Its configuration is intentionally local V9/CPU with six Torch threads, offline model loading, exact native extension path and separate new-PC storage. This is startup configuration only.

```powershell
powershell.exe -NoProfile -ExecutionPolicy Bypass -File .\scripts\start-bo1-local.ps1
```

Frontend (only if not already running on 8443), in another terminal:

```powershell
npm.cmd --prefix frontend ci
npm.cmd --prefix frontend run dev -- --host localhost --port 8443 --strictPort
```

Read-only verification and Chrome launch:

```powershell
Invoke-RestMethod 'http://127.0.0.1:8761/api/bo1-aya/health'
Invoke-RestMethod 'http://127.0.0.1:8761/api/bo1-aya/3d-studio/status'
Start-Process -FilePath 'C:\Program Files\Google\Chrome\Application\chrome.exe' -ArgumentList 'http://localhost:8443/wardrobe'
```

No branch switch, merge, reset, commit or push was performed. Existing root `requirements.txt` and pre-existing local model/config modifications were preserved. BO4/BO6 were not modified or connected. All generated data and binary models remain outside the set of added source files; do not stage local deployment directories, virtual environments or personal files.
