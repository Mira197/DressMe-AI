"""Offline endpoint tests for the isolated BO1 development API."""

from __future__ import annotations

from datetime import datetime, timezone
from io import BytesIO
from pathlib import Path
from tempfile import TemporaryDirectory
from uuid import uuid4

import pytest
from fastapi.testclient import TestClient
from PIL import Image

import ai.bo1_aya.bo1_aya_api as bo1_api
from ai.bo1_aya.bo1_aya_api import API_PRINCIPAL_ID, create_app
from ai.bo1_aya.bo1_aya_database import BO1_ROOT
from ai.bo1_aya.bo1_aya_test_agent import ScriptedModel, _answer, _call
from ai.bo1_aya.bo1_aya_test_multimodal_cli import OfflineAnalyzer
from ai.bo1_aya.bo1_aya_visual_analyzer import BO1AttributeSuggestion
from ai.bo1_aya.bo1_aya_vector_repository import AuthenticatedUser, BO1VectorRepository
from ai.bo1_aya.bo1_aya_contracts import AttributeProvenance, GarmentMetadata
from ai.bo1_aya.bo1_aya_models import Garment
from uuid import UUID


class OfflineAttributeAnalyzer(OfflineAnalyzer):
    def suggest_attributes(self, path, embedding, category):
        assert category == "jacket" and len(embedding) == 512
        return {"color": BO1AttributeSuggestion(predicted="white", matches=[
            {"value": "white", "score": 0.34}, {"value": "black", "score": 0.25}],
            ambiguous=False, score_margin=0.09, method="clip_cosine_and_foreground")}


def _png() -> bytes:
    stream = BytesIO()
    Image.new("RGB", (12, 12), "black").save(stream, format="PNG")
    return stream.getvalue()


def _add_indexed(client, app, *, category="jacket", color="black", user_id=None, garment_id=None):
    principal = user_id or app.state.principal.user_id
    metadata = GarmentMetadata(
        garment_id=garment_id or uuid4(), user_id=principal, category=category, color=color,
        attribute_provenance={
            "category": AttributeProvenance.CONFIRMED,
            **({"color": AttributeProvenance.CONFIRMED} if color is not None else {}),
        },
    )
    app.state.multimodal.wardrobe.add_analyzed(
        AuthenticatedUser(principal), uuid4(), metadata, [1.0] + [0.0] * 511,
    )
    return metadata


@pytest.fixture
def api(monkeypatch):
    monkeypatch.setenv("BO1_ENABLE_DEV_API", "1")
    monkeypatch.delenv("GROQ_API_KEY", raising=False)
    monkeypatch.delenv("BO1_GROQ_API_KEY", raising=False)
    with TemporaryDirectory(prefix="bo1_aya_api_", dir=BO1_ROOT) as temporary:
        app = create_app(llm=ScriptedModel([_answer("Bonjour depuis le modèle simulé.")]),
                         analyzer=OfflineAttributeAnalyzer(), root=Path(temporary))
        with TestClient(app) as client:
            yield client, app


def test_activation_and_isolation(monkeypatch, tmp_path):
    monkeypatch.delenv("BO1_ENABLE_DEV_API", raising=False)
    with pytest.raises(RuntimeError, match="BO1_ENABLE_DEV_API"):
        create_app(llm=ScriptedModel([]), root=tmp_path)
    assert API_PRINCIPAL_ID != uuid4()


def test_health_garments_and_input_identity(api):
    client, _ = api
    assert client.get("/api/bo1-aya/health").json()["status"] == "ok"
    assert client.get("/api/bo1-aya/garments").json() == {"items": []}
    assert client.get(f"/api/bo1-aya/garments/{uuid4()}").status_code == 404
    session = str(uuid4())
    assert client.post("/api/bo1-aya/chat", json={"session_id": session, "message": "Bonjour", "user_id": str(uuid4())}).status_code == 422
    response = client.post("/api/bo1-aya/chat", json={"session_id": session, "message": "Bonjour"})
    assert response.status_code == 200
    assert response.json()["message"] == "Bonjour depuis le modèle simulé."
    assert "user_id" not in response.json()
    assert response.json()["gallery_selection"] is None
    assert client.post(f"/api/bo1-aya/confirmations/{uuid4()}/decision",
                       json={"session_id": session, "decision": "approve"}).status_code == 409
    assert client.get(f"/api/bo1-aya/confirmations/{uuid4()}", params={"session_id": session}).status_code == 404


