"""Offline transport/auth/job-contract tests. Synthetic compute is TEST-ONLY, never GPU evidence."""
from hashlib import sha256
from pathlib import Path
from tempfile import TemporaryDirectory
from time import monotonic, sleep
from uuid import UUID, uuid4
import ast
import json

import httpx
import pytest
from fastapi.testclient import TestClient

from ai.bo1_aya.bo1_aya_3d_remote_service import BO1RemoteStudioService, PROTOCOL, REMOTE_PREFIX, configured_studio_service
from ai.bo1_aya.bo1_aya_3d_studio_service import BO1_ROOT, StudioUnavailable
from ai.bo1_aya.bo1_aya_colab_server import create_colab_app
from ai.bo1_aya.bo1_aya_test_studio3d import OfflineReconstructor, triangle_glb, png, context, completed


class SimulatedRemote:
    """Controlled HTTP fixture, NOT a real GPU or recognition model."""
    def __init__(self, fingerprint):
        self.fingerprint = fingerprint; self.instance = str(uuid4()); self.calls = []
        self.ready = True; self.source = None; self.job_id = None; self.lost_post = False
        self.mismatch = None; self.corrupt = False; self.failed = False
    def health(self):
        return {"protocol": PROTOCOL, "model": "triposr-v5", "checkpoint_sha256": self.fingerprint,
                "instance_id": self.instance, "ready": self.ready, "model_loaded": self.ready,
                "cuda_available": self.ready, "device": "cuda", "accepting": True}
    def job(self):
        value = {"job_id": self.job_id, "source_sha256": self.source, "instance_id": self.instance,
            "checkpoint_sha256": self.fingerprint, "model": "triposr-v5", "status": "failed" if self.failed else "completed", "stage": "failed" if self.failed else "completed"}
        if self.mismatch: value[self.mismatch] = str(uuid4())
        return value
    def handle(self, request):
        self.calls.append(request)
        assert request.url.scheme == "https" and request.url.host == "bo1-colab.example"
        if request.url.path.endswith("/health"): return httpx.Response(200, json=self.health())
        if request.method == "POST":
            self.job_id = request.headers["x-bo1-request-id"]; UUID(self.job_id)
            self.source = sha256(request.content).hexdigest()
            if self.lost_post: raise httpx.ReadTimeout("test connection lost")
            return httpx.Response(202, json=self.job())
        if "/jobs/" in request.url.path:
            assert request.url.path.endswith(self.job_id)
            return httpx.Response(200, json=self.job())
        payload = triangle_glb()
        return httpx.Response(200, content=payload[:-4] if self.corrupt else payload,
            headers={"X-BO1-Source-SHA256": self.source, "X-BO1-Checkpoint-SHA256": self.fingerprint,
                     "X-BO1-Instance-ID": self.instance, "X-BO1-GLB-SHA256": sha256(payload).hexdigest()})


@pytest.fixture
def remote(monkeypatch, tmp_path):
    checkpoint = tmp_path / "bo1_aya_v5_best.pt"; checkpoint.write_bytes(b"test-only weights, not an inference model")
    token = "test-only-api-token-" + "x" * 40
    monkeypatch.setenv("BO1_3D_MODE", "remote")
    monkeypatch.setenv("BO1_3D_REMOTE_URL", "https://bo1-colab.example")
    monkeypatch.setenv("BO1_3D_REMOTE_TOKEN", token)
    monkeypatch.delenv("BO1_3D_REMOTE_CHECKPOINT_SHA256", raising=False)
    server = SimulatedRemote(sha256(checkpoint.read_bytes()).hexdigest())
    client = httpx.Client(transport=httpx.MockTransport(server.handle), trust_env=False)
    service = BO1RemoteStudioService(client=client, checkpoint=checkpoint, poll_interval=0)
    yield service, server, checkpoint, token
    client.close()


