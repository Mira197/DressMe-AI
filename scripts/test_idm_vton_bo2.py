"""
DressMe BO2 — Phase 7.1: Isolated IDM-VTON Test Script
=======================================================

PURPOSE
-------
Isolated feasibility test for Hugging Face IDM-VTON Gradio Space.
This script does NOT modify any existing DressMe application code.
It runs entirely standalone and writes results to scripts/vto_outputs_bo2/.

USAGE
-----
    python scripts/test_idm_vton_bo2.py

INPUTS
------
- Person image  : virtual_tryon_bo2/_staging_bo2/person_female_model_8.png
                  (Official CatVTON demo asset — research-use licensed)
- Garment image : virtual_tryon_bo2/_staging_bo2/garment_2288_hires_padded_bo2.jpg
                  (Nike Women Black T-shirt — DressMe catalog garment #2288)
- Garment name  : "Nike Women Black T-shirt" (used as garment_des)

SPACE
-----
    yisol/IDM-VTON  (Apache 2.0 licensed)
    https://huggingface.co/spaces/yisol/IDM-VTON

NON-REGRESSION
--------------
No existing DressMe files are imported, modified, or touched.
No Qdrant, Cloudinary, or recommendation engine dependencies.
No .env secrets are read.

OUTPUTS
-------
    scripts/vto_outputs_bo2/
        result_idm_vton_bo2_<timestamp>.png   — Generated try-on image
        masked_person_bo2_<timestamp>.png      — Masked person (debugging aid)
        run_report_bo2_<timestamp>.json        — Timing and status report
"""

import json
import os
import shutil
import sys
import time
from datetime import datetime
from pathlib import Path

# ---------------------------------------------------------------------------
# Path setup — resolve relative to this script's location
# ---------------------------------------------------------------------------
SCRIPT_DIR = Path(__file__).resolve().parent
PROJECT_ROOT = SCRIPT_DIR.parent
STAGING_DIR = PROJECT_ROOT / "virtual_tryon_bo2" / "_staging_bo2"
OUTPUT_DIR = SCRIPT_DIR / "vto_outputs_bo2"
OUTPUT_DIR.mkdir(parents=True, exist_ok=True)

PERSON_IMAGE = STAGING_DIR / "person_female_model_8.png"
GARMENT_IMAGE = STAGING_DIR / "garment_2288_hires_padded_bo2.jpg"
GARMENT_NAME = "Nike Women Black T-shirt"
GARMENT_ID = 2288

SPACE_ID = "yisol/IDM-VTON"
ENDPOINT = "/tryon"

# IDM-VTON inference parameters (conservative for reliability)
IS_AUTO_MASK = True       # Let IDM-VTON auto-generate the mask
IS_AUTO_CROP = False      # Disable auto-crop (more predictable framing)
DENOISE_STEPS = 30        # Default; increase to 50 for higher quality
SEED = 42


def check_prerequisites() -> dict:
    """Verify all required assets exist before connecting to the remote Space."""
    report = {
        "person_image": str(PERSON_IMAGE),
        "garment_image": str(GARMENT_IMAGE),
        "garment_name": GARMENT_NAME,
        "person_exists": PERSON_IMAGE.exists(),
        "garment_exists": GARMENT_IMAGE.exists(),
    }

    missing = []
    if not PERSON_IMAGE.exists():
        missing.append(f"Person image not found: {PERSON_IMAGE}")
    if not GARMENT_IMAGE.exists():
        missing.append(f"Garment image not found: {GARMENT_IMAGE}")

    if missing:
        print("❌ PREREQUISITE CHECK FAILED")
        for m in missing:
            print(f"   • {m}")
        sys.exit(1)

    print("✅ Prerequisites OK")
    print(f"   Person  : {PERSON_IMAGE.name} ({PERSON_IMAGE.stat().st_size // 1024} KB)")
    print(f"   Garment : {GARMENT_IMAGE.name} ({GARMENT_IMAGE.stat().st_size // 1024} KB)")
    return report


