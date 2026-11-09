"""Temporary SQLite/Qdrant HTTP tests; synthetic CLIP and no Groq requests."""

from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timedelta, timezone
from pathlib import Path
from tempfile import TemporaryDirectory
from uuid import UUID, uuid4

import pytest
from fastapi.testclient import TestClient
from PIL import Image

from ai.bo1_aya.bo1_aya_api import create_app
from ai.bo1_aya.bo1_aya_database import BO1_ROOT
from ai.bo1_aya.bo1_aya_fashion_universe import BO1FashionUniverse
from ai.bo1_aya.bo1_aya_models import FashionReview, Garment
from ai.bo1_aya.bo1_aya_test_agent import ScriptedModel
from ai.bo1_aya.bo1_aya_test_api import OfflineAttributeAnalyzer, _add_indexed
from ai.bo1_aya.bo1_aya_test_fashion_universe import FakeRuntime
from ai.bo1_aya.bo1_aya_vector_repository import AuthenticatedUser


@pytest.fixture
def api(monkeypatch):
    monkeypatch.setenv("BO1_ENABLE_DEV_API", "1")
    monkeypatch.delenv("GROQ_API_KEY", raising=False)
    monkeypatch.delenv("BO1_GROQ_API_KEY", raising=False)
    with TemporaryDirectory(prefix="bo1_aya_fashion_http_", dir=BO1_ROOT) as tmp:
        model = ScriptedModel([])  # Any accidental LLM invocation fails.
        app = create_app(llm=model, analyzer=OfflineAttributeAnalyzer(), root=Path(tmp))
        with TestClient(app) as client:
            classifier = BO1FashionUniverse(FakeRuntime())
            app.state.runner.business._fashion_classifier = classifier
            item = _add_indexed(client, app)
            path = Path(tmp) / "bo1_aya_images" / f"bo1_aya_{item.garment_id}.png"
            Image.new("RGB", (12, 12), "black").save(path)
            yield client, app, item, path


def base(item):
    return f"/api/bo1-aya/garments/{item.garment_id}/fashion"


def classify(api, session=None):
    client, _, item, _ = api
    session = session or str(uuid4())
    result = client.post(base(item) + "/classify", json={"session_id": session})
    assert result.status_code == 200, result.text
    return result.json()


def propose(api):
    data = classify(api)
    client, _, item, _ = api
    result = client.post(base(item) + "/confirmations", json={
        "analysis_id": data["analysis_id"], "session_id": data["session_id"]})
    assert result.status_code == 200, result.text
    return result.json()


def decision(api, review, *, corner=None, action="approve"):
    client, _, item, _ = api
    choice = review["classification"]["prediction"]
    body = {"confirmation_id": review["confirmation_id"], "garment_id": str(item.garment_id),
            "session_id": review["session_id"], "decision": action}
    if action == "approve":
        body.update(universe=choice["universe"], corner=corner or choice["corner"], acknowledge_duplicates=True)
    return client.post(base(item) + f'/confirmations/{review["confirmation_id"]}/decision', json=body)


def test_classify_proposal_and_strict_http_contract(api):
    client, app, item, _ = api
    data = classify(api)
    assert data["classification"]["prediction"]["score"] == pytest.approx(.6)
    assert data["classification"]["second_prediction"]["score"] == pytest.approx(.5)
    assert data["classification"]["score_margin"] == pytest.approx(.1)
    assert sum(map(len, data["corners"].values())) == 15
    assert data["classification"]["requires_human_validation"] is True
    text = str(data)
    for forbidden in ("user_id", "thread_id", "image_path", "source_image_sha256", str(app.state.principal.user_id)):
        assert forbidden not in text
    url = base(item) + f'/proposals/{data["analysis_id"]}'
    assert client.get(url, params={"session_id": data["session_id"]}).json() == data
    assert client.get(url, params={"session_id": str(uuid4())}).status_code == 404
    assert client.post(base(item) + "/classify", json={"session_id": data["session_id"], "user_id": str(uuid4())}).status_code == 422
    assert client.get(base(item) + "/confirmed").json() is None