def test_chat_exposes_only_server_verified_gallery_ids(monkeypatch):
    from ai.bo1_aya.bo1_aya_contracts import GarmentMetadata

    monkeypatch.setenv("BO1_ENABLE_DEV_API", "1")
    model = ScriptedModel([_call("list_wardrobe", {"category": "jacket", "color": "black"}, 1),
                          _answer("Votre veste noire est prête dans la galerie.")])
    with TemporaryDirectory(prefix="bo1_aya_api_gallery_", dir=BO1_ROOT) as temporary:
        app = create_app(llm=model, analyzer=OfflineAttributeAnalyzer(), root=Path(temporary))
        with TestClient(app) as client:
            principal = app.state.principal
            metadata = GarmentMetadata(user_id=principal.user_id, category="jacket", color="black")
            app.state.multimodal.wardrobe.add_analyzed(principal, uuid4(), metadata, [1.0] + [0.0] * 511)
            response = client.post("/api/bo1-aya/chat", json={
                "session_id": str(uuid4()), "message": "Montre ma veste noire",
            })
            assert response.status_code == 200
            body = response.json()
            assert body["gallery_selection"] == {
                "garment_ids": [str(metadata.garment_id)], "source": "list_wardrobe", "match_count": 1,
            }
            assert "user_id" not in body and str(principal.user_id) not in response.text
            assert str(metadata.garment_id) not in body["message"]


def test_reviewed_image_and_search(api, monkeypatch):
    client, app = api
    picture = _png()
    invalid = client.post("/api/bo1-aya/images/analyze", content=b"invalid", headers={"Content-Type": "image/png"})
    assert invalid.status_code == 400
    analysis = client.post("/api/bo1-aya/images/analyze", content=picture, headers={"Content-Type": "image/png"})
    assert analysis.status_code == 200
    assert analysis.json()["requires_review"] is True
    assert analysis.json()["attribute_suggestions"]["color"]["predicted"] == "white"
    assert client.get("/api/bo1-aya/garments").json()["items"] == []
    draft_id = analysis.json()["analysis_id"]
    assert client.post(f"/api/bo1-aya/images/{draft_id}/confirm", json={"category": "jacket", "user_id": str(uuid4())}).status_code == 422
    saved = client.post(f"/api/bo1-aya/images/{draft_id}/confirm", json={"category": "jacket", "color": "black", "style": "casual", "season": "summer"})
    assert saved.status_code == 200
    garment_id = saved.json()["metadata"]["garment_id"]
    assert saved.json()["indexing_status"] == "indexed"
    assert saved.json()["metadata"]["color"] == "black"
    assert saved.json()["metadata"]["style"] == "casual"
    assert saved.json()["metadata"]["season"] == "summer"
    vector = BO1VectorRepository(app.state.runner.qdrant).get_garment_vector(app.state.principal, UUID(garment_id))
    assert vector is not None and len(vector[1]) == 512 and vector[0].color == "black"
    duplicate_check = client.post("/api/bo1-aya/images/analyze", content=picture,
                                  headers={"Content-Type": "image/png"})
    assert duplicate_check.status_code == 200
    duplicate_payload = duplicate_check.json()["duplicate_candidates"]
    assert len(duplicate_payload) == 1
    assert duplicate_payload[0]["garment"]["garment_id"] == garment_id
    assert duplicate_payload[0]["visual_similarity"] == pytest.approx(1.0)
    assert duplicate_payload[0]["relation"] in {"uncertain", "very_similar", "probable_duplicate"}
    assert duplicate_payload[0]["duplicate_confirmed"] is False
    assert "user_id" not in duplicate_payload[0]["garment"]
    # The radar is advisory only: it never blocks the existing reviewed-add route.
    duplicate_analysis_id = duplicate_check.json()["analysis_id"]
    duplicate_confirmed = client.post(
        f"/api/bo1-aya/images/{duplicate_analysis_id}/confirm",
        json={"category": "jacket", "color": "black", "style": "casual", "season": "summer"},
    )
    assert duplicate_confirmed.status_code == 200
    assert duplicate_confirmed.json()["metadata"]["garment_id"] == garment_id
    assert client.get("/api/bo1-aya/garments").json()["items"]
    assert client.get(f"/api/bo1-aya/garments/{garment_id}/image").content == picture
    assert len(client.get("/api/bo1-aya/garments").json()["items"]) == 1
    hits = client.post("/api/bo1-aya/search/image", content=picture, headers={"Content-Type": "image/png"})
    assert hits.status_code == 200
    assert hits.json()["results"][0]["garment_id"] == garment_id
    assert "user_id" not in hits.text
    monkeypatch.setattr("ai.bo1_aya.bo1_aya_multimodal_search.encode_text_query", lambda _: [1.0] + [0.0] * 511)
    assert client.post("/api/bo1-aya/search/text", json={"query": "veste noire"}).json()["results"][0]["garment_id"] == garment_id
    assert client.get(f"/api/bo1-aya/garments/{garment_id}/similar").json() == {"results": []}
    assert app.state.principal.user_id == API_PRINCIPAL_ID


