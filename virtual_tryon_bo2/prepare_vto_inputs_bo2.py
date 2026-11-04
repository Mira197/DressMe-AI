"""
prepare_vto_inputs_bo2.py
=========================
Phase 2G — DressMe BO2 Virtual Try-On (CatVTON)

Packages the minimal set of test assets needed to run the CatVTON Colab notebook:
  - 3 reference person images (already at 768x1024, officially licensed from CatVTON repo)
  - 3 high-resolution garment images (900x1200), padded to 768x1024 for CatVTON
  - A vto_config_bo2.json manifest describing each test pair

Output: virtual_tryon_bo2/vto_inputs_bo2.zip  (~2.5 MB, safe to upload to Colab)

Constraints respected:
  - No Cloudinary credentials embedded
  - No Qdrant modifications
  - No full dataset downloaded
  - Only 3 garments from Phase 2E hires set
"""

import os
import json
import zipfile
from pathlib import Path
from PIL import Image

# ── Paths ──────────────────────────────────────────────────────────────────────
PROJECT_ROOT = Path(__file__).parent.parent          # DressMe-AI/
VTO_DIR      = PROJECT_ROOT / "virtual_tryon_bo2"
SCRATCH      = PROJECT_ROOT / "scratch"
HIRES_DIR    = SCRATCH / "phase2e_images" / "original_hires"
TARGETS_DIR  = SCRATCH / "vto_pilot_assets" / "targets"
OUT_STAGING  = VTO_DIR / "_staging_bo2"
OUT_ZIP      = VTO_DIR / "vto_inputs_bo2.zip"
CONFIG_PATH  = VTO_DIR / "vto_config_bo2.json"

TARGET_W, TARGET_H = 768, 1024  # CatVTON native resolution