def test_authenticated_ready_status_and_real_file_proxy_contract(remote, tmp_path):
    service, server, _, token = remote
    assert service.public_status()["available"] is True
    source = tmp_path / "bo1_aya_input.png"; source.write_bytes(png())
    output = tmp_path / "bo1_aya_output.glb"
    service.reconstruct_3d(source, output)
    assert output.read_bytes() == triangle_glb()
    provenance = json.loads((tmp_path / "bo1_aya_remote_provenance.json").read_text())
    assert provenance["remote_job_id"] == server.job_id and provenance["source_sha256"] == sha256(png()).hexdigest()
    assert provenance["result_downloaded"] is True and token not in json.dumps(provenance)
    assert sum(request.method == "POST" for request in server.calls) == 1
    for request in server.calls:
        assert request.headers["authorization"] == "Bearer " + token
        assert token not in str(request.url)
    assert token not in json.dumps(service.public_status())


@pytest.mark.parametrize("url", ["http://bo1-colab.example", "https://127.0.0.1", "https://localhost", "https://user:password@host.example", "https://host.example/path", "https://host.example?token=x", "https://host.example:8000"])
def test_unsafe_origin_fails_closed_without_network(remote, monkeypatch, url):
    _, server, checkpoint, _ = remote
    monkeypatch.setenv("BO1_3D_REMOTE_URL", url)
    client = httpx.Client(transport=httpx.MockTransport(server.handle))
    try:
        assert not BO1RemoteStudioService(client=client, checkpoint=checkpoint).public_status()["available"]
        assert server.calls == []
    finally: client.close()


@pytest.mark.parametrize("field,value", [("ready", False), ("model_loaded", False), ("cuda_available", False), ("device", "cpu"), ("accepting", False), ("checkpoint_sha256", "0" * 64), ("protocol", "unrelated")])
def test_readiness_is_not_a_mock_file_or_reachable_server_check(remote, monkeypatch, field, value):
    service, server, _, _ = remote
    original = server.health
    monkeypatch.setattr(server, "health", lambda: {**original(), field: value})
    assert not service.public_status()["available"]
    assert all(request.method == "GET" for request in server.calls)


def test_authentication_and_redirect_errors_never_leak_token(remote, monkeypatch):
    _, server, checkpoint, token = remote
    for status in (401, 302, 503):
        calls = []
        def handle(request):
            calls.append(request)
            return httpx.Response(status, headers={"location": "https://untrusted.example/"}, json={"detail": token})
        with httpx.Client(transport=httpx.MockTransport(handle)) as client:
            result = BO1RemoteStudioService(client=client, checkpoint=checkpoint).public_status()
            assert result["available"] is False and token not in json.dumps(result)
            assert len(calls) == 1


def test_lost_post_response_reads_known_id_without_repeating_inference(remote, tmp_path):
    service, server, _, _ = remote; server.lost_post = True
    source = tmp_path / "bo1_aya.png"; source.write_bytes(png())
    service.reconstruct_3d(source, tmp_path / "bo1_aya.glb")
    assert sum(request.method == "POST" for request in server.calls) == 1
    assert any("/jobs/" in request.url.path for request in server.calls if request.method == "GET")


@pytest.mark.parametrize("field", ["source_sha256", "instance_id", "checkpoint_sha256", "job_id"])
def test_wrong_image_session_checkpoint_job_cannot_produce_a_local_success(remote, tmp_path, field):
    service, server, _, _ = remote; server.mismatch = field
    source = tmp_path / "bo1_aya.png"; source.write_bytes(png())
    output = tmp_path / "bo1_aya.glb"
    with pytest.raises(StudioUnavailable): service.reconstruct_3d(source, output)
    assert not output.exists()


def test_corrupt_download_is_not_published_and_partial_is_removed(remote, tmp_path):
    service, server, _, _ = remote; server.corrupt = True
    source = tmp_path / "bo1_aya.png"; source.write_bytes(png())
    output = tmp_path / "bo1_aya.glb"
    with pytest.raises(StudioUnavailable): service.reconstruct_3d(source, output)
    assert not output.exists() and not list(tmp_path.glob("*.part"))


