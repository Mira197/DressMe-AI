"""Passport regression checks on disposable stores, with strict Windows cleanup."""

from datetime import datetime, timezone
from pathlib import Path
import sqlite3
from tempfile import TemporaryDirectory
from uuid import uuid4

from fastapi.testclient import TestClient
import pytest

from ai.bo1_aya.bo1_aya_api import create_app
from ai.bo1_aya.bo1_aya_database import BO1_ROOT
from ai.bo1_aya.bo1_aya_models import Garment
from ai.bo1_aya.bo1_aya_test_agent import ScriptedModel, _answer
from ai.bo1_aya.bo1_aya_test_multimodal_cli import OfflineAnalyzer
from ai.bo1_aya.bo1_aya_test_passport_aya import _add_garment


def test_api_closes_checkpoint_qdrant_and_business_before_directory_cleanup(monkeypatch):
    monkeypatch.setenv("BO1_ENABLE_DEV_API", "1")
    with TemporaryDirectory(prefix="bo1_aya_cleanup_", dir=BO1_ROOT) as temporary:
        root = Path(temporary)
        app = create_app(root=root, llm=ScriptedModel([_answer("Bonjour")]), analyzer=OfflineAnalyzer())
        with TestClient(app) as client:
            _add_garment(app)
            assert client.post("/api/bo1-aya/chat", json={
                "session_id": str(uuid4()), "message": "Bonjour",
            }).json()["status"] == "completed"
            runner = app.state.runner
            connection = runner.memory.saver.conn
            qdrant = runner.qdrant.client
        assert runner._graph is None and runner.memory._saver is None
        assert runner.database._engine is None and runner.qdrant._client is None
        assert qdrant._client.closed
        with pytest.raises(sqlite3.ProgrammingError, match="closed"):
            connection.execute("SELECT 1")
        # Actual Windows renames detect handles that still deny file/directory access.
        for path in (runner.database.path, runner.memory.path, root / "bo1_aya_qdrant_data"):
            path.rename(path.with_name("bo1_aya_closed_" + path.name))
    assert not root.exists()  # TemporaryDirectory must succeed without ignored exceptions.


def test_persisted_memory_cannot_authorize_deleted_target_after_restart(monkeypatch):
    monkeypatch.setenv("BO1_ENABLE_DEV_API", "1")
    with TemporaryDirectory(prefix="bo1_aya_passport_restart_", dir=BO1_ROOT) as temporary:
        root = Path(temporary)
        session = str(uuid4())
        first = create_app(root=root, llm=ScriptedModel([_answer("Votre veste")]), analyzer=OfflineAnalyzer())
        with TestClient(first) as client:
            metadata = _add_garment(first)
            assert client.post("/api/bo1-aya/chat", json={
                "session_id": session, "message": "Decris ma veste",
                "selected_garment_id": str(metadata.garment_id),
            }).json()["status"] == "completed"
            with first.state.runner.database.transaction() as transaction:
                transaction.get(Garment, metadata.garment_id).deleted_at = datetime.now(timezone.utc)
        model = ScriptedModel([_answer("Bonjour sans cible")])
        second = create_app(root=root, llm=model, analyzer=OfflineAnalyzer())
        with TestClient(second) as client:
            denied = client.post("/api/bo1-aya/chat", json={
                "session_id": session, "message": "Reutilise cette cible",
                "selected_garment_id": str(metadata.garment_id),
            })
            assert denied.status_code == 404 and model.seen == []
            assert client.post("/api/bo1-aya/chat", json={
                "session_id": session, "message": "Bonjour sans cible",
            }).json()["status"] == "completed"
            assert "CONTEXTE DU TOUR COURANT" not in model.seen[0][0].content
            assert any(message.content == "Decris ma veste" for message in model.seen[0])
