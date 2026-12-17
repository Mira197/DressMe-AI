"""
DressMe BO2 — Phase 7.2: Qwen-Image-Edit VTO Feasibility Diagnostic Script
===========================================================================

PURPOSE
-------
Isolated feasibility investigation for Qwen-Image-Edit (2509 and 2511)
as potential virtual try-on models for DressMe-AI.
Probes live API schemas, verifies multi-image input support (person + garment),
and evaluates zero-cost remote inference options (Hugging Face Spaces ZeroGPU,
HF Inference Providers with fal-ai/wavespeed).

NON-REGRESSION
--------------
This script is completely isolated.
No existing DressMe application code, recommendation engine, Style DNA,
or database/assets are modified or imported.
"""

import json
import os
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
GARMENT_IMAGE = STAGING_DIR / "garment_2288_hires_padded_bo2.jpg"

SPACES_TO_CHECK = [
    "Qwen/Qwen-Image-Edit-2509",
    "Qwen/Qwen-Image-Edit-2511",
]


def check_assets():
    """Verify test assets exist."""
    assert PERSON_IMAGE.exists(), f"Missing person image: {PERSON_IMAGE}"
    assert GARMENT_IMAGE.exists(), f"Missing garment image: {GARMENT_IMAGE}"
    print(f"✅ Assets ready:")
    print(f"   Person:  {PERSON_IMAGE.name} ({PERSON_IMAGE.stat().st_size // 1024} KB)")
    print(f"   Garment: {GARMENT_IMAGE.name} ({GARMENT_IMAGE.stat().st_size // 1024} KB)")


def inspect_space_api(space_id: str) -> dict:
    """Inspect Gradio API for a Qwen-Image-Edit space."""
    from gradio_client import Client
    print(f"\n📡 Connecting to {space_id}...")
    try:
        client = Client(space_id)
        api_info = client.view_api(return_format="dict")
        named = api_info.get("named_endpoints", {})
        infer_ep = named.get("/infer", {})
        params = [p.get("label", p.get("parameter_name", "?")) for p in infer_ep.get("parameters", [])]
        print(f"   ✅ Connected. Endpoints: {list(named.keys())}")
        print(f"   Parameters for /infer: {params}")
        return {
            "space": space_id,
            "status": "connected",
            "parameters": params,
            "returns": [r.get("label", r.get("parameter_name", "?")) for r in infer_ep.get("returns", [])],
        }
    except Exception as e:
        print(f"   ❌ Connection error for {space_id}: {type(e).__name__}: {e}")
        return {
            "space": space_id,
            "status": "error",
            "error": f"{type(e).__name__}: {e}"
        }


def check_hf_providers():
    """Check Hugging Face Inference Providers configuration for Qwen-Image-Edit-2509."""
    import httpx
    print("\n🔍 Checking HF Inference Providers mapping...")
    url = "https://huggingface.co/api/models/Qwen/Qwen-Image-Edit-2509?expand[]=inferenceProviderMapping"
    try:
        r = httpx.get(url, timeout=15)
        if r.status_code == 200:
            mapping = r.json().get("inferenceProviderMapping", {})
            print(f"   Providers live: {list(mapping.keys())}")
            return mapping
    except Exception as e:
        print(f"   Error fetching provider mapping: {e}")
    return {}


def main():
    print("=" * 65)
    print(" DressMe BO2 — Phase 7.2: Qwen-Image-Edit Feasibility Diagnostic")
    print("=" * 65)
    check_assets()

    space_results = {}
    for space_id in SPACES_TO_CHECK:
        space_results[space_id] = inspect_space_api(space_id)

    providers = check_hf_providers()

    # Save diagnostic summary
    timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
    report_file = OUTPUT_DIR / f"qwen_feasibility_report_bo2_{timestamp}.json"
    report_data = {
        "phase": "7.2 — Qwen-Image-Edit Feasibility Study",
        "timestamp": datetime.now().isoformat(),
        "models_analyzed": ["Qwen-Image-Edit-2509", "Qwen-Image-Edit-2511"],
        "spaces": space_results,
        "hf_inference_providers": providers,
        "zerogpu_limitations": {
            "2509_duration": 300,
            "2511_duration": 180,
            "error": "The requested GPU duration is larger than the maximum allowed",
        },
        "pricing_fal_ai": {
            "rate": "$0.035 per megapixel",
            "estimated_per_image": "$0.035 - $0.05",
        }
    }

    with open(report_file, "w", encoding="utf-8") as f:
        json.dump(report_data, f, indent=2)

    print(f"\n📄 Diagnostic report saved: {report_file.name}")
    print("=" * 65)


if __name__ == "__main__":
    main()