# ── Preprocessing (identical to official CatVTON utils.resize_and_padding) ────
def resize_and_padding(image: Image.Image, size=(768, 1024)) -> Image.Image:
    """Center garment on a pure-white canvas, preserving aspect ratio."""
    w, h = image.size
    tw, th = size
    if w / h < tw / th:
        new_h = th
        new_w = w * th // h
    else:
        new_w = tw
        new_h = h * tw // w
    resized = image.resize((new_w, new_h), Image.Resampling.LANCZOS)
    canvas = Image.new("RGB", size, (255, 255, 255))
    canvas.paste(resized, ((tw - new_w) // 2, (th - new_h) // 2))
    return canvas


# ── Test pairs (garment_id → person file) ─────────────────────────────────────
TEST_PAIRS = [
    {
        "pair_id":        "pair_01",
        "garment_id":     2288,
        "garment_name":   "Nike Women Black T-shirt",
        "cloth_type":     "upper",
        "person_file":    "female_model_8.png",
        "mask_file":      "mask_female_model_8_upper_bo2.png",
        "description":    "Primary test: dark packshot + female reference (CatVTON optimal)",
    },
    {
        "pair_id":        "pair_02",
        "garment_id":     2049,
        "garment_name":   "ADIDAS Slim Fit White T-shirt",
        "cloth_type":     "upper",
        "person_file":    "male_model_5.png",
        "mask_file":      "mask_male_model_5_upper_bo2.png",
        "description":    "White-on-white challenge: male reference",
    },
    {
        "pair_id":        "pair_03",
        "garment_id":     39727,
        "garment_name":   "Arrow Woman Blue Shirt",
        "cloth_type":     "upper",
        "person_file":    "female_model_8.png",
        "mask_file":      "mask_female_model_8_upper_bo2.png",
        "description":    "Structured shirt with collar: female reference",
    },
]


def main():
    OUT_STAGING.mkdir(parents=True, exist_ok=True)

    # ── Sanity-check source assets ─────────────────────────────────────────────
    for pair in TEST_PAIRS:
        garment_path = HIRES_DIR / f"{pair['garment_id']}.jpg"
        person_path  = TARGETS_DIR / pair["person_file"]
        assert garment_path.exists(), f"Missing hires garment: {garment_path}"
        assert person_path.exists(),  f"Missing target person: {person_path}"

    # ── Copy & preprocess assets into staging ──────────────────────────────────
    manifest = {
        "project":     "DressMe BO2 — Phase 2G CatVTON Pilot",
        "catvton_repo": "https://github.com/Zheng-Chong/CatVTON",
        "model_ckpt":   "zhengchong/CatVTON  (mix-48k-1024)",
        "inference_resolution": f"{TARGET_W}x{TARGET_H}",
        "person_license": "Official CatVTON demo assets (research use, provided by Zheng-Chong/CatVTON repo)",
        "garment_license": "MIT (benitomartin/fashion-product-images-small-900x1200 via Phase 2E retrieval)",
        "pairs": [],
    }

    for pair in TEST_PAIRS:
        gid  = pair["garment_id"]
        pf   = pair["person_file"]
        mf   = pair["mask_file"]

        garment_src = HIRES_DIR / f"{gid}.jpg"
        person_src  = TARGETS_DIR / pf

        # Garment: pad to 768x1024 on white
        g_img   = Image.open(garment_src).convert("RGB")
        g_orig_size = g_img.size
        g_padded = resize_and_padding(g_img, (TARGET_W, TARGET_H))
        g_out_name = f"garment_{gid}_hires_padded_bo2.jpg"
        g_out_path = OUT_STAGING / g_out_name
        g_padded.save(g_out_path, quality=95)

        # Person: already 768x1024 — copy directly
        p_img = Image.open(person_src).convert("RGB")
        assert p_img.size == (TARGET_W, TARGET_H), \
            f"Person {pf} is {p_img.size}, expected ({TARGET_W},{TARGET_H})"
        p_out_name = f"person_{pf}"
        p_out_path = OUT_STAGING / p_out_name
        p_img.save(p_out_path)

        # Record entry in manifest
        manifest["pairs"].append({
            "pair_id":         pair["pair_id"],
            "garment_id":      gid,
            "garment_name":    pair["garment_name"],
            "cloth_type":      pair["cloth_type"],
            "description":     pair["description"],
            "garment_file":    g_out_name,
            "garment_original_size": f"{g_orig_size[0]}x{g_orig_size[1]}",
            "garment_padded_size":   f"{TARGET_W}x{TARGET_H}",
            "person_file":     p_out_name,
            "person_size":     f"{TARGET_W}x{TARGET_H}",
            "mask_file":       mf,
        })

        print(f"  [{pair['pair_id']}] Garment #{gid} ({g_orig_size[0]}x{g_orig_size[1]} -> {TARGET_W}x{TARGET_H}) + {pf} (mask: {mf})")

    # ── Write config ───────────────────────────────────────────────────────────
    with open(CONFIG_PATH, "w", encoding="utf-8") as f:
        json.dump(manifest, f, indent=2)
    print(f"\nWrote config: {CONFIG_PATH}")

    # ── Build ZIP ──────────────────────────────────────────────────────────────
    with zipfile.ZipFile(OUT_ZIP, "w", zipfile.ZIP_DEFLATED) as zf:
        for asset in OUT_STAGING.iterdir():
            zf.write(asset, arcname=asset.name)
        zf.write(CONFIG_PATH, arcname="vto_config_bo2.json")

    zip_kb = OUT_ZIP.stat().st_size / 1024
    print(f"Created ZIP: {OUT_ZIP}  ({zip_kb:.1f} KB)")
    print("\nContents:")
    with zipfile.ZipFile(OUT_ZIP) as zf:
        for info in zf.infolist():
            print(f"  {info.filename:55s}  {info.file_size/1024:7.1f} KB")

    print("\nReady to upload vto_inputs_bo2.zip to Google Colab.")


if __name__ == "__main__":
    main()
