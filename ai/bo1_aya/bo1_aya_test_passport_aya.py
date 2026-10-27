"""Phase 6D backend tests: selected_garment_id validation, security, and real isolation.

Tests cover:
- Fail-closed security: valid target continues, nonexistent/deleted/unauthorized targets raise 404.
- Zero execution of LangGraph or business tools on rejected requests.
- Real cross-principal isolation (two distinct authenticated users in SQLite).
- Soft-deleted (logically deleted) garments return 404.
- Target changes and staling between turns.
- LangGraph memory and session isolation.
- No information leakage regarding other principals' garments.
"""

from __future__ import annotations

from datetime import datetime, timezone
from pathlib import Path
from tempfile import TemporaryDirectory
from uuid import UUID, uuid4

import pytest
from fastapi.testclient import TestClient

from ai.bo1_aya.bo1_aya_api import API_PRINCIPAL_ID, create_app
from ai.bo1_aya.bo1_aya_contracts import AttributeProvenance, GarmentMetadata
from ai.bo1_aya.bo1_aya_database import BO1Database, BO1_ROOT
from ai.bo1_aya.bo1_aya_models import Garment
from ai.bo1_aya.bo1_aya_test_agent import ScriptedModel, _answer, _call
from ai.bo1_aya.bo1_aya_test_multimodal_cli import OfflineAnalyzer
from ai.bo1_aya.bo1_aya_vector_repository import AuthenticatedUser


def _add_garment(app, *, user_id=None, category="jacket", color="black"):
    """Add a garment directly via the wardrobe service for a given principal."""
    principal = AuthenticatedUser(user_id) if user_id else app.state.principal
    metadata = GarmentMetadata(
        garment_id=uuid4(),
        user_id=principal.user_id,
        category=category,
        color=color,
        attribute_provenance={
            "category": AttributeProvenance.CONFIRMED,
            **({
                "color": AttributeProvenance.CONFIRMED,
            } if color is not None else {}),
        },
    )
    app.state.multimodal.wardrobe.add_analyzed(
        principal, uuid4(), metadata, [1.0] + [0.0] * 511,
    )
    return metadata


@pytest.fixture()
def api_chat(monkeypatch):
    """Fixture: isolated API with a scripted model that echoes context info."""
    monkeypatch.setenv("BO1_ENABLE_DEV_API", "1")
    monkeypatch.delenv("GROQ_API_KEY", raising=False)
    monkeypatch.delenv("BO1_GROQ_API_KEY", raising=False)
    with TemporaryDirectory(prefix="bo1_aya_6d_", dir=BO1_ROOT) as temporary:
        app = create_app(
            llm=ScriptedModel([_answer("Bonjour depuis le modele simule.") for _ in range(3)]),
            analyzer=OfflineAnalyzer(),
            root=Path(temporary),
        )
        with TestClient(app) as client:
            yield client, app


# ─── Chat without garment: unchanged baseline ─────────────────────────────


def test_chat_without_selected_garment_works_normally(api_chat):
    client, _ = api_chat
    session = str(uuid4())
    response = client.post(
        "/api/bo1-aya/chat",
        json={"session_id": session, "message": "Bonjour Aya"},
    )
    assert response.status_code == 200
    body = response.json()
    assert body["status"] == "completed"
    assert "user_id" not in body
    assert "selected_garment_id" not in body


# ─── Chat with a valid garment: context is accepted ───────────────────────


def test_chat_with_valid_selected_garment_returns_200(api_chat):
    client, app = api_chat
    meta = _add_garment(app, category="jacket", color="noir")
    session = str(uuid4())
    response = client.post(
        "/api/bo1-aya/chat",
        json={
            "session_id": session,
            "message": "Que penses-tu de ce vetement ?",
            "selected_garment_id": str(meta.garment_id),
        },
    )
    assert response.status_code == 200
    body = response.json()
    assert body["status"] == "completed"
    assert str(meta.garment_id) not in body.get("message", "")
    assert "user_id" not in body


# ─── Fail-closed: non-existent garment returns 404 ────────────────────────


def test_chat_with_nonexistent_garment_fails_closed_404(api_chat, monkeypatch):
    """Explicitly provided non-existent target MUST raise HTTP 404 without running LangGraph."""
    client, app = api_chat
    session = str(uuid4())
    phantom_id = str(uuid4())

    invoked = []
    monkeypatch.setattr(
        app.state.runner,
        "submit",
        lambda req: invoked.append(req),
    )

    response = client.post(
        "/api/bo1-aya/chat",
        json={
            "session_id": session,
            "message": "Parle moi de ce vetement",
            "selected_garment_id": phantom_id,
        },
    )
    assert response.status_code == 404
    assert response.json()["detail"] == "Garment not found"
    # LangGraph was never invoked
    assert len(invoked) == 0


