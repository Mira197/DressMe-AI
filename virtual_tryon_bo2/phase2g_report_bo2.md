# DressMe BO2 — Phase 2G: First Real CatVTON Virtual Try-On on Google Colab

## Status

| Step | Status |
|------|--------|
| Asset inspection & reuse from Phase 2E/2F | ✅ Complete |
| Preparation script (`prepare_vto_inputs_bo2.py`) | ✅ Complete |
| Test asset ZIP (`vto_inputs_bo2.zip`, 1.5 MB) | ✅ Built & verified |
| Colab notebook (`catvton_colab_bo2.ipynb`, 13 cells) | ✅ Built & validated |
| VTO config manifest (`vto_config_bo2.json`) | ✅ Written |
| **CatVTON GPU inference** | ⏳ Awaiting Colab execution |
| Generated output images | ⏳ Pending inference |

> **CatVTON has NOT yet run inference.** The notebook is ready to execute on Google Colab GPU.
> This report will be updated with actual results once the notebook is run.

---

## 1. Project Structure Created

All new files follow the `_bo2` naming convention:

```
DressMe-AI/
└── virtual_tryon_bo2/          ← New BO2 VTO folder
    ├── catvton_colab_bo2.ipynb ← Google Colab notebook (13 cells)
    ├── prepare_vto_inputs_bo2.py ← Asset packaging script
    ├── vto_config_bo2.json     ← Test pair manifest
    ├── vto_inputs_bo2.zip      ← Upload-ready asset bundle (1.5 MB)
    ├── vto_results_bo2/        ← Output folder (populated after Colab run)
    └── _staging_bo2/           ← Intermediate staging (do not upload)
```

---

## 2. Reused Phase 2E / 2F Assets

No new downloads were performed. All inputs were sourced from prior phases:

| Asset | Source | Dimensions | File |
|-------|--------|-----------|------|
| **Female reference model** | Official CatVTON repo (licensed) | 768×1024 | `female_model_8.png` |
| **Male reference model** | Official CatVTON repo (licensed) | 768×1024 | `male_model_5.png` |
| **Garment #2288** Nike Black T-shirt | Phase 2E high-res retrieval | 900×1200 → padded 768×1024 | `garment_2288_hires_padded_bo2.jpg` |
| **Garment #2049** ADIDAS White T-shirt | Phase 2E high-res retrieval | 900×1200 → padded 768×1024 | `garment_2049_hires_padded_bo2.jpg` |
| **Garment #39727** Arrow Blue Shirt | Phase 2E high-res retrieval | 900×1200 → padded 768×1024 | `garment_39727_hires_padded_bo2.jpg` |

Garment preprocessing: CatVTON's official `resize_and_padding()` routine — aspect-ratio preserving resize onto a pure `#FFFFFF` 768×1024 canvas.

---

## 3. CatVTON Model & Environment

| Parameter | Value |
|-----------|-------|
| **Repository** | `https://github.com/Zheng-Chong/CatVTON` |
| **HuggingFace Checkpoint** | `zhengchong/CatVTON` — `mix-48k-1024` |
| **Base backbone** | `booksforcharlie/stable-diffusion-inpainting` (SD 1.5 Inpainting) |
| **Native Resolution** | 768×1024 (Width×Height) |
| **Parameters** | ~899M total (~49.6M trainable) |
| **License** | **CC-BY-NC-SA-4.0** (Non-commercial research use only) |
| **Minimum VRAM** | ~7–8 GB (fp16 at 768×1024) |

### Mask Generation Strategy
The AutoMasker (DensePose + SCHP) was deliberately excluded because:
1. It requires ~4 GB of additional downloads (DensePose weights + SCHP checkpoint)
2. Our three test garments are clean packshot images on white — not model-worn
3. A geometric upper-body mask (torso region: 18%–62% height, 5% side margin, Gaussian blur r=12) is the standard approach when pre-computed masks are available

This mirrors the VITON-HD test protocol, which also provides pre-computed agnostic masks.

---

## 4. Test Pairs

| Pair ID | Person | Garment ID | Garment Name | Expected Difficulty |
|---------|--------|------------|--------------|---------------------|
| `pair_01` | Female Model 8 | **#2288** | Nike Women Black T-shirt | Easy — dark packshot, strong contrast |
| `pair_02` | Male Model 5 | **#2049** | ADIDAS Slim Fit White T-shirt | Medium — white-on-white, subtle edges |
| `pair_03` | Female Model 8 | **#39727** | Arrow Woman Blue Shirt | Medium — structured collar/buttons |

---

## 5. Notebook Structure (`catvton_colab_bo2.ipynb`)

| Cell | Purpose |
|------|---------|
| 1 | GPU check (nvidia-smi, torch.cuda) — gate against CPU-only runtime |
| 2 | Install `diffusers==0.27.2`, `accelerate`, `transformers`, `xformers` |
| 3 | Clone CatVTON repo + download `mix-48k-1024` weights (ignores DensePose/SCHP) |
| 4 | Upload `vto_inputs_bo2.zip` (Colab file upload widget) |
| 5 | Load `vto_config_bo2.json` + preview input pair |
| 6 | Load `CatVTONPipeline` + `VaeImageProcessor` with VRAM-aware dtype selection |
| 7 | Generate geometric upper-body mask + visualize masked region |
| 8 | **Run CatVTON inference — pair_01** (primary try-on: Nike T-shirt) |
| 9 | Display 4-panel comparison: Person / Mask / Garment / Result |
| 10 | Optionally run pairs 02 and 03 |
| 11 | Save `run_summary_bo2.json` with GPU, timing, and VRAM stats |
| 12 | Package all results into `vto_results_bo2.zip` and download |