def test_all_seasons_and_reviewed_details_round_trip(api):
    client, app = api
    analysis = client.post("/api/bo1-aya/images/analyze", content=_png(),
                           headers={"Content-Type": "image/png"})
    assert analysis.status_code == 200
    draft_id = analysis.json()["analysis_id"]
    assert client.get("/api/bo1-aya/garments").json()["items"] == []
    invalid = client.post(f"/api/bo1-aya/images/{draft_id}/confirm",
                          json={"category": "jacket", "season": "everyday"})
    assert invalid.status_code == 422
    saved = client.post(f"/api/bo1-aya/images/{draft_id}/confirm", json={
        "category": "jacket", "color": "black", "season": "all_seasons", "pattern": "solid",
        "sleeve_length": "long", "closure": "zipper",
    })
    assert saved.status_code == 200
    metadata = saved.json()["metadata"]
    assert {key: metadata[key] for key in ("season", "pattern", "sleeve_length", "closure")} == {
        "season": "all_seasons", "pattern": "solid", "sleeve_length": "long", "closure": "zipper",
    }
    garment_id = metadata["garment_id"]
    assert client.get(f"/api/bo1-aya/garments/{garment_id}").json()["metadata"] == metadata
    assert client.get("/api/bo1-aya/garments").json()["items"][0]["metadata"] == metadata
    stored = BO1VectorRepository(app.state.runner.qdrant).get_garment_vector(app.state.principal, UUID(garment_id))
    assert stored is not None and len(stored[1]) == 512
    assert stored[0].season == "all_seasons" and stored[0].pattern == "solid"
    assert client.post(f"/api/bo1-aya/images/{draft_id}/confirm", json={"category": "jacket"}).status_code == 404


def test_duplicate_radar_failure_does_not_block_reviewed_add(api, monkeypatch):
    client, _ = api
    monkeypatch.setattr(
        "ai.bo1_aya.bo1_aya_demo_multimodal.BO1DemoMultimodal.duplicate_candidates",
        lambda *args, **kwargs: (_ for _ in ()).throw(ConnectionError("offline")),
    )
    analysis = client.post("/api/bo1-aya/images/analyze", content=_png(),
                           headers={"Content-Type": "image/png"})
    assert analysis.status_code == 200
    assert analysis.json()["duplicate_check_status"] == "unavailable"
    assert analysis.json()["duplicate_candidates"] == []
    saved = client.post(f"/api/bo1-aya/images/{analysis.json()['analysis_id']}/confirm",
                        json={"category": "jacket", "color": "black"})
    assert saved.status_code == 200