# ─── Real isolation scenario: two distinct principals in SQLite ───────────


def test_real_isolation_two_principals_access_rejected_404(api_chat, monkeypatch):
    """Real isolation: user A owns a garment in SQLite; user B (the API principal)

    attempts to access user A's garment. The request MUST fail-closed with 404,
    LangGraph MUST NOT be called, and no hint of user A's garment existence is leaked.
    """
    client, app = api_chat

    # Principal 1: distinct foreign user
    principal_alice = uuid4()
    assert principal_alice != app.state.principal.user_id

    # Add a real garment belonging to Alice in SQLite
    alice_garment = _add_garment(app, user_id=principal_alice, category="robe", color="rouge")

    # Principal 2: Bob (the API principal, authenticated as app.state.principal)
    bob_principal = app.state.principal.user_id

    # Verify that the garment truly exists in SQLite under Alice
    db = app.state.multimodal.wardrobe.garments.database
    with db.transaction() as s:
        row = s.get(Garment, alice_garment.garment_id)
        assert row is not None
        assert row.user_id == principal_alice
        assert row.user_id != bob_principal

    invoked = []
    monkeypatch.setattr(
        app.state.runner,
        "submit",
        lambda req: invoked.append(req),
    )

    session = str(uuid4())
    # Bob attempts to select Alice's garment
    response = client.post(
        "/api/bo1-aya/chat",
        json={
            "session_id": session,
            "message": "Analyse la robe rouge d'Alice",
            "selected_garment_id": str(alice_garment.garment_id),
        },
    )

    # Must be 404, identical to nonexistent item
    assert response.status_code == 404
    assert response.json()["detail"] == "Garment not found"
    # LangGraph must NOT have been executed
    assert len(invoked) == 0
    # No leakage of Alice's user_id or garment details
    assert str(principal_alice) not in response.text
    assert "rouge" not in response.text


# ─── Logically deleted garment returns 404 ────────────────────────────────


def test_chat_with_soft_deleted_garment_returns_404(api_chat, monkeypatch):
    """A garment that has been soft-deleted (deleted_at set) must be rejected with 404."""
    client, app = api_chat
    meta = _add_garment(app, category="veste", color="cuir")

    # Soft-delete the garment in SQLite
    db = app.state.multimodal.wardrobe.garments.database
    with db.transaction() as s:
        row = s.get(Garment, meta.garment_id)
        assert row is not None
        row.deleted_at = datetime.now(timezone.utc)

    invoked = []
    monkeypatch.setattr(
        app.state.runner,
        "submit",
        lambda req: invoked.append(req),
    )

    session = str(uuid4())
    response = client.post(
        "/api/bo1-aya/chat",
        json={
            "session_id": session,
            "message": "Que penses-tu de cette veste supprimee ?",
            "selected_garment_id": str(meta.garment_id),
        },
    )
    assert response.status_code == 404
    assert response.json()["detail"] == "Garment not found"
    assert len(invoked) == 0


# ─── Target invalidated between two turns ────────────────────────────────


def test_target_invalidated_between_turns(api_chat):
    """Turn 1 succeeds with valid target.

    Garment is then soft-deleted. Turn 2 with that same target fails with 404.
    """
    client, app = api_chat
    garment = _add_garment(app, category="pantalon", color="beige")
    session = str(uuid4())

    # Turn 1: valid target -> 200
    r1 = client.post(
        "/api/bo1-aya/chat",
        json={
            "session_id": session,
            "message": "Bonjour, parle moi de ce pantalon",
            "selected_garment_id": str(garment.garment_id),
        },
    )
    assert r1.status_code == 200

    # Simulate deletion before Turn 2
    db = app.state.multimodal.wardrobe.garments.database
    with db.transaction() as s:
        row = s.get(Garment, garment.garment_id)
        row.deleted_at = datetime.now(timezone.utc)

    # Turn 2: same target -> 404 fail-closed
    r2 = client.post(
        "/api/bo1-aya/chat",
        json={
            "session_id": session,
            "message": "Encore une question dessus",
            "selected_garment_id": str(garment.garment_id),
        },
    )
    assert r2.status_code == 404
    assert r2.json()["detail"] == "Garment not found"


# ─── Malformed selected_garment_id is rejected by Pydantic ───────────────


def test_chat_with_malformed_garment_id_returns_422(api_chat):
    client, _ = api_chat
    session = str(uuid4())
    response = client.post(
        "/api/bo1-aya/chat",
        json={
            "session_id": session,
            "message": "Bonjour",
            "selected_garment_id": "not-a-valid-uuid",
        },
    )
    assert response.status_code == 422


# ─── selected_garment_id is optional ─────────────────────────────────────


