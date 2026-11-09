"""Temporary, token-authenticated BO1 GPU compute API; no wardrobe, Groq or shared BOs."""
from __future__ import annotations

from contextlib import asynccontextmanager
from pathlib import Path
from uuid import UUID, uuid4
import secrets

from fastapi import FastAPI, HTTPException, Request
from fastapi.responses import FileResponse, JSONResponse
from starlette.concurrency import run_in_threadpool

from ai.bo1_aya.bo1_aya_3d_studio_service import BO1AyaTripoSRV5Service, BO1_ROOT
from ai.bo1_aya.bo1_aya_3d_studio_api import StudioJobs
from ai.bo1_aya.bo1_aya_3d_remote_service import PROTOCOL, REMOTE_PREFIX, file_sha256


def create_colab_app(*, checkpoint: Path, token: str, loader: Path | None = None, root: Path | None = None, service=None):
    if not 32 <= len(token) <= 512 or any(ord(char) < 33 or ord(char) > 126 for char in token):
        raise ValueError("A 32-512 character ASCII API secret is required")
    checkpoint = Path(checkpoint)
    if not checkpoint.is_file():
        raise FileNotFoundError("bo1_aya_v5_best.pt is missing from the selected Drive path")
    loader = Path(loader) if loader is not None else checkpoint.with_name("bo1_aya_v5_loader.py")
    if service is None and not loader.is_file():
        raise FileNotFoundError("bo1_aya_v5_loader.py is missing beside the selected existing checkpoint")
    fingerprint = file_sha256(checkpoint)
    runtime = service if service is not None else BO1AyaTripoSRV5Service(checkpoint=checkpoint, loader=loader)
    # Remote output store is per session. Its identity is not supplied by HTTP clients.
    principal = type("ColabOwner", (), {"user_id": uuid4()})()
    jobs = StudioJobs(root or BO1_ROOT / ".cache/bo1_aya_colab", principal, runtime)
    instance_id = str(uuid4())
    initialized = False

    @asynccontextmanager
    async def lifespan(app):
        nonlocal initialized
        try:
            await run_in_threadpool(runtime.warmup_gpu)
            if file_sha256(checkpoint) != fingerprint:
                raise RuntimeError("Checkpoint changed during initialization")
            initialized = True
            yield
        finally:
            initialized = False
            await run_in_threadpool(jobs.close)
            if service is None:
                runtime.close()

    app = FastAPI(title="BO1 Aya temporary GPU compute", lifespan=lifespan, docs_url=None, redoc_url=None, openapi_url=None)

    @app.middleware("http")
    async def authenticate(request: Request, call_next):
        header = request.headers.get("authorization", "")
        supplied = header[7:] if header.startswith("Bearer ") else ""
        if not secrets.compare_digest(supplied.encode("utf-8"), token.encode("utf-8")):
            return JSONResponse({"detail": "Authentication required"}, status_code=401, headers={"WWW-Authenticate": "Bearer"})
        # No CORS: browser never contacts the tunnel or receives its token.
        return await call_next(request)

    @app.get(REMOTE_PREFIX + "/health")
    def health():
        status = runtime.public_status()
        ready = initialized and status["available"] and status["loaded"] and status["cuda_available"] and status["device"] == "cuda"
        with jobs._lock:
            accepting = not jobs._busy
        return {"protocol": PROTOCOL, "model": "triposr-v5", "checkpoint_sha256": fingerprint,
                "instance_id": instance_id, "ready": bool(ready), "model_loaded": bool(status["loaded"]),
                "cuda_available": bool(status["cuda_available"]), "device": status["device"], "accepting": bool(accepting)}

    def public(record):
        # Never publish the internal local API URL or filesystem paths.
        return {key: value for key, value in record.items() if key != "model_url"} | {
            "instance_id": instance_id, "checkpoint_sha256": fingerprint}

    @app.post(REMOTE_PREFIX + "/jobs", status_code=202)
    async def submit(request: Request):
        if not initialized:
            raise HTTPException(503, "GPU initialization incomplete")
        try:
            request_id = UUID(request.headers.get("x-bo1-request-id", ""))
        except ValueError:
            raise HTTPException(422, "X-BO1-Request-ID UUID required") from None
        extension = {"image/png": ".png", "image/jpeg": ".jpg", "image/webp": ".webp"}.get(request.headers.get("content-type", "").split(";")[0].lower())
        if extension is None:
            raise HTTPException(415, "JPEG, PNG or WEBP required")
        chunks, size = [], 0
        async for chunk in request.stream():
            size += len(chunk)
            if size > 25 * 1024 * 1024:
                raise HTTPException(413, "Image exceeds 25 MB")
            chunks.append(chunk)
        return public(await run_in_threadpool(jobs.submit, b"".join(chunks), extension, request_id=request_id))

    @app.get(REMOTE_PREFIX + "/jobs/{job_id}")
    def get_job(job_id: UUID):
        return public(jobs.get(job_id))

    @app.get(REMOTE_PREFIX + "/models/{job_id}.glb")
    def download(job_id: UUID):
        record = jobs.get(job_id)
        path = jobs.model_path(job_id)
        return FileResponse(path, media_type="model/gltf-binary", headers={"Cache-Control": "private, no-store",
            "X-Content-Type-Options": "nosniff", "X-BO1-Instance-ID": instance_id,
            "X-BO1-Checkpoint-SHA256": fingerprint, "X-BO1-Source-SHA256": record["source_sha256"],
            "X-BO1-GLB-SHA256": file_sha256(path)})

    return app
