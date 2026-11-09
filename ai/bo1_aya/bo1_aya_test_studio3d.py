"""Studio HTTP/storage tests with explicit synthetic meshes, never real reconstruction claims."""
from contextlib import contextmanager
from io import BytesIO
from pathlib import Path
from tempfile import TemporaryDirectory
from threading import Event
from time import monotonic, sleep
from types import SimpleNamespace
from uuid import uuid4
import json
import struct
import sys

import pytest
from fastapi.testclient import TestClient
from PIL import Image

from ai.bo1_aya.bo1_aya_api import create_app
from ai.bo1_aya.bo1_aya_3d_studio_service import BO1AyaTripoSRV5Service, TripoSRV5Status, BO1_ROOT, validate_glb
from ai.bo1_aya.bo1_aya_3d_studio_api import StudioJobs, PREFIX
from ai.bo1_aya.bo1_aya_test_agent import ScriptedModel
from ai.bo1_aya.bo1_aya_test_api import OfflineAttributeAnalyzer
from ai.bo1_aya.bo1_aya_vector_repository import AuthenticatedUser


def triangle_glb():
    """Handmade triangle fixture ONLY for offline HTTP/export validation tests."""
    binary = struct.pack("<9f", 0, 0, 0, 1, 0, 0, 0, 1, 0)
    scene = {"asset": {"version": "2.0"}, "scene": 0, "scenes": [{"nodes": [0]}],
        "nodes": [{"mesh": 0}], "meshes": [{"primitives": [{"attributes": {"POSITION": 0}}]}],
        "buffers": [{"byteLength": len(binary)}], "bufferViews": [{"buffer": 0, "byteLength": len(binary)}],
        "accessors": [{"bufferView": 0, "componentType": 5126, "count": 3, "type": "VEC3", "min": [0, 0, 0], "max": [1, 1, 0]}]}
    data = json.dumps(scene).encode()
    data += b" " * (-len(data) % 4)
    return struct.pack("<4sII", b"glTF", 2, 28 + len(data) + len(binary)) + struct.pack("<II", len(data), 0x4E4F534A) + data + struct.pack("<II", len(binary), 0x004E4942) + binary


def png():
    stream = BytesIO(); Image.new("RGB", (32, 32), "ivory").save(stream, "PNG"); return stream.getvalue()


def test_artifact_provenance_is_bound_to_bytes_and_not_current_configuration():
    from hashlib import sha256
    class V9(OfflineReconstructor):
        def public_status(self):
            return {**super().public_status(), "model": "triposr-v9", "texture_strategy": "legacy"}
    with TemporaryDirectory(prefix="bo1_aya_proof_", dir=BO1_ROOT / ".cache") as tmp:
        jobs = StudioJobs(Path(tmp), AuthenticatedUser(uuid4()), V9())
        try:
            job_id = uuid4()
            folder, output, manifest = jobs._paths(job_id)
            folder.mkdir(parents=True)
            output.write_bytes(triangle_glb())
            record = {"job_id": str(job_id), "status": "completed", "model": "triposr-v9",
                      "source_sha256": "a" * 64, "texture_strategy": "legacy"}
            manifest.write_text(json.dumps(record))
            assert jobs.get(job_id)["texture_strategy"] is None
            proof = {"model": "triposr-v9", "source_sha256": "a" * 64,
                     "glb_sha256": sha256(output.read_bytes()).hexdigest(),
                     "texture_strategy": "visible_harmonized", "front_axis": "+X raw TSR",
                     "material_profile": {"material": "unknown", "texture": "smooth"},
                     "appearance_completion": {"applied": False}}
            sidecar = output.with_name(output.stem + "_v9_provenance.json")
            sidecar.write_text(json.dumps(proof))
            assert jobs.get(job_id)["texture_strategy"] == "visible_harmonized"
            assert jobs.get(job_id)["provenance_verified"] is True
            assert jobs.get(job_id)["material_profile"] == proof["material_profile"]
            assert json.loads(manifest.read_text()) == record  # no historical rewrite
            for field in ("source_sha256", "glb_sha256", "model"):
                sidecar.write_text(json.dumps({**proof, field: "wrong"}))
                assert jobs.get(job_id)["provenance_verified"] is False
                assert jobs.get(job_id)["texture_strategy"] is None
                assert jobs.get(job_id)["material_profile"] is None
        finally:
            jobs.close()


