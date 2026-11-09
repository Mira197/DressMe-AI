"""Server-only authenticated Colab adapter. No implicit local fallback or POST retry."""
from __future__ import annotations

from hashlib import sha256
from ipaddress import ip_address
from pathlib import Path
from time import monotonic, sleep
from urllib.parse import urlsplit
from uuid import UUID, uuid4
import os
import re
import json

import httpx

from ai.bo1_aya.bo1_aya_3d_studio_service import BO1AyaTripoSRV5Service, CHECKPOINT_PATH, StudioUnavailable, validate_glb

PROTOCOL = "bo1-triposr-v5/1"
REMOTE_PREFIX = "/bo1-aya/v1"
STAGES = {"queued", "loading_model", "preprocessing", "inference", "extracting_mesh", "exporting", "completed", "failed"}


class RemoteConnectionError(StudioUnavailable):
    pass


def file_sha256(path: Path) -> str:
    value = sha256()
    with path.open("rb") as source:
        for chunk in iter(lambda: source.read(1024 * 1024), b""):
            value.update(chunk)
    return value.hexdigest()


class BO1RemoteStudioService:
    def __init__(self, *, client=None, checkpoint: Path = CHECKPOINT_PATH, poll_interval: float = 2):
        self._url = os.environ.get("BO1_3D_REMOTE_URL", "").strip().rstrip("/")
        self._token = os.environ.get("BO1_3D_REMOTE_TOKEN", "")
        self._configuration_error = None
        try:
            parts = urlsplit(self._url)
            if parts.scheme != "https" or not parts.hostname or parts.username or parts.password or parts.query or parts.fragment or parts.path not in {"", "/"} or parts.port not in {None, 443}:
                raise ValueError()
            host = parts.hostname.lower()
            if host == "localhost" or host.endswith((".localhost", ".local")):
                raise ValueError()
            try:
                address = ip_address(host)
            except ValueError:
                address = None
            if address is not None and not address.is_global:
                raise ValueError()
        except ValueError:
            self._configuration_error = "BO1_3D_REMOTE_URL doit être une origine HTTPS publique sans chemin, identifiants ou paramètres."
        if not 32 <= len(self._token) <= 512 or any(ord(char) < 33 or ord(char) > 126 for char in self._token):
            self._configuration_error = "Configurer BO1_3D_REMOTE_TOKEN avec un secret ASCII de 32 à 512 caractères."
        expected = os.environ.get("BO1_3D_REMOTE_CHECKPOINT_SHA256", "").lower()
        if not expected and Path(checkpoint).is_file():
            try:
                expected = file_sha256(Path(checkpoint))
            except OSError:
                self._configuration_error = "Checkpoint V5 local illisible ; configurez son empreinte attendue."
        if not re.fullmatch(r"[0-9a-f]{64}", expected):
            self._configuration_error = "Checkpoint V5 local ou BO1_3D_REMOTE_CHECKPOINT_SHA256 requis pour vérifier le modèle distant."
        self._expected = expected
        try:
            self._deadline = float(os.environ.get("BO1_3D_REMOTE_TIMEOUT_SECONDS", "900"))
            if not 30 <= self._deadline <= 3600:
                raise ValueError()
        except ValueError:
            self._deadline = 900
            self._configuration_error = "BO1_3D_REMOTE_TIMEOUT_SECONDS doit être compris entre 30 et 3600."
        self._client = client or httpx.Client(timeout=httpx.Timeout(30, connect=5), follow_redirects=False, trust_env=False)
        self._owns_client = client is None
        self._poll_interval = poll_interval

    def close(self):
        if self._owns_client:
            self._client.close()

    def _headers(self):
        return {"Authorization": "Bearer " + self._token, "ngrok-skip-browser-warning": "1"}

    def _json(self, method, path, **kwargs):
        headers = {**self._headers(), **kwargs.pop("headers", {})}
        try:
            with self._client.stream(method, self._url + REMOTE_PREFIX + path, headers=headers, follow_redirects=False, **kwargs) as response:
                if response.status_code in {401, 403}:
                    raise StudioUnavailable("Authentification du service Colab refusée. Vérifiez le token côté serveur.")
                if response.status_code == 429:
                    raise StudioUnavailable("Le GPU Colab traite déjà une reconstruction. Réessayez après sa fin.")
                if response.status_code >= 300:
                    raise StudioUnavailable("Le service Colab n'est pas disponible ou a refusé cette tâche.")
                body = bytearray()
                for chunk in response.iter_bytes(16 * 1024):
                    body.extend(chunk)
                    if len(body) > 128 * 1024:
                        raise ValueError()
                data = json.loads(body)
            if not isinstance(data, dict):
                raise ValueError()
            return data
        except (httpx.HTTPError, ValueError):
            raise RemoteConnectionError("Connexion Colab interrompue ou réponse invalide. Aucune inférence relancée automatiquement.") from None

    def _health(self, *, require_accepting=True):
        if self._configuration_error:
            raise StudioUnavailable(self._configuration_error)
        data = self._json("GET", "/health", timeout=5)
        if data.get("protocol") != PROTOCOL or data.get("model") != "triposr-v5" or data.get("checkpoint_sha256") != self._expected:
            raise StudioUnavailable("Le modèle distant ne correspond pas au checkpoint TripoSR V5 attendu.")
        try:
            UUID(data["instance_id"])
        except (KeyError, ValueError, TypeError, AttributeError):
            raise StudioUnavailable("Identité de session Colab invalide.") from None
        if not all(data.get(key) is True for key in ("ready", "model_loaded", "cuda_available")) or data.get("device") != "cuda":
            raise StudioUnavailable("Le modèle V5 n'est pas encore chargé et prêt sur le GPU Colab.")
        if require_accepting and data.get("accepting") is not True:
            raise StudioUnavailable("Le GPU Colab traite déjà une reconstruction.")
        return data

    def public_status(self):
        try:
            health = self._health(require_accepting=False)
        except StudioUnavailable as error:
            return {"available": False, "device": "remote-cuda", "cuda_available": False, "weights_found": False,
                "missing": [str(error)], "warnings": [], "model": "triposr-v5", "downloads_enabled": False, "loaded": False, "mode": "remote"}
        accepting = health.get("accepting") is True
        return {"available": accepting, "device": "remote-cuda", "cuda_available": True, "weights_found": True,
            "missing": [] if accepting else ["Le GPU Colab traite déjà une reconstruction."], "warnings": ["L'image est transmise à votre session GPU Colab authentifiée."], "model": "triposr-v5",
            "downloads_enabled": False, "loaded": True, "mode": "remote"}

    def _job(self, data, job_id, source_hash, instance):
        if data.get("job_id") != str(job_id) or data.get("source_sha256") != source_hash or data.get("instance_id") != instance or data.get("checkpoint_sha256") != self._expected or data.get("model") != "triposr-v5":
            raise StudioUnavailable("La reconstruction distante n'est pas liée à cette image, ce checkpoint et cette session.")
        if data.get("status") not in {"queued", "processing", "completed", "failed"} or data.get("stage") not in STAGES:
            raise StudioUnavailable("État de reconstruction Colab invalide.")
        return data

    def reconstruct_3d(self, image_path: Path, output_glb_path: Path, *, progress=lambda stage: None):
        health = self._health()
        instance = health["instance_id"]
        content = image_path.read_bytes()
        source_hash, remote_id = sha256(content).hexdigest(), uuid4()
        provenance = {"remote_job_id": str(remote_id), "instance_id": instance, "checkpoint_sha256": self._expected,
                      "source_sha256": source_hash, "result_downloaded": False}
        provenance_path = output_glb_path.parent / "bo1_aya_remote_provenance.json"
        provenance_path.write_text(json.dumps(provenance), encoding="utf-8")
        mime = {".png": "image/png", ".jpg": "image/jpeg", ".jpeg": "image/jpeg", ".webp": "image/webp"}[image_path.suffix.lower()]
        progress("queued")
        try:
            raw = self._json("POST", "/jobs", content=content, headers={"Content-Type": mime, "X-BO1-Request-ID": str(remote_id)})
        except RemoteConnectionError:
            # A timeout may occur after acceptance. Read the known ID, NEVER repeat POST.
            raw = self._json("GET", f"/jobs/{remote_id}")
        data = self._job(raw, remote_id, source_hash, instance)
        deadline = monotonic() + self._deadline
        while data["status"] not in {"completed", "failed"}:
            if monotonic() >= deadline:
                raise StudioUnavailable("Délai Colab dépassé. La tâche distante peut continuer ; aucune relance automatique.")
            progress(data["stage"])
            sleep(self._poll_interval)
            data = self._job(self._json("GET", f"/jobs/{remote_id}"), remote_id, source_hash, instance)
        if data["status"] == "failed":
            raise StudioUnavailable("TripoSR V5 a échoué sur Colab. Consultez les diagnostics de la session GPU ; aucun GLB de remplacement utilisé.")
        progress("exporting")
        partial = output_glb_path.with_suffix(".remote.part")
        try:
            with self._client.stream("GET", self._url + REMOTE_PREFIX + f"/models/{remote_id}.glb", headers=self._headers(), follow_redirects=False) as response:
                if response.status_code != 200 or response.headers.get("x-bo1-source-sha256") != source_hash or response.headers.get("x-bo1-instance-id") != instance or response.headers.get("x-bo1-checkpoint-sha256") != self._expected:
                    raise StudioUnavailable("Le GLB distant ne correspond pas à cette tâche authentifiée.")
                expected_glb = response.headers.get("x-bo1-glb-sha256", "")
                if not re.fullmatch(r"[0-9a-f]{64}", expected_glb):
                    raise StudioUnavailable("Empreinte du GLB distant manquante.")
                total, checksum = 0, sha256()
                with partial.open("wb") as target:
                    for chunk in response.iter_bytes(1024 * 1024):
                        if monotonic() >= deadline:
                            raise StudioUnavailable("Délai de téléchargement Colab dépassé ; aucun modèle incomplet publié.")
                        total += len(chunk)
                        if total > 150 * 1024 * 1024:
                            raise StudioUnavailable("Le GLB distant dépasse la limite BO1.")
                        checksum.update(chunk); target.write(chunk)
                if checksum.hexdigest() != expected_glb:
                    raise StudioUnavailable("Le téléchargement GLB est incomplet ou corrompu.")
            validate_glb(partial)
            partial.replace(output_glb_path)
            provenance.update(result_downloaded=True, glb_sha256=checksum.hexdigest())
            provenance_path.write_text(json.dumps(provenance), encoding="utf-8")
            return output_glb_path
        except (httpx.HTTPError, ValueError):
            raise StudioUnavailable("Téléchargement GLB interrompu ou invalide. Aucun ancien modèle utilisé.") from None
        finally:
            partial.unlink(missing_ok=True)


class InvalidStudioMode:
    def public_status(self):
        return {"available": False, "device": "unconfigured", "cuda_available": False, "weights_found": False,
            "missing": ["BO1_3D_MODE doit être local ou remote."], "warnings": [], "model": "triposr-v5", "downloads_enabled": False, "loaded": False}
    def close(self):
        pass
    def reconstruct_3d(self, *args, **kwargs):
        raise StudioUnavailable("Mode de reconstruction BO1 invalide.")


def configured_studio_service():
    mode = os.environ.get("BO1_3D_MODE", "local").lower()
    engine = os.environ.get("BO1_3D_ENGINE", "v5").lower()
    if engine == "v9" and mode == "local":
        from ai.bo1_aya.bo1_aya_v9_service import BO1AyaV9Service
        return BO1AyaV9Service()
    if engine != "v5":
        raise StudioUnavailable("BO1_3D_ENGINE doit être v5 ou v9 ; V9 est local uniquement.")
    if mode == "remote":
        return BO1RemoteStudioService()
    return BO1AyaTripoSRV5Service() if mode == "local" else InvalidStudioMode()
