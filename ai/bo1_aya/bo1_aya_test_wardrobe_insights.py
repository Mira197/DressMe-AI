"""Offline facts, isolation and read-only API tests for BO1 insights."""

from __future__ import annotations

from datetime import datetime, timezone
from uuid import uuid4

import pytest
from sqlalchemy import event, select

from ai.bo1_aya.bo1_aya_contracts import AttributeProvenance, GarmentMetadata
from ai.bo1_aya.bo1_aya_models import Garment
from ai.bo1_aya.bo1_aya_test_api import api  # isolated TestClient fixture
from ai.bo1_aya.bo1_aya_vector_repository import AuthenticatedUser


def add_row(app, *, user_id=None, **fields):
    owner = user_id or app.state.principal.user_id
    metadata = GarmentMetadata(user_id=owner, category=fields.pop("category", "jacket"), **fields)
    app.state.multimodal.wardrobe.garments.create_garment(
        AuthenticatedUser(owner), uuid4(), metadata, "0" * 64,
    )
    return metadata.garment_id


def test_empty_contract_and_query_validation(api):
    client, _ = api
    response = client.get("/api/bo1-aya/wardrobe/insights")
    assert response.status_code == 200
    body = response.json()
    assert body["schema_version"] == 1
    assert body["dna"]["total_unique"] == 0
    assert body["dna"]["overall_completeness_rate"] is None
    assert body["dna"]["coverage"]["category"]["completeness_rate"] is None
    assert body["xray"]["duplicate_candidates"] is None
    assert all("Qdrant" in item or "doublons" in item for item in body["xray"]["unavailable_information"])
    assert all("unavailable" not in item and "not verified" not in item for item in body["xray"]["unavailable_information"])
    assert body["xray"]["garment_quality"] == []
    assert client.get("/api/bo1-aya/wardrobe/insights?season=monsoon").status_code == 422
    assert client.get("/api/bo1-aya/wardrobe/insights?user_id=" + str(uuid4())).json() == body


def test_distribution_unknown_not_applicable_and_all_seasons(api):
    client, app = api
    first = add_row(app, category="Jacket", color="Black", season="all_seasons",
                    style="casual", pattern="solid", sleeve_length="long", closure="zipper",
                    attribute_provenance={"color": AttributeProvenance.PREDICTED})
    add_row(app, category="jacket", color="black", season="winter",
            sleeve_length="not_applicable", closure="not_applicable")
    add_row(app, category="shirt", color="unknown", season=None, style=None,
            pattern=None, sleeve_length=None, closure=None)
    response = client.get("/api/bo1-aya/wardrobe/insights?season=winter")
    assert response.status_code == 200
    body = response.json()
    dna, xray = body["dna"], body["xray"]
    assert dna["total_unique"] == 3
    assert dna["distributions"]["category"] == {"jacket": 2, "shirt": 1}
    assert dna["distributions"]["color"] == {"black": 2}
    assert dna["distributions"]["season"] == {"all_seasons": 1, "winter": 1}
    assert dna["all_seasons_count"] == 1
    assert dna["compatible_with_selected_season"] == 2
    assert dna["coverage"]["color"] == {"known": 2, "missing_or_unknown": 1,
                                             "not_applicable": 0, "applicable": 3,
                                             "completeness_rate": pytest.approx(2 / 3)}
    assert dna["coverage"]["sleeve_length"]["not_applicable"] == 1
    assert dna["coverage"]["sleeve_length"]["applicable"] == 2
    assert dna["most_represented"]["category"] == ["jacket"]
    assert xray["non_indexed_garments"] == 3
    assert xray["indexing_counts"] == {"pending": 3, "indexed": 0, "failed": 0}
    assert any(row["garment_id"] == str(first) and row["predicted_to_verify"] == ["color"]
               for row in xray["garment_quality"])
    assert response.json() == client.get("/api/bo1-aya/wardrobe/insights?season=winter").json()
    assert client.get("/api/bo1-aya/garments").status_code == 200


def test_deleted_and_other_users_are_excluded(api):
    client, app = api
    own = add_row(app, category="shirt", color="white")
    removed = add_row(app, category="coat", color="red")
    add_row(app, user_id=uuid4(), category="dress", color="blue")
    with app.state.runner.database.transaction() as session:
        row = session.scalar(select(Garment).where(Garment.garment_id == removed))
        row.deleted_at = datetime.now(timezone.utc)
    body = client.get("/api/bo1-aya/wardrobe/insights").json()
    assert body["dna"]["total_unique"] == 1
    assert body["dna"]["distributions"]["category"] == {"shirt": 1}
    assert {entry["garment_id"] for entry in body["xray"]["garment_quality"]} == {str(own)}
    assert "user_id" not in client.get("/api/bo1-aya/wardrobe/insights").text


def test_endpoint_does_not_write_sql_or_touch_qdrant(api, monkeypatch):
    client, app = api
    add_row(app, category="shirt")
    engine = app.state.runner.database._engine
    statements: list[str] = []

    def record_sql(_conn, _cursor, statement, _parameters, _context, _executemany):
        statements.append(statement.lstrip().upper())

    event.listen(engine, "before_cursor_execute", record_sql)
    monkeypatch.setattr(app.state.runner.qdrant, "search", lambda *a, **k: pytest.fail("Qdrant called"), raising=False)
    try:
        assert client.get("/api/bo1-aya/wardrobe/insights").status_code == 200
    finally:
        event.remove(engine, "before_cursor_execute", record_sql)
    assert statements and all(statement.startswith("SELECT") for statement in statements)


def test_concentration_is_descriptive_not_duplicate_claim(api):
    client, app = api
    for _ in range(5):
        add_row(app, category="jacket", color="black")
    body = client.get("/api/bo1-aya/wardrobe/insights").json()
    observations = body["xray"]["descriptive_concentrations"]
    assert {(item["attribute"], item["value"]) for item in observations} == {
        ("category", "jacket"), ("color", "black"),
    }
    assert all(item["calibrated"] is False and item["share"] == 1 for item in observations)
    assert body["xray"]["duplicate_candidates"] is None