@pytest.mark.parametrize("strategy", ["legacy", "visible_plus_x", "visible_feathered", "visible_harmonized"])
def test_v9_status_names_exact_strategy_without_loading_weights(strategy):
    from dataclasses import make_dataclass
    from ai.bo1_aya.bo1_aya_v9_service import BO1AyaV9Service
    service = object.__new__(BO1AyaV9Service)
    service.status = lambda: make_dataclass("Unavailable", [("available", bool)])(False)
    service._v9_loaded = False
    service.texture_strategy = strategy
    service.v9g = Path("bo1_aya_v9g_best.pt")
    result = service.public_status()
    assert result["texture_strategy"] == strategy
    assert result["checkpoint"]["label"].endswith("/ " + strategy)


class OfflineReconstructor:
    """Explicit mock dependency; production service has no synthetic fallback."""
    def __init__(self):
        self.calls = 0; self.fail = False; self.entered = Event(); self.release = Event(); self.release.set()
    def public_status(self):
        return {"available": True, "missing": [], "warnings": [], "model": "triposr-v5", "device": "test", "downloads_enabled": False, "weights_found": False, "cuda_available": False, "loaded": False}
    def reconstruct_3d(self, source, output, *, progress):
        self.calls += 1; self.entered.set(); self.release.wait(5); progress("inference")
        if self.fail: raise RuntimeError("private path / secret must never be sent")
        output.write_bytes(triangle_glb()); return output


@contextmanager
def context(service):
    with TemporaryDirectory(prefix="bo1_aya_studio_", dir=BO1_ROOT / ".cache") as tmp:
        app = create_app(llm=ScriptedModel([]), analyzer=OfflineAttributeAnalyzer(), root=Path(tmp), studio_service=service)
        with TestClient(app) as client:
            yield client, app, Path(tmp)


@pytest.fixture
def api(monkeypatch):
    monkeypatch.setenv("BO1_ENABLE_DEV_API", "1")
    with context(OfflineReconstructor()) as result:
        yield result


def completed(client, job_id):
    deadline = monotonic() + 5
    while monotonic() < deadline:
        response = client.get(PREFIX + f"/jobs/{job_id}")
        assert response.status_code == 200
        if response.json()["status"] in {"failed", "completed"}: return response.json()
        sleep(.01)
    pytest.fail("Test worker did not finish")


def test_real_http_synthetic_worker_exports_downloads_and_survives_restart(api):
    client, app, root = api
    response = client.post(PREFIX + "/reconstruct", content=png(), headers={"Content-Type": "image/png"})
    assert response.status_code == 202
    record = completed(client, response.json()["job_id"])
    assert record["status"] == "completed" and record["source_sha256"]
    assert record["model"] == "triposr-v5"
    model = client.get(record["model_url"])
    assert model.status_code == 200 and model.content[:4] == b"glTF"
    assert client.get(record["model_url"] + "?download=true").headers["content-disposition"].startswith("attachment")
    other = StudioJobs(root, AuthenticatedUser(uuid4()), OfflineReconstructor())
    same = StudioJobs(root, app.state.principal, OfflineReconstructor())
    try:
        from fastapi import HTTPException
        from uuid import UUID
        assert same.get(UUID(record["job_id"]))["status"] == "completed"
        with pytest.raises(HTTPException): other.get(UUID(record["job_id"]))
    finally: other.close(); same.close()
    assert not list(root.rglob("bo1_aya_input*"))


@pytest.mark.parametrize("kind,body,expected", [("text/plain", b"x", 415), ("image/png", b"broken", 422), ("image/png", b"", 400), ("image/jpeg", png(), 422)])
def test_upload_validation(api, kind, body, expected):
    client, _, _ = api
    assert client.post(PREFIX + "/reconstruct", content=body, headers={"Content-Type": kind}).status_code == expected


def test_unknown_invalid_path_origin_and_host(api):
    client, _, _ = api
    assert client.get(PREFIX + f"/jobs/{uuid4()}").status_code == 404
    assert client.get(PREFIX + "/models/not-a-uuid.glb").status_code == 422
    assert client.get(PREFIX + "/status", headers={"Origin": "http://evil.example"}).status_code == 403
    assert client.get("http://evil.example" + PREFIX + "/status").status_code == 403
    assert client.get("/api/bo1-aya/health").status_code == 200
    assert client.get("/api/bo1-aya/garments").json() == {"items": []}