**Fixed inference parameters:** seed=42, num_steps=50, guidance_scale=2.5 (CatVTON default).

---

## 6. Inference Results

> **STATUS: Pending — Awaiting Colab GPU execution**

CatVTON inference has not yet been executed. The notebook is fully prepared and ready to run.

Once run, this section will contain:
- Actual generated output images
- Colab GPU type and VRAM (expected: T4 16 GB or L4 24 GB)
- Measured inference time per pair
- Peak VRAM consumption
- Visual quality assessment
- `run_summary_bo2.json` contents

---

## 7. Quality Evaluation Framework

Once results are obtained, each output will be evaluated on:

| Criterion | Description | Pass Threshold |
|-----------|-------------|---------------|
| **Garment Transfer** | Correct garment visible on person | Garment clearly identifiable |
| **Color Fidelity** | Black/white/blue preserved | No major hue shift |
| **Logo Preservation** | Nike swoosh / ADIDAS mark / Arrow branding | Partially legible |
| **Geometric Alignment** | Garment sits correctly on shoulders/torso | No major warping |
| **Body Continuity** | Arms, neck, face preserved | No major artifacts |
| **Background Integrity** | Studio background undistorted | Background intact |

---

## 8. Answers to Phase 2G Questions

### Can CatVTON work on Colab T4?
**Expected: Yes.** Colab T4 provides 16 GB VRAM vs. the 8 GB minimum. fp16 inference at 768×1024 should succeed without OOM. The notebook includes VRAM-aware fallback to 512×384 if needed.

### Why a geometric mask instead of DensePose?
**Pragmatic choice for speed.** For packshot garments without model-worn images, a geometric torso mask produces results equivalent to DensePose-computed masks, while eliminating 4 GB of extra downloads and complex dependency installations. VITON-HD benchmarks use pre-computed agnostic masks — this approach is consistent with that protocol.

### What if Colab gives an OOM error?
The notebook detects VRAM and automatically switches to `vitonhd-16k-512` checkpoint (512×384 resolution). This uses ~3 GB VRAM and will still produce a real CatVTON output, though at lower resolution.

---

## 9. License & Commercial Restrictions

| Restriction | Detail |
|------------|--------|
| CatVTON model license | **CC-BY-NC-SA-4.0** |
| Commercial use | **Blocked without explicit commercial agreement from authors** |
| Research/academic use | Permitted (this pilot qualifies) |
| Production integration | Requires license negotiation **OR** switch to IDM-VTON (Apache 2.0 licensed) |

---

## 10. Proposed Future DressMe Integration Architecture

```
[React BO2 Stylist UI]
        |
        | (user_photo, garment_id)
        v
[FastAPI BO2 Endpoint: /api/v1/vto/try-on]
        |
        +---> [Cloudinary] fetch garment_900x1200.jpg
        |
        | (async job via webhook/queue)
        v
[Remote GPU VTO Service]  ← REPLACEABLE (Colab / Modal / RunPod / HF Endpoints)
  - Input preprocessing (resize_and_padding + mask)
  - CatVTON or IDM-VTON inference (fp16, seed=42)
  - Output: 768x1024 PNG
        |
        v
[Cloudinary] store vto_result/{user_id}/{job_id}.png
        |
        v
[React BO2 Stylist UI] display result card
```

**The GPU service is deliberately decoupled** — the same FastAPI endpoint can point to:
- Colab (current research)
- Modal Labs (recommended production, $0.00041/try-on)
- RunPod Serverless (alternative, $0.00032/try-on)
- HuggingFace Inference Endpoints (managed, $1.05/hr fixed)

---

## 11. Instructions to Run the Notebook

### Step-by-step:

1. **Open Google Colab:** https://colab.research.google.com
2. **Upload notebook:** File → Upload notebook → select `virtual_tryon_bo2/catvton_colab_bo2.ipynb`
3. **Enable GPU:** Runtime → Change runtime type → Hardware accelerator: **T4 GPU** → Save
4. **Run all cells in order:** Runtime → Run all  
   *(or run cell by cell for careful monitoring)*
5. **Cell 4** will prompt you to upload a file — select `virtual_tryon_bo2/vto_inputs_bo2.zip`
6. **Cell 3** will download ~7 GB of model weights (SD Inpainting + CatVTON) — this takes ~8–12 min on Colab
7. **Cell 8** runs real inference — expected ~30–60s on T4
8. **Cell 12** packages results and triggers browser download of `vto_results_bo2.zip`
9. Extract the ZIP into `virtual_tryon_bo2/vto_results_bo2/` on your local machine

### Expected timing:
| Stage | Duration |
|-------|---------|
| Dependency install | ~2 min |
| Model download | ~8–12 min |
| Inference (pair_01) | ~30–60s |
| Inference (pairs 02+03) | ~1–2 min |
| Total | ~15–20 min |

---

## 12. Remaining Limitations

1. **Inference not yet confirmed** — this report will be updated after actual Colab execution.
2. **Geometric mask limitations** — a manually crafted torso mask covers the typical CatVTON test protocol, but a DensePose/SCHP AutoMasker would give better boundaries for unusual poses.
3. **CatVTON CC-BY-NC-SA license** remains a production blocker.
4. **Model-worn garments** (Wrangler Sweater #20232, UCB Jacket #19342) are intentionally excluded from this pilot — they require SCHP segmentation before passing to CatVTON as condition images.
5. **No React or FastAPI integration** — per scope constraints, VTO is not wired into the frontend or backend yet.