def test_analysis_expiration_is_explicit_and_removes_only_temporary_draft(api, monkeypatch):
    client, app = api
    monkeypatch.setattr(bo1_api, "ANALYSIS_TTL_SECONDS", 0)
    analysis = client.post("/api/bo1-aya/images/analyze", content=_png(),
                           headers={"Content-Type": "image/png"})
    assert analysis.status_code == 200
    body = analysis.json()
    assert body["expires_at"]
    draft_id = body["analysis_id"]
    assert list(app.state.multimodal.image_root.glob(f"bo1_aya_draft_{draft_id}.*"))
    expired = client.post(f"/api/bo1-aya/images/{draft_id}/confirm", json={"category": "jacket"})
    assert expired.status_code == 410
    assert not list(app.state.multimodal.image_root.glob(f"bo1_aya_draft_{draft_id}.*"))
    assert client.get("/api/bo1-aya/garments").json()["items"] == []


def test_restart_invalidates_analysis_and_cleans_only_draft_image(monkeypatch):
    monkeypatch.setenv("BO1_ENABLE_DEV_API", "1")
    with TemporaryDirectory(prefix="bo1_aya_api_restart_", dir=BO1_ROOT) as temporary:
        root = Path(temporary)
        app = create_app(llm=ScriptedModel([]), analyzer=OfflineAttributeAnalyzer(), root=root)
        with TestClient(app) as client:
            result = client.post("/api/bo1-aya/images/analyze", content=_png(),
                                 headers={"Content-Type": "image/png"})
            assert result.status_code == 200
            analysis_id = result.json()["analysis_id"]
            draft_image = root / "bo1_aya_images" / f"bo1_aya_draft_{analysis_id}.png"
            assert draft_image.is_file()
        restarted = create_app(llm=ScriptedModel([]), analyzer=OfflineAttributeAnalyzer(), root=root)
        with TestClient(restarted) as client:
            assert not draft_image.exists()
            assert client.post(f"/api/bo1-aya/images/{analysis_id}/confirm",
                               json={"category": "jacket"}).status_code == 404


def test_origin_and_host_restrictions(api):
    client, _ = api
    assert client.get("/api/bo1-aya/health", headers={"Origin": "http://evil.invalid"}).status_code == 403
    assert client.get("/api/bo1-aya/health", headers={"Origin": "http://localhost:8443"}).headers["access-control-allow-origin"] == "http://localhost:8443"


def test_duplicate_radar_returns_real_ranked_contract_without_principal_or_mutation(api):
    client, app = api
    source = _add_indexed(client, app, garment_id=UUID(int=1))
    matching = _add_indexed(client, app, garment_id=UUID(int=2))
    conflicting = _add_indexed(client, app, category="shirt", color="white", garment_id=UUID(int=3))
    before = len(client.get("/api/bo1-aya/garments").json()["items"])

    response = client.get(f"/api/bo1-aya/garments/{source.garment_id}/duplicates", params={"top_k": 2})

    assert response.status_code == 200
    body = response.json()
    assert body["status"] == "available"
    assert body["score_semantics"] == "cosine_similarity"
    assert body["heuristics"] == {
        "probable_duplicate_at": 0.96, "very_similar_at": 0.82, "calibrated": False,
    }
    assert [item["garment"]["garment_id"] for item in body["candidates"]] == [
        str(matching.garment_id), str(conflicting.garment_id),
    ]
    assert body["candidates"][0]["visual_similarity"] == pytest.approx(1.0)
    assert body["candidates"][0]["relation"] == "probable_duplicate"
    assert body["candidates"][1]["relation"] == "uncertain"
    assert body["candidates"][1]["compared_attributes"]["category"]["reliable"] is True
    assert body["candidates"][1]["compared_attributes"]["category"]["matches"] is False
    assert "user_id" not in response.text
    assert len(client.get("/api/bo1-aya/garments").json()["items"]) == before
    assert BO1VectorRepository(app.state.runner.qdrant).get_garment_vector(
        app.state.principal, source.garment_id,
    ) is not None


