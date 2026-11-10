"""
DressMe BO2 — Phase 7.5: Isolated Leffa Lower-Body Virtual Try-On Test
=======================================================================

PURPOSE
-------
Executes an isolated test of lower-body garment virtual try-on using the
public Hugging Face Space `franciszzj/Leffa` with DressCode backbone.
Applies Lee Rinse Navy Blue Slim Fit Jeans (#44581) onto reference female model.

INPUTS
------
- Person image:  virtual_tryon_bo2/_staging_bo2/person_female_model_8.png
- Garment image: virtual_tryon_bo2/_staging_bo2/garment_44581_hires_padded_bo2.jpg
                 (Lee Rinse Navy Blue Slim Fit Jeans, catalog garment #44581)

ENDPOINT & PARAMETERS
---------------------
- Space:            franciszzj/Leffa (MIT License)
- Endpoint:         /leffa_predict_vt
- Model Type:       dress_code (specialized for lower_body and dresses)
- Garment Type:     lower_body
- Denoise Step:     30 (int)
- Guidance Scale:   2.5 (float)
- Random Seed:      42 (int)
- Ref Acceleration: False (bool)
- Repaint:          False (bool)

AUTHENTICATION
--------------
Uses HF_TOKEN from environment. Never logs or prints token values.
If token is missing, execution halts immediately before contacting the Space.

OUTPUTS
-------
- scripts/vto_outputs_bo2/result_leffa_lower_garment44581_bo2_<timestamp>.png
- scripts/vto_outputs_bo2/mask_leffa_lower_garment44581_bo2_<timestamp>.png
- scripts/vto_outputs_bo2/densepose_leffa_lower_garment44581_bo2_<timestamp>.png
- scripts/vto_outputs_bo2/run_report_leffa_lower_bo2_<timestamp>.json

NON-REGRESSION
--------------
Completely isolated script. No database writes, no recommender modifications,
no changes to existing DressMe application files.
"""

import json
import os
import shutil
import sys
import time
from datetime import datetime
from pathlib import Path

# Paths
SCRIPT_DIR = Path(__file__).resolve().parent
PROJECT_ROOT = SCRIPT_DIR.parent
OUTPUT_DIR = SCRIPT_DIR / "vto_outputs_bo2"
OUTPUT_DIR.mkdir(parents=True, exist_ok=True)

STAGING_DIR = PROJECT_ROOT / "virtual_tryon_bo2" / "_staging_bo2"
PERSON_IMAGE = STAGING_DIR / "person_female_model_8.png"
GARMENT_IMAGE = STAGING_DIR / "garment_44581_hires_padded_bo2.jpg"
GARMENT_NAME = "Lee Rinse Navy Blue Slim Fit Jeans"
GARMENT_ID = 44581

SPACE_ID = "franciszzj/Leffa"
ENDPOINT = "/leffa_predict_vt"

# Lower-Body Leffa Parameters (DressCode backbone)
REF_ACCELERATION = False
STEP = 30                  # integer
SCALE = 2.5                # float
SEED = 42                  # integer
VT_MODEL_TYPE = "dress_code"
VT_GARMENT_TYPE = "lower_body"
VT_REPAINT = False


def check_prerequisites() -> dict:
    """Verify input assets exist before calling remote API."""
    if not PERSON_IMAGE.exists():
        raise FileNotFoundError(f"Missing person reference image: {PERSON_IMAGE}")
    if not GARMENT_IMAGE.exists():
        raise FileNotFoundError(f"Missing garment reference image: {GARMENT_IMAGE}")

    info = {
        "person_image": str(PERSON_IMAGE),
        "person_size_kb": PERSON_IMAGE.stat().st_size // 1024,
        "garment_image": str(GARMENT_IMAGE),
        "garment_size_kb": GARMENT_IMAGE.stat().st_size // 1024,
        "garment_name": GARMENT_NAME,
        "garment_id": GARMENT_ID,
    }
    print(f"✅ Assets verified:")
    print(f"   Person:  {PERSON_IMAGE.name} ({info['person_size_kb']} KB)")
    print(f"   Garment: {GARMENT_IMAGE.name} ({info['garment_size_kb']} KB) — '{GARMENT_NAME}' (ID #{GARMENT_ID})")
    return info


def get_auth_token() -> str | None:
    """Safely retrieve Hugging Face token from environment or local cache."""
    token = os.environ.get("HF_TOKEN") or os.environ.get("HUGGING_FACE_HUB_TOKEN")
    if not token:
        try:
            import huggingface_hub
            token = huggingface_hub.get_token()
        except Exception:
            token = None
    return token


def verify_authentication(token: str | None) -> dict:
    """Verify Hugging Face token validity without exposing the secret."""
    if not token:
        return {"authenticated": False, "username": None, "error": "HF_TOKEN not found in environment"}

    try:
        import huggingface_hub
        user_info = huggingface_hub.whoami(token=token)
        username = user_info.get("name") or user_info.get("fullname")
        return {
            "authenticated": True,
            "username": username,
            "plan": user_info.get("plan"),
            "error": None,
        }
    except Exception as e:
        return {
            "authenticated": False,
            "username": None,
            "error": f"Token verification failed: {type(e).__name__}: {e}",
        }