def test_gpu_failure_returns_no_fallback_mesh(remote, tmp_path):
    service, server, _, _ = remote; server.failed = True
    source = tmp_path / "bo1_aya.png"; source.write_bytes(png())
    with pytest.raises(StudioUnavailable): service.reconstruct_3d(source, tmp_path / "bo1_aya.glb")
    assert not any("/models/" in request.url.path for request in server.calls)


def test_remote_deadline_does_not_repeat_post(remote, tmp_path, monkeypatch):
    service, server, _, _ = remote
    original = server.job
    monkeypatch.setattr(server, "job", lambda: {**original(), "status": "processing", "stage": "inference"})
    times = iter([0, 1000])
    monkeypatch.setattr("ai.bo1_aya.bo1_aya_3d_remote_service.monotonic", lambda: next(times))
    source = tmp_path / "bo1_aya.png"; source.write_bytes(png())
    with pytest.raises(StudioUnavailable, match="Délai"):
        service.reconstruct_3d(source, tmp_path / "bo1_aya.glb")
    assert sum(request.method == "POST" for request in server.calls) == 1


def test_missing_or_short_token_never_contacts_remote(remote, monkeypatch):
    _, server, checkpoint, _ = remote
    monkeypatch.setenv("BO1_3D_REMOTE_TOKEN", "short-test-value")
    with httpx.Client(transport=httpx.MockTransport(server.handle)) as client:
        assert BO1RemoteStudioService(client=client, checkpoint=checkpoint).public_status()["available"] is False
    assert server.calls == []


def test_unavailable_remote_does_not_fall_back_to_local(remote, monkeypatch):
    _, _, checkpoint, _ = remote
    monkeypatch.setenv("BO1_3D_REMOTE_URL", "invalid")
    from ai.bo1_aya import bo1_aya_3d_remote_service as module
    monkeypatch.setattr(module, "CHECKPOINT_PATH", checkpoint)
    monkeypatch.setattr(module, "BO1AyaTripoSRV5Service", lambda: pytest.fail("No local fallback allowed"))
    service = configured_studio_service()
    try: assert not service.public_status()["available"]
    finally: service.close()


class FixtureGpuRuntime(OfflineReconstructor):
    """Testing readiness/auth/HTTP contracts only. Never loaded in notebook production."""
    def warmup_gpu(self): self.warmed = True
    def public_status(self):
        return {**super().public_status(), "loaded": getattr(self, "warmed", False), "device": "cuda", "cuda_available": True, "weights_found": True}


def test_colab_api_auth_idempotency_and_full_proxy_on_temporary_storage(monkeypatch):
    monkeypatch.setenv("BO1_ENABLE_DEV_API", "1")
    token = "test-only-colab-secret-" + "y" * 40
    monkeypatch.setenv("BO1_3D_REMOTE_URL", "https://bo1-colab.example")
    monkeypatch.setenv("BO1_3D_REMOTE_TOKEN", token)
    with TemporaryDirectory(prefix="bo1_aya_colab_test_", dir=BO1_ROOT / ".cache") as tmp:
        root = Path(tmp); checkpoint = root / "bo1_aya_v5_best.pt"; checkpoint.write_bytes(b"test-only checkpoint")
        runtime = FixtureGpuRuntime()
        app = create_colab_app(checkpoint=checkpoint, token=token, root=root, service=runtime)
        with TestClient(app) as colab:
            assert colab.get(REMOTE_PREFIX + "/health").status_code == 401
            assert colab.get(REMOTE_PREFIX + "/health", headers={"Authorization": "Bearer wrong"}).status_code == 401
            headers = {"Authorization": "Bearer " + token, "Content-Type": "image/png", "X-BO1-Request-ID": str(uuid4())}
            first = colab.post(REMOTE_PREFIX + "/jobs", content=png(), headers=headers)
            assert first.status_code == 202
            second = colab.post(REMOTE_PREFIX + "/jobs", content=png(), headers=headers)
            assert second.status_code == 202 and second.json()["job_id"] == first.json()["job_id"]
            assert colab.post(REMOTE_PREFIX + "/jobs", content=png() + b"different", headers=headers).status_code == 409
            until = monotonic() + 3
            while runtime.calls != 1 and monotonic() < until: sleep(.01)
            assert runtime.calls == 1
            # Bridge requests through the actual Colab ASGI routes; compute stays test-only.
            def transport(request):
                result = colab.request(request.method, request.url.path, content=request.content, headers=dict(request.headers))
                return httpx.Response(result.status_code, content=result.content, headers=result.headers)
            with httpx.Client(transport=httpx.MockTransport(transport)) as client:
                proxy = BO1RemoteStudioService(client=client, checkpoint=checkpoint, poll_interval=.01)
                until = monotonic() + 3
                while not proxy.public_status()["available"] and monotonic() < until: sleep(.01)
                with context(proxy) as (local, _, _):
                    assert local.get("/api/bo1-aya/3d-studio/status").json()["available"]
                    response = local.post("/api/bo1-aya/3d-studio/reconstruct", content=png(), headers={"Content-Type": "image/png"})
                    assert response.status_code == 202
                    result = completed(local, response.json()["job_id"])
                    assert result["status"] == "completed"
                    assert local.get(result["model_url"]).content == triangle_glb()
                    assert token not in json.dumps(result)
            assert runtime.calls == 2


