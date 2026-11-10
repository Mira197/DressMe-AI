# BO1 local fixes release checks

Validated on 10 November 2026 on branch `BO1_BO4_BO6`.

## Included changes

- Aya: English response handling, backend fashion scope, owner-checked complete
  wardrobe metadata, confirmation provenance, compact cards and explicit paging.
- Seasons: canonical multi-season values, conservative suggestions, All Seasons
  presentation and explicit, version-checked user corrections.
- Item review: required versus optional fields, visible blocking reasons and
  confirmation of actual suggestions only.
- 3D viewer: frame-rate-independent object rotation, an explicit toggle and
  interaction pause/resume while retaining directional controls.
- Local Windows CPU startup and asset restoration scripts, dependency manifests,
  V5 runtime source/configuration and V9 deployment configuration.

## Checks before publication

- BO1 backend regression selections: 218 passed, 4 skipped, including
  Fashion-agent, multimodal CLI, Studio HTTP/storage and V9 inference tests.
- All BO1 frontend Node test files: 259 passed, 1 skipped.
- Frontend TypeScript check and production build passed. Vite reports its existing
  large-chunk advisory; this is not a build failure.
- Backend selection covers chat scope, owner isolation, complete pagination,
  missing attributes, confirmations, seasons, API/passport and local CLIP policy.
- Live Groq/browser validation of the latest complete-knowledge chat changes was
  not completed in this publication pass. Automated provider tests use scripted
  model responses; they do not establish live provider availability.

## Assets deliberately not distributed through Git

Do not publish `.env`, keys, virtual environments, local databases, caches,
personal images, generated GLB/texture outputs, native binary dependencies or
model weights. A clean clone still requires the separately restored CLIP, V5,
V7, V9-G, background-removal and native CPU assets described in
[the new-PC audit](BO1-NEW-PC-AUDIT.md). Small runtime source/configuration and
the upstream source license are included; checkpoints are not substitutes for
source, and source alone does not make inference ready.

Use `scripts/start-bo1-local.ps1` for the existing local Windows configuration.
It deliberately preserves its current new-PC storage directory. Do not rename
or replace that storage directory when restarting an existing wardrobe.

The other BO1 reports record earlier task-specific checks. No BO4/BO6 source,
personal wardrobe records or reconstruction algorithms are changed here.
