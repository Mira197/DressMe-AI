"""Explicit real-image CPU/API validation; no Groq or simulated reconstruction.

Run with --image <authorized photo>. Uses a fresh isolated BO1 API directory;
retains the genuine GLB and a non-sensitive result report in ignored storage.
"""
from __future__ import annotations

import argparse
import json
import os
from pathlib import Path
from tempfile import mkdtemp
from time import monotonic, sleep


class ChatDisabled:
    """Unrelated chat dependency: fail immediately if this validation calls it."""
    def bind_tools(self, tools, **kwargs):
        return self

    def invoke(self, *args, **kwargs):
        raise RuntimeError("Chat is disabled during real reconstruction validation")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--image", required=True, type=Path)
    parser.add_argument("--resolution", type=int, choices=(128, 192, 256), default=128)
    parser.add_argument("--engine", choices=("v5", "v9"), default="v5")
    args = parser.parse_args()
    if not args.image.is_file():
        parser.error("The authorized local image is missing")
    os.environ.update(BO1_ENABLE_DEV_API="1", BO1_3D_MODE="local",
                      BO1_3D_DEVICE="cpu", BO1_3D_ALLOW_CPU="1",
                      BO1_3D_MESH_RESOLUTION=str(args.resolution),
                      HF_HUB_OFFLINE="1", TRANSFORMERS_OFFLINE="1")
    import torch
    torch.set_num_threads(6)
    from fastapi.testclient import TestClient
    from ai.bo1_aya.bo1_aya_api import create_app
    from ai.bo1_aya.bo1_aya_3d_studio_service import BO1_ROOT, BO1AyaTripoSRV5Service, validate_glb
    from ai.bo1_aya.bo1_aya_3d_studio_api import PREFIX
    root = Path(mkdtemp(prefix="bo1_aya_real_cpu_", dir=BO1_ROOT / ".cache"))
    if args.engine == "v9":
        from ai.bo1_aya.bo1_aya_v9_service import BO1AyaV9Service
        service = BO1AyaV9Service()
    else:
        service = BO1AyaTripoSRV5Service()
    app = create_app(llm=ChatDisabled(), root=root, studio_service=service)
    started = monotonic()
    try:
        with TestClient(app) as client:
            status = client.get(PREFIX + "/status")
            print("READINESS", status.status_code, status.json(), flush=True)
            if not status.json()["available"]:
                raise RuntimeError("Real local runtime is not ready")
            mime = {".png": "image/png", ".jpg": "image/jpeg", ".jpeg": "image/jpeg", ".webp": "image/webp"}[args.image.suffix.lower()]
            response = client.post(PREFIX + "/reconstruct", content=args.image.read_bytes(), headers={"Content-Type": mime})
            response.raise_for_status()
            job = response.json()
            print("SUBMITTED", response.status_code, job["job_id"], flush=True)
            last_stage = None
            while True:
                job = client.get(PREFIX + "/jobs/" + job["job_id"]).json()
                if job["stage"] != last_stage:
                    print("STAGE", job["stage"], round(monotonic() - started, 2), flush=True)
                    last_stage = job["stage"]
                if job["status"] in {"completed", "failed"}:
                    break
                sleep(2)
            if job["status"] != "completed":
                raise RuntimeError(job["error"])
            download = client.get(job["model_url"])
            download.raise_for_status()
            output = next(root.rglob("bo1_aya_model.glb"))
            validate_glb(output)
            import trimesh
            scene = trimesh.load(output, force="scene")
            vertices = sum(len(g.vertices) for g in scene.geometry.values())
            faces = sum(len(g.faces) for g in scene.geometry.values())
            assert vertices > 0 and faces > 0
            report = {"real_inference": True, "device": "cpu", "resolution": args.resolution,
                      "job": job, "download_http": download.status_code, "bytes": len(download.content),
                      "vertices": vertices, "faces": faces, "elapsed_seconds": round(monotonic() - started, 2)}
            (root / "bo1_aya_real_result.json").write_text(json.dumps(report, indent=2), encoding="utf-8")
            print("REAL_RESULT", json.dumps(report), flush=True)
            print("OUTPUT", output, flush=True)
    finally:
        service.close()


if __name__ == "__main__":
    main()