def test_duplicate_radar_empty_result_is_distinct_from_backend_unavailable(api):
    client, app = api
    source = _add_indexed(client, app)
    response = client.get(f"/api/bo1-aya/garments/{source.garment_id}/duplicates")
    assert response.status_code == 200
    assert response.json()["status"] == "available"
    assert response.json()["candidates"] == []


def test_duplicate_radar_end_to_end_uses_one_listed_active_garment(api):
    client, app = api
    source = _add_indexed(client, app, category="shirt", color="white")

    listed = client.get("/api/bo1-aya/garments")
    assert listed.status_code == 200
    listed_ids = {item["metadata"]["garment_id"] for item in listed.json()["items"]}
    assert str(source.garment_id) in listed_ids

    detail = client.get(f"/api/bo1-aya/garments/{source.garment_id}")
    assert detail.status_code == 200
    assert detail.json()["metadata"]["garment_id"] == str(source.garment_id)
    assert detail.json()["metadata"]["category"] == "shirt"
    assert detail.json()["metadata"]["color"] == "white"

    radar = client.get(f"/api/bo1-aya/garments/{source.garment_id}/duplicates")
    assert radar.status_code == 200
    assert radar.json()["status"] == "available"
    assert radar.json()["candidates"] == []


@pytest.mark.parametrize("state", ["missing", "deleted", "other_user"])
def test_duplicate_radar_hides_missing_deleted_and_foreign_sources(api, state):
    client, app = api
    if state == "missing":
        garment_id = uuid4()
    elif state == "other_user":
        metadata = _add_indexed(client, app, user_id=uuid4())
        garment_id = metadata.garment_id
    else:
        metadata = _add_indexed(client, app)
        garment_id = metadata.garment_id
        with app.state.runner.database.transaction() as session:
            row = session.get(Garment, garment_id)
            row.deleted_at = datetime.now(timezone.utc)

    response = client.get(f"/api/bo1-aya/garments/{garment_id}/duplicates")
    assert response.status_code == 404
    assert response.json()["detail"] == "Garment not found"


def test_duplicate_radar_excludes_deleted_and_foreign_candidates(api):
    client, app = api
    source = _add_indexed(client, app)
    deleted = _add_indexed(client, app)
    _add_indexed(client, app, user_id=uuid4())
    with app.state.runner.database.transaction() as session:
        session.get(Garment, deleted.garment_id).deleted_at = datetime.now(timezone.utc)

    response = client.get(f"/api/bo1-aya/garments/{source.garment_id}/duplicates")
    assert response.status_code == 200
    assert response.json()["candidates"] == []


def test_duplicate_radar_distinguishes_missing_embedding_and_qdrant_failure(api, monkeypatch):
    client, app = api
    source = _add_indexed(client, app)
    vectors = app.state.multimodal.vectors
    original_get = vectors.get_garment_vector
    monkeypatch.setattr(vectors, "get_garment_vector", lambda *_: None)
    missing = client.get(f"/api/bo1-aya/garments/{source.garment_id}/duplicates")
    assert missing.status_code == 409
    assert "unavailable" in missing.json()["detail"].lower()
    monkeypatch.setattr(vectors, "get_garment_vector", original_get)
    monkeypatch.setattr(vectors, "search_similar", lambda *_args, **_kwargs: (_ for _ in ()).throw(ConnectionError("offline")))
    offline = client.get(f"/api/bo1-aya/garments/{source.garment_id}/duplicates")
    assert offline.status_code == 503
    assert offline.json()["detail"] == "Duplicate Radar is temporarily unavailable"


def test_duplicate_radar_requires_an_indexed_source_and_valid_top_k(api):
    client, app = api
    source = _add_indexed(client, app)
    with app.state.runner.database.transaction() as session:
        session.get(Garment, source.garment_id).indexing_status = "failed"
    not_indexed = client.get(f"/api/bo1-aya/garments/{source.garment_id}/duplicates")
    assert not_indexed.status_code == 409
    assert client.get(f"/api/bo1-aya/garments/{source.garment_id}/duplicates", params={"top_k": 0}).status_code == 422
    assert client.get(f"/api/bo1-aya/garments/{source.garment_id}/duplicates", params={"top_k": 21}).status_code == 422