def probe_api_schema(client) -> dict:
    """
    Retrieve and validate the actual live API schema from the Gradio Space.
    Returns schema info for the report. Does NOT call inference.
    """
    print("\n📡 Probing live API schema from IDM-VTON Space...")
    try:
        api_info = client.view_api(return_format="dict")
        named = api_info.get("named_endpoints", {})
        tryon_ep = named.get(ENDPOINT, {})
        schema = {
            "endpoint": ENDPOINT,
            "parameters": tryon_ep.get("parameters", []),
            "returns": tryon_ep.get("returns", []),
        }
        print(f"   ✅ Endpoint '{ENDPOINT}' confirmed")
        print(f"   Parameters : {[p.get('label', p.get('parameter_name', '?')) for p in schema['parameters']]}")
        print(f"   Returns    : {[r.get('label', r.get('parameter_name', '?')) for r in schema['returns']]}")
        return schema
    except Exception as e:
        print(f"   ⚠️  Could not parse structured schema: {e}")
        # Non-fatal — schema probe failure does not block inference test
        return {"endpoint": ENDPOINT, "probe_error": str(e)}


def run_tryon(client) -> dict:
    """
    Call the IDM-VTON /tryon endpoint with real garment and person images.

    ImageEditor dict format required by IDM-VTON:
        {
            "background": <filepath_to_person_image>,
            "layers": [],
            "composite": None
        }
    The 'background' key carries the full-resolution person image.
    'layers' would carry drawn mask strokes — empty when is_checked=True (auto-mask).
    'composite' is a merged result layer — None when no manual drawing is done.
    """
    print(f"\n🚀 Calling IDM-VTON /tryon endpoint...")
    print(f"   Space    : {SPACE_ID}")
    print(f"   Person   : {PERSON_IMAGE.name}")
    print(f"   Garment  : {GARMENT_IMAGE.name}")
    print(f"   Desc     : {GARMENT_NAME}")
    print(f"   AutoMask : {IS_AUTO_MASK}")
    print(f"   Steps    : {DENOISE_STEPS}")
    print(f"   Seed     : {SEED}")
    print()

    # Build the ImageEditor dict as required by Gradio ImageEditor component
    person_dict = {
        "background": str(PERSON_IMAGE),
        "layers": [],
        "composite": None,
    }

    t_start = time.monotonic()

    result = client.predict(
        dict=person_dict,
        garm_img=str(GARMENT_IMAGE),
        garment_des=GARMENT_NAME,
        is_checked=IS_AUTO_MASK,
        is_checked_crop=IS_AUTO_CROP,
        denoise_steps=float(DENOISE_STEPS),
        seed=float(SEED),
        api_name=ENDPOINT,
    )

    elapsed = time.monotonic() - t_start

    return {
        "result": result,
        "elapsed_seconds": round(elapsed, 2),
    }


def save_outputs(result_tuple, elapsed: float) -> dict:
    """Copy the generated files to our named output directory."""
    timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")

    # IDM-VTON returns (generated_image_path, masked_person_path)
    generated_path = result_tuple[0]
    masked_path = result_tuple[1] if len(result_tuple) > 1 else None

    out_result = OUTPUT_DIR / f"result_idm_vton_bo2_{timestamp}.png"
    out_masked = OUTPUT_DIR / f"masked_person_bo2_{timestamp}.png"

    outputs = {}

    if generated_path and Path(generated_path).exists():
        shutil.copy2(generated_path, out_result)
        size_kb = out_result.stat().st_size // 1024
        outputs["generated_image"] = str(out_result)
        outputs["generated_size_kb"] = size_kb
        print(f"   ✅ Generated try-on saved  : {out_result.name} ({size_kb} KB)")
    else:
        outputs["generated_image"] = None
        print(f"   ❌ Generated image not found at: {generated_path}")

    if masked_path and Path(masked_path).exists():
        shutil.copy2(masked_path, out_masked)
        size_kb = out_masked.stat().st_size // 1024
        outputs["masked_image"] = str(out_masked)
        outputs["masked_size_kb"] = size_kb
        print(f"   ✅ Masked person saved      : {out_masked.name} ({size_kb} KB)")
    else:
        outputs["masked_image"] = None

    outputs["elapsed_seconds"] = elapsed
    return outputs