def test_chat_with_null_selected_garment_id_is_accepted(api_chat):
    client, _ = api_chat
    session = str(uuid4())
    response = client.post(
        "/api/bo1-aya/chat",
        json={"session_id": session, "message": "Rien de particulier", "selected_garment_id": None},
    )
    assert response.status_code == 200


def test_clearing_target_removes_context_from_next_model_turn_but_keeps_memory(api_chat):
    client, app = api_chat
    metadata = _add_garment(app)
    session = str(uuid4())
    first = client.post("/api/bo1-aya/chat", json={
        "session_id": session, "message": "Parle de ma piece selectionnee",
        "selected_garment_id": str(metadata.garment_id),
    })
    assert first.json()["status"] == "completed"
    second = client.post("/api/bo1-aya/chat", json={
        "session_id": session, "message": "Bonjour sans cible", "selected_garment_id": None,
    })
    assert second.json()["status"] == "completed"
    model = app.state.runner._llm
    assert "CONTEXTE DU TOUR COURANT" in model.seen[0][0].content
    assert "CONTEXTE DU TOUR COURANT" not in model.seen[1][0].content
    assert any(message.content == "Parle de ma piece selectionnee" for message in model.seen[1])


# ─── Garment ID never appears in user-facing response prose ──────────────


def test_garment_id_never_appears_in_chat_response(api_chat):
    client, app = api_chat
    meta = _add_garment(app, category="pantalon", color="bleu")
    session = str(uuid4())
    response = client.post(
        "/api/bo1-aya/chat",
        json={
            "session_id": session,
            "message": "Decris ce vetement",
            "selected_garment_id": str(meta.garment_id),
        },
    )
    assert response.status_code == 200
    body = response.json()
    assert str(meta.garment_id) not in body.get("message", "")
    assert str(meta.user_id) not in response.text


# ─── Target changes between two turns ────────────────────────────────────


def test_selected_garment_context_changes_between_turns(api_chat, monkeypatch):
    """Switching the hint between turns correctly updates context without leakage."""
    client, app = api_chat
    garment_a = _add_garment(app, category="veste", color="rouge")
    garment_b = _add_garment(app, category="chemise", color="verte")
    session = str(uuid4())

    captured_requests = []
    original_submit = app.state.runner.submit

    def recording_submit(req):
        captured_requests.append(req)
        return original_submit(req)

    monkeypatch.setattr(app.state.runner, "submit", recording_submit)

    # Turn 1 — garment A
    r1 = client.post(
        "/api/bo1-aya/chat",
        json={
            "session_id": session,
            "message": "Parle moi de ce vetement",
            "selected_garment_id": str(garment_a.garment_id),
        },
    )
    assert r1.status_code == 200
    assert len(captured_requests) == 1
    ctx1 = captured_requests[0].context.get("selected_garment", {})
    assert ctx1.get("garment_id") == str(garment_a.garment_id)
    assert ctx1.get("color") == "rouge"

    # Turn 2 — garment B (different item, same session)
    r2 = client.post(
        "/api/bo1-aya/chat",
        json={
            "session_id": session,
            "message": "Et celui-ci ?",
            "selected_garment_id": str(garment_b.garment_id),
        },
    )
    assert r2.status_code == 200
    assert len(captured_requests) == 2
    ctx2 = captured_requests[1].context.get("selected_garment", {})
    assert ctx2.get("garment_id") == str(garment_b.garment_id)
    assert ctx2.get("color") == "verte"

    # Neither UUID appears in either response
    assert str(garment_a.garment_id) not in r2.json().get("message", "")
    assert str(garment_b.garment_id) not in r2.json().get("message", "")


# ─── LangGraph memory and thread isolation ────────────────────────────────


def test_langgraph_memory_thread_isolation(api_chat):
    """Sessions are isolated in LangGraph memory: conversation history in session 1

    does not bleed into session 2.
    """
    client, app = api_chat
    garment = _add_garment(app, category="manteau", color="gris")
    session_1 = str(uuid4())
    session_2 = str(uuid4())

    # Send in session 1
    r1 = client.post(
        "/api/bo1-aya/chat",
        json={
            "session_id": session_1,
            "message": "Message dans la premiere session",
            "selected_garment_id": str(garment.garment_id),
        },
    )
    assert r1.status_code == 200

    # Query runner's memory for both sessions using the official thread_id_for helper
    from ai.bo1_aya.bo1_aya_memory import thread_id_for

    thread_1 = thread_id_for(app.state.principal, UUID(session_1))
    thread_2 = thread_id_for(app.state.principal, UUID(session_2))

    state_1 = app.state.runner._graph.get_state({"configurable": {"thread_id": thread_1}})
    state_2 = app.state.runner._graph.get_state({"configurable": {"thread_id": thread_2}})

    # Thread 1 has messages; Thread 2 is empty/fresh
    assert len(state_1.values.get("messages", [])) > 0
    assert len(state_2.values.get("messages", [])) == 0