def test_success_is_not_published_before_atomic_manifest(api, monkeypatch):
    client, app, root = api
    entered, release = Event(), Event()
    replace = Path.replace
    def delayed(path, target):
        if path.name == "bo1_aya_job.tmp":
            entered.set()
            assert release.wait(5)
        return replace(path, target)
    monkeypatch.setattr(Path, "replace", delayed)
    response = client.post(PREFIX + "/reconstruct", content=png(), headers={"Content-Type":"image/png"})
    try:
        assert entered.wait(3)
        job = client.get(PREFIX + "/jobs/" + response.json()["job_id"]).json()
        assert job["status"] != "completed" and job["model_url"] is None
    finally:
        release.set()
    result = completed(client, response.json()["job_id"])
    assert len(list(root.rglob("bo1_aya_job.json"))) == 1
    assert result["status"] == "completed"


def test_concurrency_bounded_and_failure_sanitized(monkeypatch):
    monkeypatch.setenv("BO1_ENABLE_DEV_API", "1")
    service = OfflineReconstructor(); service.fail = True; service.release.clear()
    with context(service) as (client, _, root):
        try:
            response = client.post(PREFIX + "/reconstruct", content=png(), headers={"Content-Type": "image/png"})
            assert service.entered.wait(2)
            rejected = client.post(PREFIX + "/reconstruct", content=png(), headers={"Content-Type": "image/png"})
            assert rejected.status_code == 429 and rejected.headers["retry-after"] == "10"
        finally: service.release.set()
        record = completed(client, response.json()["job_id"])
        assert record["status"] == "failed" and record["model_url"] is None
        assert "secret" not in record["error"] and "private path" not in record["error"]
        assert not list(root.rglob("*.glb"))


def test_real_environment_reports_missing_setup_without_loading_or_download(monkeypatch):
    service = BO1AyaTripoSRV5Service(checkpoint=BO1_ROOT / "bo1_aya_absent.pt")
    monkeypatch.setenv("BO1_ENABLE_DEV_API", "1")
    with context(service) as (client, _, _):
        status = client.get(PREFIX + "/status").json()
        assert not status["available"] and "bo1_aya_v5_best.pt" in status["missing"]
        assert service.model is None
        assert client.post(PREFIX + "/reconstruct", content=png(), headers={"Content-Type": "image/png"}).status_code == 503
        assert service.model is None


def test_loader_applies_both_strict_modules_after_local_base_and_reuses_model(monkeypatch):
    import torch
    service = BO1AyaTripoSRV5Service(full_export=None)
    events = []
    class Module:
        def __init__(self, name): self.name = name
        def load_state_dict(self, value, strict): events.append((self.name, strict))
    class Model:
        post_processor = Module("post_processor"); decoder = Module("decoder")
        renderer = SimpleNamespace(set_chunk_size=lambda value: events.append(("chunk", value)))
        def to(self, device):
            import inspect
            assert Path(inspect.currentframe().f_back.f_code.co_filename) == service.loader
            events.append(("to", device)); return self
        def eval(self): events.append("eval"); return self
    def base(path, **kwargs): events.append("base"); assert path != "stabilityai/TripoSR"; return Model()
    tokenizer = SimpleNamespace(hf_hub_download=lambda *a, **k: pytest.fail("Network resolver must not run"))
    monkeypatch.setitem(sys.modules, "tsr", SimpleNamespace())
    monkeypatch.setitem(sys.modules, "tsr.system", SimpleNamespace(TSR=SimpleNamespace(from_pretrained=base)))
    monkeypatch.setitem(sys.modules, "rembg", SimpleNamespace(new_session=lambda *a, **k: object()))
    monkeypatch.setattr("ai.bo1_aya.bo1_aya_3d_studio_service.import_module", lambda name: tokenizer)
    monkeypatch.setattr(service, "_base_dir", lambda: BO1_ROOT / "bo1_aya_base_test")
    monkeypatch.setattr(service, "_dino_config", lambda: BO1_ROOT / "bo1_aya_config_test.json")
    def weights(path, *, map_location, weights_only):
        assert weights_only is True; events.append("checkpoint"); return {"post_processor": {}, "decoder": {}}
    monkeypatch.setattr(torch, "load", weights)
    from hashlib import sha256
    before = sha256(service.loader.read_bytes()).hexdigest()
    first = service._load_model("cpu"); assert service._load_model("cpu") is first
    assert events[:6] == ["base", ("to", "cpu"), "eval", "checkpoint", ("post_processor", True), ("decoder", True)]
    assert events.count("base") == 1 and events.count("checkpoint") == 1
    assert sha256(service.loader.read_bytes()).hexdigest() == before


