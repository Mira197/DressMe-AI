"""Authenticated, bounded asynchronous reconstruction in the existing BO1 API."""
from __future__ import annotations

from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timezone
from hashlib import sha256
from io import BytesIO
from pathlib import Path
from threading import Lock
from uuid import UUID, uuid4
import json
import warnings

from fastapi import HTTPException, Request
from fastapi.responses import FileResponse
from PIL import Image, UnidentifiedImageError

from ai.bo1_aya.bo1_aya_3d_studio_service import BO1AyaTripoSRV5Service, BO1_ROOT, StudioUnavailable, validate_glb

PREFIX = "/api/bo1-aya/3d-studio"


def validate_upload(data: bytes, extension: str) -> None:
    if not data or len(data) > 25 * 1024 * 1024:
        raise HTTPException(413, "L'image doit faire entre 1 octet et 25 Mo")
    try:
        with warnings.catch_warnings():
            warnings.simplefilter("error", Image.DecompressionBombWarning)
            with Image.open(BytesIO(data)) as image:
                expected = {".jpg": "JPEG", ".jpeg": "JPEG", ".png": "PNG", ".webp": "WEBP"}.get(extension)
                if image.format != expected or image.width * image.height > 20_000_000 or min(image.size) < 16:
                    raise ValueError("Invalid image dimensions/format")
                image.verify()
    except (UnidentifiedImageError, OSError, ValueError, Image.DecompressionBombError, Image.DecompressionBombWarning) as error:
        raise HTTPException(422, "Image invalide : JPEG, PNG ou WEBP, dimensions de 16 pixels minimum et 20 mégapixels maximum") from error