def run_leffa_lower_body_test(prereqs: dict):
    from gradio_client import Client, handle_file

    token = get_auth_token()
    auth_info = verify_authentication(token)

    if not auth_info["authenticated"]:
        err_msg = auth_info["error"]
        print(f"\n❌ AUTHENTICATION CHECK FAILED: {err_msg}")
        print("   Inference aborted per instructions to prevent unauthenticated ZeroGPU quota exhaustion.")
        return {"status": "AUTH_FAILED", "error": err_msg, "elapsed_s": 0, "auth_info": auth_info}

    print(f"\n🔒 Hugging Face Authentication Verified:")
    print(f"   Account: {auth_info['username']} (Plan: {auth_info.get('plan', 'free')})")
    print(f"   Token:   [REDACTED — Present and Active]")

    print(f"\n🔌 Connecting to Hugging Face Space: {SPACE_ID} with authenticated client...")
    t_conn = time.monotonic()
    try:
        client = Client(SPACE_ID, token=token)
        conn_time = round(time.monotonic() - t_conn, 2)
        print(f"   ✅ Connected successfully in {conn_time}s")
    except Exception as e:
        err = f"Failed to connect to {SPACE_ID}: {type(e).__name__}: {e}"
        print(f"   ❌ {err}")
        return {"status": "BLOCKED", "error": err, "elapsed_s": 0, "auth_info": auth_info}

    print(f"\n🚀 Submitting LOWER-BODY virtual try-on inference to {ENDPOINT}...")
    print(f"   Garment:      {GARMENT_NAME} (ID #{GARMENT_ID})")
    print(f"   Garment Type: {VT_GARMENT_TYPE}")
    print(f"   Model Type:   {VT_MODEL_TYPE} (DressCode)")
    print(f"   Denoise Step: {STEP} (int)")
    print(f"   Guidance:     {SCALE} (float)")
    print(f"   Seed:         {SEED} (int)")
    print("   Waiting for remote GPU execution (ZeroGPU queue)...")

    t_start = time.monotonic()
    try:
        result = client.predict(
            src_image_path=handle_file(str(PERSON_IMAGE)),
            ref_image_path=handle_file(str(GARMENT_IMAGE)),
            ref_acceleration=bool(REF_ACCELERATION),
            step=int(STEP),
            scale=float(SCALE),
            seed=int(SEED),
            vt_model_type=str(VT_MODEL_TYPE),
            vt_garment_type=str(VT_GARMENT_TYPE),
            vt_repaint=bool(VT_REPAINT),
            api_name=ENDPOINT,
        )
        elapsed_s = round(time.monotonic() - t_start, 2)
        print(f"\n   🎉 Lower-Body Inference SUCCESS in {elapsed_s}s!")
        return {"status": "SUCCESS", "result": result, "elapsed_s": elapsed_s, "auth_info": auth_info}
    except Exception as e:
        elapsed_s = round(time.monotonic() - t_start, 2)
        err = f"{type(e).__name__}: {e}"
        print(f"\n   ❌ Lower-Body Inference FAILED after {elapsed_s}s: {err}")
        return {"status": "FAILED", "error": err, "elapsed_s": elapsed_s, "auth_info": auth_info}


def save_and_report(prereqs: dict, test_res: dict) -> Path:
    timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
    saved_files = {}

    if test_res.get("status") == "SUCCESS" and test_res.get("result"):
        raw_result = test_res["result"]
        gen_img_path = raw_result[0] if len(raw_result) > 0 else None
        mask_path = raw_result[1] if len(raw_result) > 1 else None
        densepose_path = raw_result[2] if len(raw_result) > 2 else None

        if gen_img_path and Path(gen_img_path).exists():
            out_img = OUTPUT_DIR / f"result_leffa_lower_garment44581_bo2_{timestamp}.png"
            shutil.copy2(gen_img_path, out_img)
            saved_files["generated_image"] = str(out_img)
            saved_files["generated_size_kb"] = out_img.stat().st_size // 1024
            print(f"   💾 Saved Lower-Body Try-On Image:  {out_img.name} ({saved_files['generated_size_kb']} KB)")

        if mask_path and Path(mask_path).exists():
            out_mask = OUTPUT_DIR / f"mask_leffa_lower_garment44581_bo2_{timestamp}.png"
            shutil.copy2(mask_path, out_mask)
            saved_files["generated_mask"] = str(out_mask)
            print(f"   💾 Saved Lower-Body Mask:         {out_mask.name}")

        if densepose_path and Path(densepose_path).exists():
            out_dp = OUTPUT_DIR / f"densepose_leffa_lower_garment44581_bo2_{timestamp}.png"
            shutil.copy2(densepose_path, out_dp)
            saved_files["generated_densepose"] = str(out_dp)
            print(f"   💾 Saved Lower-Body DensePose:     {out_dp.name}")

    report = {
        "phase": "7.5 — Leffa Lower-Body Virtual Try-On Test",
        "timestamp": datetime.now().isoformat(),
        "space": SPACE_ID,
        "endpoint": ENDPOINT,
        "status": test_res.get("status"),
        "elapsed_seconds": test_res.get("elapsed_s"),
        "auth_info": test_res.get("auth_info"),
        "inputs": prereqs,
        "parameters": {
            "ref_acceleration": REF_ACCELERATION,
            "step": STEP,
            "scale": SCALE,
            "seed": SEED,
            "vt_model_type": VT_MODEL_TYPE,
            "vt_garment_type": VT_GARMENT_TYPE,
            "vt_repaint": VT_REPAINT,
        },
        "saved_files": saved_files,
        "error": test_res.get("error", None),
    }

    report_path = OUTPUT_DIR / f"run_report_leffa_lower_bo2_{timestamp}.json"
    with open(report_path, "w", encoding="utf-8") as f:
        json.dump(report, f, indent=2)

    print(f"\n📄 Test report saved: {report_path.name}")
    return report_path


def main():
    print("=" * 65)
    print(" DressMe BO2 — Phase 7.5: Leffa Lower-Body Virtual Try-On Test")
    print("=" * 65)
    prereqs = check_prerequisites()
    test_res = run_leffa_lower_body_test(prereqs)
    save_and_report(prereqs, test_res)
    print("=" * 65)


if __name__ == "__main__":
    main()