def test_complete_export_is_preferred_without_changing_legacy_paths():
    from ai.bo1_aya.bo1_aya_3d_studio_service import CHECKPOINT_PATH, LOADER_PATH, V5_DIR
    expected = BO1_ROOT / "bo1_aya_models/bo1_aya_clip_fashion_universe/bo1_aya_v5_integration"
    assert V5_DIR == expected and CHECKPOINT_PATH == expected / "bo1_aya_v5_best.pt"
    assert LOADER_PATH == expected / "bo1_aya_v5_loader.py"
    service = BO1AyaTripoSRV5Service()
    assert service.checkpoint == CHECKPOINT_PATH and service.loader == LOADER_PATH
    from ai.bo1_aya.bo1_aya_3d_studio_service import FULL_EXPORT_DIR
    assert service.full_export == FULL_EXPORT_DIR
    assert BO1AyaTripoSRV5Service(full_export=None).full_export is None


def test_missing_exported_loader_is_reported_without_starting_inference(tmp_path):
    service = BO1AyaTripoSRV5Service(loader=tmp_path / "bo1_aya_absent_loader.py")
    assert "bo1_aya_v5_loader.py" in service.status().missing
    assert service.model is None


def test_invalid_or_external_glb_is_rejected(tmp_path):
    path = tmp_path / "bo1_aya_mesh.glb"; path.write_bytes(triangle_glb()); validate_glb(path)
    path.write_bytes(b"not a model")
    with pytest.raises(ValueError): validate_glb(path)


def test_real_pipeline_call_contract_with_mocked_model_and_preprocessing(monkeypatch, tmp_path):
    """Verify wiring only; no claim of actual TripoSR reconstruction accuracy."""
    import numpy as np
    stages = []; calls = []
    service = BO1AyaTripoSRV5Service()
    monkeypatch.setattr(service, "status", lambda: TripoSRV5Status(True, "cpu", False, True, (), ()))
    class Mesh:
        vertices = np.array([[0, 0, 0], [1, 0, 0], [0, 1, 0]])
        faces = np.array([[0, 1, 2]])
        def apply_transform(self, matrix): calls.append("rigid_orientation")
        def export(self, path, file_type):
            assert file_type == "glb"; Path(path).write_bytes(triangle_glb())
    class Model:
        def __call__(self, images, device):
            assert len(images) == 1 and images[0].mode == "RGB" and device == "cpu"
            calls.append("inference"); return "scene-code"
        def extract_mesh(self, code, *, has_vertex_color, resolution):
            assert code == "scene-code" and has_vertex_color is True and resolution == 256
            calls.append("vertex_color_mesh"); return [Mesh()]
    monkeypatch.setattr(service, "_load_model", lambda device: Model())
    def remove(image, session): calls.append("remove_background"); return image
    def resize(image, ratio): assert ratio == .85; calls.append("resize_foreground"); return image
    monkeypatch.setitem(sys.modules, "tsr", SimpleNamespace())
    monkeypatch.setitem(sys.modules, "tsr.utils", SimpleNamespace(remove_background=remove, resize_foreground=resize))
    monkeypatch.setitem(sys.modules, "trimesh", SimpleNamespace(transformations=SimpleNamespace(rotation_matrix=lambda *args: np.eye(4)), load=lambda *a, **k: SimpleNamespace(geometry={"mesh": Mesh()})))
    source = tmp_path / "bo1_aya_source.png"; source.write_bytes(png())
    output = tmp_path / "bo1_aya_output.glb"
    service.reconstruct_3d(source, output, progress=stages.append)
    validate_glb(output)
    assert stages == ["loading_model", "preprocessing", "segmentation", "inference", "extracting_mesh", "postprocessing", "exporting"]
    assert calls == ["remove_background", "resize_foreground", "inference", "vertex_color_mesh", "rigid_orientation"]


@pytest.mark.skipif(__import__("os").environ.get("BO1_RUN_TRIPOSR_INTEGRATION") != "1", reason="Real TripoSR inference requires explicit enablement and local base/segmentation weights + compatible runtime")
def test_opt_in_real_triposr_output():
    service = BO1AyaTripoSRV5Service()
    status = service.status()
    if not status.available: pytest.skip(" ; ".join(status.missing))
    with TemporaryDirectory(prefix="bo1_aya_real_3d_", dir=BO1_ROOT / ".cache") as tmp:
        source = Path(tmp) / "bo1_aya_image.png"; source.write_bytes(png())
        output = Path(tmp) / "bo1_aya_real.glb"
        service.reconstruct_3d(source, output); validate_glb(output)