class StudioJobs:
    """Owns its worker; owner-specific file storage, never wardrobe SQLite/Qdrant."""
    def __init__(self, root: Path, principal, service=None):
        self.root = (Path(root) / "bo1_aya_3d_studio" / f"bo1_aya_owner_{principal.user_id.hex}").resolve()
        if not self.root.is_relative_to(BO1_ROOT.resolve()):
            raise ValueError("3D output storage must stay inside BO1")
        if service is None:
            from ai.bo1_aya.bo1_aya_3d_remote_service import configured_studio_service
            self.service = configured_studio_service()
        else:
            self.service = service
        self._owns_service = service is None
        self._executor = ThreadPoolExecutor(max_workers=1, thread_name_prefix="bo1_aya_3d")
        self._lock = Lock()
        self._jobs: dict[str, dict] = {}
        self._busy = False
        self._variant_lock = Lock()

    def close(self):
        self._executor.shutdown(wait=True, cancel_futures=True)
        if self._owns_service:
            self.service.close()

    def _paths(self, job_id: UUID):
        folder = (self.root / f"bo1_aya_{job_id.hex}").resolve()
        if not folder.is_relative_to(self.root):
            raise HTTPException(404, "Modèle indisponible")
        return folder, folder / "bo1_aya_model.glb", folder / "bo1_aya_job.json"

    def get(self, job_id: UUID):
        with self._lock:
            job = self._jobs.get(str(job_id))
            if job:
                return self._artifact_provenance(dict(job), job_id)
        _, output, manifest = self._paths(job_id)
        try:
            record = json.loads(manifest.read_text(encoding="utf-8"))
            if record["job_id"] != str(job_id) or record["status"] != "completed" or not output.is_file():
                raise ValueError("Unavailable")
            return self._artifact_provenance(record, job_id)
        except (OSError, ValueError, KeyError):
            raise HTTPException(404, "Reconstruction introuvable pour ce principal") from None

    def _artifact_provenance(self, record, job_id):
        """Read-only enrichment from a sidecar bound to these exact artifact bytes.

        Historic jobs without evidence remain unknown; current service settings
        must never be attributed to previously generated artifacts.
        """
        if record.get("status") != "completed" or record.get("model") != "triposr-v9":
            return record
        _, output, _ = self._paths(job_id)
        try:
            proof = json.loads(output.with_name(output.stem + "_v9_provenance.json").read_text(encoding="utf-8"))
            if (not isinstance(proof, dict)
                    or proof.get("source_sha256") != record.get("source_sha256")
                    or proof.get("model") != record.get("model")
                    or proof.get("glb_sha256") != sha256(output.read_bytes()).hexdigest()):
                return {**record, "provenance_verified": False, "texture_strategy": None,
                        "material_profile": None, "appearance_completion": None}
            return {**record, "provenance_verified": True,
                    **{key: proof.get(key) for key in
                       ("texture_strategy", "glb_sha256", "front_axis", "v7_sha256", "v9g_sha256",
                        "material_profile", "appearance_completion")}}
        except (OSError, ValueError, TypeError):
            return {**record, "provenance_verified": False, "texture_strategy": None,
                    "material_profile": None, "appearance_completion": None}

    def submit(self, data: bytes, extension: str, *, request_id: UUID | None = None):
        validate_upload(data, extension)
        source_hash = sha256(data).hexdigest()
        if request_id is not None:
            try:
                previous = self.get(request_id)
            except HTTPException as error:
                if error.status_code != 404:
                    raise
            else:
                if previous["source_sha256"] != source_hash:
                    raise HTTPException(409, "Identifiant déjà lié à une autre image")
                return previous
        status = self.service.public_status()
        if not status["available"]:
            raise HTTPException(503, "Configuration TripoSR incomplète : " + " ; ".join(status["missing"]))
        with self._lock:
            if request_id is not None and str(request_id) in self._jobs:
                previous = self._jobs[str(request_id)]
                if previous["source_sha256"] != source_hash:
                    raise HTTPException(409, "Identifiant déjà lié à une autre image")
                return dict(previous)
            if self._busy:
                raise HTTPException(429, "Une reconstruction BO1 est déjà en cours. Attendez sa fin.", headers={"Retry-After": "10"})
            if len(self._jobs) >= 100:
                raise HTTPException(429, "Limite de session atteinte. Redémarrez le service pour continuer.")
            job_id = request_id or uuid4()
            folder, output, manifest = self._paths(job_id)
            if folder.exists():
                raise HTTPException(409, "Une tâche antérieure existe déjà ; aucune inférence relancée")
            folder.mkdir(parents=True, exist_ok=False)
            source = folder / ("bo1_aya_input" + extension)
            source.write_bytes(data)
            job = {"job_id": str(job_id), "status": "queued", "stage": "queued", "model": status.get("model", "triposr-v5"),
                   "source_sha256": source_hash, "created_at": datetime.now(timezone.utc).isoformat(),
                   "model_url": None, "error": None,
                   "checkpoint": status.get("checkpoint"), "artifact_filename": output.name,
                   "texture_strategy": status.get("texture_strategy")}
            self._jobs[str(job_id)] = job
            self._busy = True
            initial = dict(job)
            try:
                self._executor.submit(self._run, job_id, source, output, manifest)
            except Exception:
                self._busy = False
                self._jobs.pop(str(job_id), None)
                source.unlink(missing_ok=True)
                raise
            return initial

    def _run(self, job_id, source, output, manifest):
        def stage(value):
            with self._lock:
                self._jobs[str(job_id)].update(status="processing", stage=value)
        try:
            self.service.reconstruct_3d(source, output, progress=stage)
            validate_glb(output)
            with self._lock:
                record = {**self._jobs[str(job_id)], "status": "completed", "stage": "completed",
                          "model_url": f"{PREFIX}/models/{job_id}.glb"}
            record = self._artifact_provenance(record, job_id)
            temporary = manifest.with_suffix(".tmp")
            temporary.write_text(json.dumps(record), encoding="utf-8")
            temporary.replace(manifest)
            with self._lock:
                self._jobs[str(job_id)].update(record)
        except Exception as error:
            message = "Reconstruction TripoSR échouée. Vérifiez les dépendances, la mémoire et la compatibilité du runtime. Aucun modèle de remplacement utilisé."
            if isinstance(error, StudioUnavailable):
                message = str(error)
            elif isinstance(error, MemoryError) or "out of memory" in str(error).lower():
                message = "Mémoire insuffisante pour TripoSR. Aucun modèle de remplacement utilisé."
            with self._lock:
                self._jobs[str(job_id)].update(status="failed", stage="failed", error=message, model_url=None)
            output.unlink(missing_ok=True)
        finally:
            source.unlink(missing_ok=True)
            with self._lock:
                self._busy = False

    def model_path(self, job_id: UUID):
        if self.get(job_id)["status"] != "completed":
            raise HTTPException(409, "Le modèle n'est pas disponible")
        _, output, _ = self._paths(job_id)
        if output.is_symlink() or not output.is_file():
            raise HTTPException(404, "Modèle indisponible")
        validate_glb(output)
        return output

    def smooth_variant(self, job_id: UUID):
        """Explicit, idempotent derived artifact; never overwrites reconstruction."""
        if self.get(job_id).get("model") == "triposr-v9":
            raise HTTPException(409, "Le lissage V5 ne prend pas en charge les coutures UV V9 ; le GLB original est conservé.")
        with self._variant_lock:
            original = self.model_path(job_id)
            original_hash = sha256(original.read_bytes()).hexdigest()
            record_path = original.parent / "bo1_aya_smoothed_v1.json"
            output = original.parent / "bo1_aya_smoothed_v1.glb"
            if record_path.exists():
                record = json.loads(record_path.read_text(encoding="utf-8"))
                if record.get("original_sha256") != original_hash or not output.is_file():
                    raise HTTPException(409, "La copie lissée ne correspond plus au GLB original")
                self.smooth_path(job_id)
                return record
            if output.exists():
                raise HTTPException(409, "Copie de comparaison incomplète ; le GLB original reste intact")
            import trimesh
            from ai.bo1_aya.bo1_aya_mesh_refinement import conservative_smooth_copy
            from time import perf_counter
            started = perf_counter()
            try:
                mesh = trimesh.load(original, force="mesh", process=False)
                result, metrics = conservative_smooth_copy(mesh)
                temporary = output.with_suffix(".tmp")
                result.export(temporary, file_type="glb", include_normals=True)
                validate_glb(temporary)
                temporary.replace(output)
                record = {"job_id": str(job_id), "original_sha256": original_hash,
                          "model_sha256": sha256(output.read_bytes()).hexdigest(),
                          "source_sha256": self.get(job_id)["source_sha256"],
                          "model_url": f"{PREFIX}/jobs/{job_id}/smoothed.glb",
                          "seconds": round(perf_counter() - started, 4), "metrics": metrics}
                draft = record_path.with_suffix(".tmp")
                draft.write_text(json.dumps(record), encoding="utf-8")
                draft.replace(record_path)
                return record
            except (ValueError, OSError) as error:
                raise HTTPException(422, "Lissage conservateur refusé ; votre GLB original est conservé") from error

    def smooth_path(self, job_id: UUID):
        original = self.model_path(job_id)
        output = original.parent / "bo1_aya_smoothed_v1.glb"
        if not (original.parent / "bo1_aya_smoothed_v1.json").is_file() or output.is_symlink() or not output.is_file():
            raise HTTPException(404, "Copie lissée indisponible")
        record = json.loads((original.parent / "bo1_aya_smoothed_v1.json").read_text(encoding="utf-8"))
        if (record.get("job_id") != str(job_id) or record.get("source_sha256") != self.get(job_id)["source_sha256"]
                or record.get("original_sha256") != sha256(original.read_bytes()).hexdigest()
                or record.get("model_sha256") != sha256(output.read_bytes()).hexdigest()):
            raise HTTPException(409, "La copie ne correspond plus à son original")
        validate_glb(output)
        return output