def test_colab_refuses_to_start_when_gpu_warmup_fails(tmp_path):
    checkpoint = tmp_path / "bo1_aya_test.pt"; checkpoint.write_bytes(b"test")
    class FailingGpu(FixtureGpuRuntime):
        def warmup_gpu(self): raise StudioUnavailable("GPU initialization failed")
    app = create_colab_app(checkpoint=checkpoint, token="test-only-" + "z" * 40, service=FailingGpu())
    with pytest.raises(StudioUnavailable):
        with TestClient(app): pytest.fail("Not-ready model must not expose an available app")


def test_notebook_is_executable_python_with_no_saved_secrets_or_outputs():
    notebook = json.loads((BO1_ROOT / "bo1_aya_TripoSR_V5_Colab_Service.ipynb").read_text(encoding="utf-8"))
    assert notebook["nbformat"] == 4
    for cell in notebook["cells"]:
        if cell["cell_type"] == "code":
            assert cell["execution_count"] is None and cell["outputs"] == []
            ast.parse("".join(cell["source"]))
    source = "".join("".join(cell["source"]) for cell in notebook["cells"])
    assert "torch.cuda.is_available()" in source and "weights_only=True" in source
    assert "userdata.get(name)" in source and "inspect=False" in source
    assert "print(api_token" not in source and "print(ngrok_token" not in source


@pytest.mark.parametrize("available,expected_start", [(False, False), (True, True)])
def test_interactive_launcher_never_bypasses_readiness_or_stores_token(monkeypatch, capsys, available, expected_start):
    from ai.bo1_aya import bo1_aya_start_colab_studio as launcher
    from ai.bo1_aya import bo1_aya_api_server
    started = []
    monkeypatch.setattr(launcher, "backend_port_in_use", lambda: False)
    monkeypatch.setattr(launcher, "load_bo1_root_env", lambda: None)
    monkeypatch.setattr(launcher, "getpass", lambda prompt: "fake-test-secret-never-print")
    monkeypatch.setattr(launcher, "configure_remote", lambda url, token: {"available": available, "missing": [] if available else ["GPU not ready"]})
    monkeypatch.setattr(bo1_aya_api_server, "main", lambda: started.append(True))
    result = launcher.main(["--url", "https://bo1-colab.example", "--prompt-token"])
    assert bool(started) is expected_start
    assert result == (0 if available else 2)
    assert "fake-test-secret-never-print" not in capsys.readouterr().out


def test_launcher_does_not_kill_existing_backend(monkeypatch, capsys):
    from ai.bo1_aya import bo1_aya_start_colab_studio as launcher
    monkeypatch.setattr(launcher, "backend_port_in_use", lambda: True)
    monkeypatch.setattr(launcher, "getpass", lambda prompt: pytest.fail("No token requested while port is busy"))
    assert launcher.main([]) == 2
    assert "Ctrl+C" in capsys.readouterr().out