def write_report(prereqs: dict, schema: dict, outputs: dict, status: str, error: str = "") -> Path:
    """Write a structured JSON report of the test run."""
    timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
    report_path = OUTPUT_DIR / f"run_report_bo2_{timestamp}.json"

    report = {
        "phase": "7.1 — IDM-VTON Isolated Test",
        "timestamp": datetime.now().isoformat(),
        "space": SPACE_ID,
        "endpoint": ENDPOINT,
        "inputs": {
            "person_image": prereqs["person_image"],
            "garment_image": prereqs["garment_image"],
            "garment_name": GARMENT_NAME,
            "garment_id": GARMENT_ID,
            "is_auto_mask": IS_AUTO_MASK,
            "is_auto_crop": IS_AUTO_CROP,
            "denoise_steps": DENOISE_STEPS,
            "seed": SEED,
        },
        "api_schema": schema,
        "outputs": outputs,
        "status": status,   # "SUCCESS", "FAILED", "BLOCKED"
        "error": error,
    }

    with open(report_path, "w", encoding="utf-8") as f:
        json.dump(report, f, indent=2)

    print(f"\n📄 Report saved: {report_path.name}")
    return report_path


def main():
    print("=" * 60)
    print(" DressMe BO2 — Phase 7.1: IDM-VTON Isolated Test")
    print("=" * 60)
    print(f" Space    : {SPACE_ID}")
    print(f" Output   : {OUTPUT_DIR}")
    print(f" Time     : {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}")
    print("=" * 60)

    # Step 1: Check prerequisites
    prereqs = check_prerequisites()

    # Step 2: Connect to the Space
    print(f"\n🔌 Connecting to Hugging Face Space: {SPACE_ID}")
    connect_start = time.monotonic()
    try:
        from gradio_client import Client
        client = Client(SPACE_ID)
        connect_elapsed = time.monotonic() - connect_start
        print(f"   ✅ Connected in {connect_elapsed:.1f}s")
    except Exception as e:
        error_msg = f"Connection failed: {type(e).__name__}: {e}"
        print(f"   ❌ {error_msg}")
        schema = {}
        outputs = {}
        write_report(prereqs, schema, outputs, "BLOCKED", error_msg)
        sys.exit(1)

    # Step 3: Probe API schema (non-fatal)
    schema = probe_api_schema(client)

    # Step 4: Run inference
    print("\n⏳ Starting inference (may queue on ZeroGPU — please wait)...")
    try:
        inference_data = run_tryon(client)
        result_tuple = inference_data["result"]
        elapsed = inference_data["elapsed_seconds"]
        print(f"\n   ✅ Inference completed in {elapsed}s")
    except Exception as e:
        error_msg = f"Inference failed: {type(e).__name__}: {e}"
        print(f"\n   ❌ {error_msg}")
        outputs = {"elapsed_seconds": 0}
        write_report(prereqs, schema, outputs, "FAILED", error_msg)
        sys.exit(1)

    # Step 5: Save outputs
    print("\n💾 Saving output images...")
    outputs = save_outputs(result_tuple, elapsed)

    # Step 6: Determine status
    if outputs.get("generated_image"):
        status = "SUCCESS"
        print(f"\n✅ STATUS: {status}")
        print(f"   Inference time : {elapsed}s")
        print(f"   Output file    : {Path(outputs['generated_image']).name}")
        print(f"   Output size    : {outputs.get('generated_size_kb', '?')} KB")

        # Sanity check: a real AI image should be > 100 KB
        size_kb = outputs.get("generated_size_kb", 0)
        if size_kb < 50:
            print("   ⚠️  WARNING: Output is suspiciously small — may not be a real generated image.")
        else:
            print("   ✅ Output size looks consistent with a real generated image.")
    else:
        status = "FAILED"
        print(f"\n❌ STATUS: {status} — no output image was produced.")

    # Step 7: Write report
    report_path = write_report(prereqs, schema, outputs, status)

    print()
    print("=" * 60)
    print(f" RESULT: {status}")
    print(f" Report: {report_path}")
    print("=" * 60)

    # Step 8: IDM-VTON limitations summary
    print("""
📋 IDM-VTON Known Limitations:
   • Upper-body garments only (tops, shirts, jackets)
   • Bottoms (trousers, skirts) — NOT supported
   • Footwear — NOT supported
   • Multi-garment try-on — NOT supported
   • ZeroGPU quota: ~50 GPU-seconds/request (Hugging Face free tier)
   • Queue wait: 0-120s depending on Space load
   • No authentication required for public Space access
   • Rate limiting may apply under heavy load
   • Result quality depends on person pose and garment type
""")


if __name__ == "__main__":
    main()