def register_3d_studio_routes(app, *, jobs: StudioJobs, image_body):
    from ai.bo1_aya.bo1_aya_studio_demo import demo_descriptor, demo_path

    @app.get(PREFIX + "/demo")
    def demo():
        return demo_descriptor()

    @app.get(PREFIX + "/demo/model.glb")
    def demo_model(download: bool = False):
        return FileResponse(demo_path(), media_type="model/gltf-binary",
            filename="bo1_aya_reference_v9x_final.glb" if download else None,
            headers={"Cache-Control": "private, no-store", "X-Content-Type-Options": "nosniff"})

    @app.get(PREFIX + "/status")
    def status():
        state = jobs.service.public_status()
        return {**state, "appearance": state.get("appearance", "vertex_colors"),
                "uv_texturing": state.get("uv_texturing", False), "demo_available": demo_descriptor()["available"]}

    @app.post(PREFIX + "/reconstruct", status_code=202)
    async def reconstruct(request: Request):
        data, extension = await image_body(request)
        from starlette.concurrency import run_in_threadpool
        return await run_in_threadpool(jobs.submit, data, extension)

    @app.get(PREFIX + "/jobs/{job_id}")
    def get_job(job_id: UUID):
        return jobs.get(job_id)

    @app.get(PREFIX + "/models/{job_id}.glb")
    def get_model(job_id: UUID, download: bool = False):
        return FileResponse(jobs.model_path(job_id), media_type="model/gltf-binary",
            filename=f"bo1_aya_{'v9' if jobs.get(job_id).get('model') == 'triposr-v9' else 'v5'}_{job_id}.glb" if download else None,
            headers={"Cache-Control": "private, no-store", "X-Content-Type-Options": "nosniff"})

    @app.post(PREFIX + "/jobs/{job_id}/smooth")
    async def smooth(job_id: UUID):
        from starlette.concurrency import run_in_threadpool
        return await run_in_threadpool(jobs.smooth_variant, job_id)

    @app.get(PREFIX + "/jobs/{job_id}/smoothed.glb")
    def smooth_model(job_id: UUID, download: bool = False):
        return FileResponse(jobs.smooth_path(job_id), media_type="model/gltf-binary",
            filename=f"bo1_aya_v5_{job_id}_smooth.glb" if download else None,
            headers={"Cache-Control": "private, no-store", "X-Content-Type-Options": "nosniff"})
