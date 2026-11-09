"""Offline tests for BO1's repository-root dotenv loading; fake keys only."""

from __future__ import annotations

from pathlib import Path
from tempfile import TemporaryDirectory

from ai.bo1_aya.bo1_aya_database import BO1_ROOT
from ai.bo1_aya.bo1_aya_env import REPOSITORY_ENV, load_bo1_root_env
import ai.bo1_aya.bo1_aya_api_server as server


def test_repository_env_location_and_missing_file(monkeypatch):
    assert REPOSITORY_ENV == BO1_ROOT.parent.parent / ".env"
    with TemporaryDirectory(prefix="bo1_aya_env_test_", dir=BO1_ROOT) as temporary:
        monkeypatch.delenv("GROQ_API_KEY", raising=False)
        assert load_bo1_root_env(Path(temporary) / "bo1_aya_missing.env") is False
        assert "GROQ_API_KEY" not in __import__("os").environ


def test_fake_root_env_is_loaded_without_logging_or_overwrite(monkeypatch, capsys):
    import os

    with TemporaryDirectory(prefix="bo1_aya_env_test_", dir=BO1_ROOT) as temporary:
        path = Path(temporary) / "bo1_aya_test.env"
        path.write_text("GROQ_API_KEY=fake-test-secret\nBO1_GROQ_MODEL=openai/gpt-oss-120b\nBO1_ENABLE_DEV_API=1\n", encoding="utf-8")
        for name in ("GROQ_API_KEY", "BO1_GROQ_API_KEY", "BO1_GROQ_MODEL", "BO1_ENABLE_DEV_API"):
            monkeypatch.delenv(name, raising=False)
        assert load_bo1_root_env(path) is True
        assert os.environ["GROQ_API_KEY"] == "fake-test-secret"
        assert os.environ["BO1_GROQ_MODEL"] == "openai/gpt-oss-120b"
        assert os.environ["BO1_ENABLE_DEV_API"] == "1"
        captured = capsys.readouterr()
        assert "fake-test-secret" not in captured.out + captured.err


def test_explicit_groq_alias_wins_over_file_alias(monkeypatch):
    import os

    with TemporaryDirectory(prefix="bo1_aya_env_test_", dir=BO1_ROOT) as temporary:
        path = Path(temporary) / "bo1_aya_test.env"
        path.write_text("BO1_GROQ_API_KEY=fake-file-key\nGROQ_API_KEY=fake-file-other\nBO1_GROQ_MODEL=openai/gpt-oss-120b\n", encoding="utf-8")
        monkeypatch.setenv("GROQ_API_KEY", "fake-explicit-key")
        monkeypatch.delenv("BO1_GROQ_API_KEY", raising=False)
        monkeypatch.setenv("BO1_GROQ_MODEL", "fake-explicit-model")
        load_bo1_root_env(path)
        assert os.environ["GROQ_API_KEY"] == "fake-explicit-key"
        assert "BO1_GROQ_API_KEY" not in os.environ
        assert os.environ["BO1_GROQ_MODEL"] == "fake-explicit-model"
        monkeypatch.delenv("GROQ_API_KEY", raising=False)
        monkeypatch.setenv("BO1_GROQ_API_KEY", "fake-explicit-bo1-key")
        load_bo1_root_env(path)
        assert "GROQ_API_KEY" not in os.environ
        assert os.environ["BO1_GROQ_API_KEY"] == "fake-explicit-bo1-key"


def test_bo1_groq_key_from_file_is_supported(monkeypatch):
    import os

    with TemporaryDirectory(prefix="bo1_aya_env_test_", dir=BO1_ROOT) as temporary:
        path = Path(temporary) / "bo1_aya_test.env"
        path.write_text("BO1_GROQ_API_KEY=fake-bo1-file-key\n", encoding="utf-8")
        monkeypatch.delenv("GROQ_API_KEY", raising=False)
        monkeypatch.delenv("BO1_GROQ_API_KEY", raising=False)
        assert load_bo1_root_env(path) is True
        assert os.environ["BO1_GROQ_API_KEY"] == "fake-bo1-file-key"
        assert "GROQ_API_KEY" not in os.environ


def test_server_loads_env_before_fastapi_initialization(monkeypatch):
    order: list[str] = []
    app = object()

    def load():
        order.append("dotenv")

    def create():
        order.append("create_app")
        return app

    def run(actual_app, **kwargs):
        order.append("uvicorn")
        assert actual_app is app
        assert kwargs["host"] == "127.0.0.1" and kwargs["port"] == 8761

    monkeypatch.setattr(server, "load_bo1_root_env", load)
    monkeypatch.setattr(server, "create_app", create)
    monkeypatch.setattr(server.uvicorn, "run", run)
    server.main()
    assert order == ["dotenv", "create_app", "uvicorn"]