def test_earrings_registered_then_explicitly_confirmed_in_jewelry_box(api):
    """Real HTTP/SQLite/Qdrant, synthetic image/CLIP; no production writes."""
    client, app, _, path = api
    earrings = _add_indexed(client, app, category="earrings", color="gold")
    image = path.with_name(f"bo1_aya_{earrings.garment_id}.png")
    Image.new("RGB", (12, 12), "yellow").save(image)
    url = base(earrings)
    assert client.get(url + "/confirmed").json() is None
    assert any(row["metadata"]["garment_id"] == str(earrings.garment_id)
               for row in client.get("/api/bo1-aya/garments").json()["items"])
    # Controlled vectors make Jewelry Box Top-1, without claiming recognition accuracy.
    classifier = BO1FashionUniverse(FakeRuntime())
    target = classifier.corners.index(("Vanity Lounge", "Jewelry Box"))
    def vectors(prompts):
        return tuple((1.0 if i // 2 == target else -1.0, *([0.0] * 511)) for i in range(30))
    classifier.runtime.encode_text = vectors
    app.state.runner.business._fashion_classifier = classifier
    session = str(uuid4())
    response = client.post(url + "/classify", json={"session_id": session})
    assert response.status_code == 200
    proposal = response.json()
    assert proposal["classification"]["prediction"]["corner"] == "Jewelry Box"
    assert client.get(url + "/confirmed").json() is None
    result = client.post(url + "/confirmations", json={"analysis_id": proposal["analysis_id"], "session_id": session})
    assert result.status_code == 200
    pending = result.json()
    assert pending["status"] == "pending"
    assert client.get(url + "/confirmed").json() is None
    payload = {"confirmation_id": pending["confirmation_id"], "garment_id": str(earrings.garment_id),
               "session_id": session, "decision": "approve", "universe": "Vanity Lounge", "corner": "Jewelry Box"}
    decision_url = url + f'/confirmations/{pending["confirmation_id"]}/decision'
    assert client.post(decision_url, json=payload).status_code == 422
    payload["acknowledge_duplicates"] = True
    assert client.post(decision_url, json=payload).status_code == 200
    confirmed = client.get(url + "/confirmed")
    assert confirmed.status_code == 200
    assert confirmed.json()["status"] == "consumed"
    assert confirmed.json()["final_corner"] == "Jewelry Box"
    assert confirmed.json()["confirmation_id"] == pending["confirmation_id"]
    assert client.get(f"/api/bo1-aya/garments/{earrings.garment_id}/image").status_code == 200
    assert client.post(decision_url, json=payload).status_code == 409


@pytest.mark.parametrize("correct", [False, True])
def test_approve_or_correct_preserves_category_and_no_vector_write(api, monkeypatch, correct):
    client, app, item, _ = api
    def forbidden(*args, **kwargs):
        pytest.fail("Fashion review must not write a vector")
    monkeypatch.setattr(app.state.runner.qdrant.client, "upsert", forbidden)
    monkeypatch.setattr(app.state.runner.qdrant.client, "delete", forbidden)
    review = propose(api)
    assert review["status"] == "pending"
    assert client.get(base(item) + "/confirmed").json() is None
    corner = "Knit & Tops" if correct else None
    result = decision(api, review, corner=corner)
    assert result.status_code == 200, result.text
    assert result.json()["status"] == "consumed"
    assert result.json()["final_corner"] == (corner or review["classification"]["prediction"]["corner"])
    assert client.get(base(item) + "/confirmed").json()["confirmation_id"] == review["confirmation_id"]
    assert client.get(f"/api/bo1-aya/garments/{item.garment_id}").json()["metadata"]["category"] == "jacket"
    assert decision(api, review).status_code == 409
    assert len(client.get("/api/bo1-aya/garments").json()["items"]) == 1


@pytest.mark.parametrize("action", ["reject", "cancel"])
def test_refuse_and_session_isolation(api, action):
    client, _, item, _ = api
    review = propose(api)
    url = base(item) + f'/confirmations/{review["confirmation_id"]}'
    assert client.get(url, params={"session_id": str(uuid4())}).status_code == 404
    assert decision(api, review, action=action).json()["status"] == "rejected"
    assert client.get(base(item) + "/confirmed").json() is None
    assert propose(api)["confirmation_id"] != review["confirmation_id"]


def test_expired_decision_releases_thread_without_saving(api):
    client, app, item, _ = api
    review = propose(api)
    app.state.runner.fashion_reviews.clock = lambda: datetime.now(timezone.utc) + timedelta(hours=1)
    status = client.get(base(item) + f'/confirmations/{review["confirmation_id"]}',
        params={"session_id": review["session_id"]})
    assert status.json()["status"] == "expired"
    assert decision(api, review).status_code == 410
    assert client.get(base(item) + "/confirmed").json() is None
    assert decision(api, review).status_code == 409


@pytest.mark.parametrize("stage", ["proposal", "decision", "confirmed"])
def test_replaced_image_never_approves_stale_proposal(api, stage):
    client, _, item, path = api
    data = classify(api) if stage == "proposal" else propose(api)
    if stage == "confirmed":
        assert decision(api, data).status_code == 200
    Image.new("RGB", (12, 12), "white").save(path)
    if stage == "proposal":
        result = client.get(base(item) + f'/proposals/{data["analysis_id"]}', params={"session_id": data["session_id"]})
    elif stage == "decision":
        result = decision(api, data)
    else:
        result = client.get(base(item) + "/confirmed")
    assert result.status_code == 409


def test_missing_foreign_and_invalid_image(api):
    client, app, item, path = api
    foreign = _add_indexed(client, app, user_id=uuid4())
    for garment_id in (uuid4(), foreign.garment_id):
        root = f"/api/bo1-aya/garments/{garment_id}/fashion"
        assert client.post(root + "/classify", json={"session_id": str(uuid4())}).status_code == 404
        assert client.get(root + "/confirmed").status_code == 404
    path.write_bytes(b"not an image")
    assert client.post(base(item) + "/classify", json={"session_id": str(uuid4())}).status_code == 409


def test_concurrent_decisions_only_one_wins(api):
    review = propose(api)
    with ThreadPoolExecutor(max_workers=2) as pool:
        results = list(pool.map(lambda _: decision(api, review).status_code, range(2)))
    assert sorted(results) == [200, 409]


def test_duplicate_warning_is_public_and_requires_acknowledgment(api):
    client, app, item, _ = api
    neighbor = _add_indexed(client, app)
    review = propose(api)
    candidates = review["duplicate_snapshot"]["candidates"]
    assert [c["garment"]["garment_id"] for c in candidates] == [str(neighbor.garment_id)]
    assert all(c["duplicate_confirmed"] is False for c in candidates)
    assert "user_id" not in str(review) and "image_uri" not in str(review)
    body = {"confirmation_id": review["confirmation_id"], "garment_id": str(item.garment_id),
            "session_id": review["session_id"], "decision": "approve", **review["classification"]["prediction"]}
    body.pop("score")
    assert client.post(base(item) + f'/confirmations/{review["confirmation_id"]}/decision', json=body).status_code == 422


def test_local_classifier_failure_is_sanitized(api, monkeypatch):
    client, app, item, _ = api
    def fail(*args, **kwargs):
        raise RuntimeError("private filesystem detail")
    monkeypatch.setattr(app.state.runner.business._fashion_classifier.runtime, "encode_images", fail)
    result = client.post(base(item) + "/classify", json={"session_id": str(uuid4())})
    assert result.status_code == 503
    assert "private filesystem" not in result.text


def test_confirmed_persists_and_other_server_principal_cannot_read(api, monkeypatch):
    client, app, item, path = api
    review = propose(api)
    assert decision(api, review).status_code == 200
    # Independent trusted application, different principal, same TEMPORARY SQL
    # store. The first app must be closed before opening Qdrant Local again.
    root = path.parent.parent
    client.__exit__(None, None, None)
    other = create_app(llm=ScriptedModel([]), analyzer=OfflineAttributeAnalyzer(), root=root,
                       principal=AuthenticatedUser(uuid4()))
    with TestClient(other) as outsider:
        assert outsider.get(base(item) + "/confirmed").status_code == 404
        assert outsider.post(base(item) + "/classify", json={"session_id": str(uuid4())}).status_code == 404
    restarted = create_app(llm=ScriptedModel([]), analyzer=OfflineAttributeAnalyzer(), root=root)
    with TestClient(restarted) as owner:
        assert owner.get(base(item) + "/confirmed").json()["confirmation_id"] == review["confirmation_id"]


def test_competing_review_does_not_poison_other_session(api):
    client, app, item, _ = api
    first = propose(api)
    data = classify(api)
    result = client.post(base(item) + "/confirmations", json={
        "analysis_id": data["analysis_id"], "session_id": data["session_id"]})
    assert result.status_code == 409
    from ai.bo1_aya.bo1_aya_memory import thread_id_for
    config = {"configurable": {"thread_id": thread_id_for(app.state.principal, UUID(data["session_id"]))}}
    assert "fashion_confirm" not in app.state.runner._graph.get_state(config).next
    assert decision(api, first, action="reject").status_code == 200
    assert client.post(base(item) + "/confirmations", json={
        "analysis_id": data["analysis_id"], "session_id": data["session_id"]}).status_code == 200


def test_deleted_article_cannot_receive_corner(api):
    client, app, item, _ = api
    review = propose(api)
    with app.state.runner.database.transaction() as session:
        row = session.get(Garment, item.garment_id)
        row.deleted_at = datetime.now(timezone.utc)
    assert decision(api, review).status_code == 404
    with app.state.runner.database.transaction() as session:
        row = session.get(FashionReview, UUID(review["confirmation_id"]))
        assert row.final_corner is None


def test_checkpoint_delivery_failure_has_explicit_non_writing_recovery(api, monkeypatch):
    client, app, item, _ = api
    review = propose(api)
    graph = app.state.runner._graph
    original = graph.invoke
    def unavailable(*args, **kwargs):
        raise RuntimeError("private checkpoint detail")
    monkeypatch.setattr(graph, "invoke", unavailable)
    result = decision(api, review)
    assert result.status_code == 503 and "private checkpoint" not in result.text
    url = base(item) + f'/confirmations/{review["confirmation_id"]}'
    assert client.get(url, params={"session_id": review["session_id"]}).json()["status"] == "consumed"
    assert decision(api, review).status_code == 409
    monkeypatch.setattr(graph, "invoke", original)
    assert client.post(url + "/recover", json={"session_id": review["session_id"]}).status_code == 200
    assert client.post(url + "/recover", json={"session_id": review["session_id"]}).status_code == 409


def test_pending_review_survives_api_restart(api):
    client, app, item, path = api
    review = propose(api)
    client.__exit__(None, None, None)
    restarted = create_app(llm=ScriptedModel([]), analyzer=OfflineAttributeAnalyzer(), root=path.parent.parent)
    with TestClient(restarted) as owner:
        url = base(item) + f'/confirmations/{review["confirmation_id"]}'
        assert owner.get(url, params={"session_id": review["session_id"]}).json()["status"] == "pending"
        choice = review["classification"]["prediction"]
        body = {"confirmation_id": review["confirmation_id"], "garment_id": str(item.garment_id),
                "session_id": review["session_id"], "decision": "approve", "universe": choice["universe"],
                "corner": choice["corner"], "acknowledge_duplicates": True}
        result = owner.post(url + "/decision", json=body)
        assert result.status_code == 200, result.text


def test_approval_is_structured_not_conversational(api):
    client, _, item, _ = api
    review = propose(api)
    assert client.post("/api/bo1-aya/chat", json={"session_id": review["session_id"],
        "message": "oui"}).status_code == 409
    assert client.get(base(item) + "/confirmed").json() is None


def test_expired_analysis_draft_cannot_create_review(api, monkeypatch):
    import ai.bo1_aya.bo1_aya_fashion_api as module
    client, _, item, _ = api
    data = classify(api)
    class FutureDatetime(datetime):
        @classmethod
        def now(cls, tz=None):
            return datetime.now(tz) + timedelta(hours=1)
    monkeypatch.setattr(module, "datetime", FutureDatetime)
    assert client.get(base(item) + f'/proposals/{data["analysis_id"]}',
        params={"session_id": data["session_id"]}).status_code == 410
    assert client.post(base(item) + "/confirmations", json={
        "analysis_id": data["analysis_id"], "session_id": data["session_id"]}).status_code == 410
