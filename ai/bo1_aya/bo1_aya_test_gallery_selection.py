"""Offline tests for current-turn, server-verified gallery selections."""

from __future__ import annotations

from datetime import datetime, timezone
from pathlib import Path
from tempfile import TemporaryDirectory
from uuid import uuid4

import pytest

from ai.bo1_aya.bo1_aya_agent_runner import BO1AgentRunner
from ai.bo1_aya.bo1_aya_config import BO1Settings
from ai.bo1_aya.bo1_aya_contracts import AgentRequest, ExecutionStatus, GarmentMetadata, GallerySelection
from ai.bo1_aya.bo1_aya_database import BO1Database
from ai.bo1_aya.bo1_aya_dataset_loader import PRIVATE_CACHE
from ai.bo1_aya.bo1_aya_garment_repository import GarmentRepository
from ai.bo1_aya.bo1_aya_models import Garment
from ai.bo1_aya.bo1_aya_qdrant_service import BO1QdrantService
from ai.bo1_aya.bo1_aya_test_agent import ScriptedModel, _answer, _call
from ai.bo1_aya.bo1_aya_vector_repository import AuthenticatedUser, BO1VectorRepository
from ai.bo1_aya.bo1_aya_wardrobe_service import WardrobeService


@pytest.fixture
def local_paths():
    pytest.importorskip("langgraph")
    pytest.importorskip("langchain_core")
    pytest.importorskip("langchain_groq")
    pytest.importorskip("langgraph.checkpoint.sqlite")
    PRIVATE_CACHE.mkdir(parents=True, exist_ok=True)
    with TemporaryDirectory(prefix="bo1_aya_gallery_selection_", dir=PRIVATE_CACHE) as temporary:
        root = Path(temporary)
        settings = BO1Settings.model_validate({
            "BO1_QDRANT_MODE": "local", "BO1_QDRANT_LOCAL_PATH": root / "bo1_aya_qdrant_data",
        })
        yield settings, root / "bo1_aya_business.sqlite3", root / "bo1_aya_memory.sqlite3"


def _seed(settings, database_path, principal, category, color, season=None):
    metadata = GarmentMetadata(user_id=principal.user_id, category=category, color=color, season=season)
    with BO1Database(database_path) as database, BO1QdrantService(settings) as qdrant:
        service = WardrobeService(GarmentRepository(database), BO1VectorRepository(qdrant))
        service.add_analyzed(principal, uuid4(), metadata, [1.0] + [0.0] * 511)
    return metadata


def _payload(source, ids, *, status="success"):
    if source == "list_wardrobe":
        data = {"items": [{"metadata": {"garment_id": str(item)}} for item in ids]}
    else:
        data = {"results": [{"garment_id": str(item)} for item in ids]}
    return {"name": source, "payload": {"status": status, "data": data}, "arguments": {}}


def test_exact_category_color_selection_and_one_garment(local_paths):
    settings, database_path, memory_path = local_paths
    principal = AuthenticatedUser(uuid4())
    expected = _seed(settings, database_path, principal, "jacket", "black")
    _seed(settings, database_path, principal, "jacket", "blue")
    _seed(settings, database_path, principal, "shirt", "black")
    model = ScriptedModel([
        _call("list_wardrobe", {"category": "jacket", "color": "black"}, 1),
        _answer("Votre veste noire est affichée."),
    ])
    with BO1AgentRunner(principal, settings=settings, database_path=database_path,
                        memory_path=memory_path, llm=model) as runner:
        response = runner.submit(AgentRequest(user_id=principal.user_id, session_id=uuid4(), message="Show my black jackets"))
    assert response.status is ExecutionStatus.COMPLETED
    assert response.gallery_selection is not None
    assert response.gallery_selection.source == "list_wardrobe"
    assert response.gallery_selection.garment_ids == [expected.garment_id]
    assert response.gallery_selection.match_count == 1
    assert str(expected.garment_id) not in response.message


def test_multiple_matches_and_same_tool_pages_are_deduplicated(local_paths):
    settings, database_path, memory_path = local_paths
    principal = AuthenticatedUser(uuid4())
    first = _seed(settings, database_path, principal, "jacket", "black")
    second = _seed(settings, database_path, principal, "coat", "black")
    model = ScriptedModel([
        _call("list_wardrobe", {"color": "black", "offset": 0}, 1),
        _call("list_wardrobe", {"color": "black", "offset": 1}, 2),
        _answer("Two black outerwear pieces match."),
    ])
    with BO1AgentRunner(principal, settings=settings, database_path=database_path,
                        memory_path=memory_path, llm=model) as runner:
        response = runner.submit(AgentRequest(user_id=principal.user_id, session_id=uuid4(), message="Show my black outerwear"))
    selection = response.gallery_selection
    assert selection is not None
    assert set(selection.garment_ids) == {first.garment_id, second.garment_id}
    assert selection.match_count == 2


def test_winter_filter_includes_all_seasons_once(local_paths):
    settings, database_path, memory_path = local_paths
    principal = AuthenticatedUser(uuid4())
    winter = _seed(settings, database_path, principal, "jacket", "black", "winter")
    universal = _seed(settings, database_path, principal, "shirt", "white", "all_seasons")
    _seed(settings, database_path, principal, "dress", "red", "summer")
    model = ScriptedModel([
        _call("list_wardrobe", {"season": "winter"}, 1),
        _answer("Two items work for winter."),
    ])
    with BO1AgentRunner(principal, settings=settings, database_path=database_path,
                        memory_path=memory_path, llm=model) as runner:
        response = runner.submit(AgentRequest(user_id=principal.user_id, session_id=uuid4(), message="Winter wardrobe"))
    assert response.gallery_selection is not None
    assert set(response.gallery_selection.garment_ids) == {winter.garment_id, universal.garment_id}
    assert response.gallery_selection.match_count == 2


def test_empty_read_is_explicit_and_no_read_or_failed_read_has_no_selection(local_paths):
    settings, database_path, memory_path = local_paths
    principal = AuthenticatedUser(uuid4())
    models = [
        ScriptedModel([_call("list_wardrobe", {"category": "jacket", "color": "violet"}, 1), _answer("No match")]),
        ScriptedModel([_answer("Hello")]),
        ScriptedModel([_call("list_wardrobe", {"limit": 1000}, 1), _answer("The read failed")]),
    ]
    for index, model in enumerate(models):
        with BO1AgentRunner(principal, settings=settings, database_path=database_path,
                            memory_path=memory_path, llm=model) as runner:
            response = runner.submit(AgentRequest(user_id=principal.user_id, session_id=uuid4(), message=f"turn {index}"))
        if index == 0:
            assert response.gallery_selection is not None
            assert response.gallery_selection.garment_ids == [] and response.gallery_selection.match_count == 0
        else:
            assert response.gallery_selection is None


def test_server_validation_drops_missing_deleted_and_foreign_ids(local_paths):
    settings, database_path, memory_path = local_paths
    alice, bob = AuthenticatedUser(uuid4()), AuthenticatedUser(uuid4())
    active = _seed(settings, database_path, alice, "jacket", "black")
    deleted = _seed(settings, database_path, alice, "coat", "black")
    foreign = _seed(settings, database_path, bob, "shirt", "white")
    with BO1Database(database_path) as database:
        with database.transaction() as session:
            row = session.get(Garment, deleted.garment_id)
            row.deleted_at = datetime.now(timezone.utc)
        runner = BO1AgentRunner(alice, settings=settings, database_path=database_path, memory_path=memory_path, llm=ScriptedModel([]))
        runner.open()
        try:
            selection = runner._verified_gallery_selection([_payload(
                "list_wardrobe", [active.garment_id, deleted.garment_id, foreign.garment_id, uuid4()],
            )])
        finally:
            runner.close()
    assert selection is not None
    assert selection.garment_ids == [active.garment_id]
    assert selection.match_count == 1


@pytest.mark.parametrize("source", ["search_wardrobe", "find_similar"])
def test_semantic_read_tools_can_supply_only_their_verified_results(local_paths, source):
    settings, database_path, memory_path = local_paths
    principal = AuthenticatedUser(uuid4())
    garment = _seed(settings, database_path, principal, "jacket", "black")
    runner = BO1AgentRunner(principal, settings=settings, database_path=database_path,
                            memory_path=memory_path, llm=ScriptedModel([]))
    runner.open()
    try:
        selection = runner._verified_gallery_selection([_payload(source, [garment.garment_id])])
    finally:
        runner.close()
    assert selection is not None
    assert selection.source == source and selection.garment_ids == [garment.garment_id]


def test_multiple_tool_sources_use_latest_successful_result_and_failed_tool_is_ignored(local_paths):
    settings, database_path, memory_path = local_paths
    principal = AuthenticatedUser(uuid4())
    first = _seed(settings, database_path, principal, "jacket", "black")
    second = _seed(settings, database_path, principal, "shirt", "white")
    model = ScriptedModel([
        _call("list_wardrobe", {}, 1),
        _call("list_wardrobe", {"category": "shirt", "color": "white"}, 2),
        _call("search_wardrobe", {"modality": "unknown", "query": "blue"}, 3),
        _answer("Your white shirt is shown."),
    ])
    with BO1AgentRunner(principal, settings=settings, database_path=database_path,
                        memory_path=memory_path, llm=model) as runner:
        response = runner.submit(AgentRequest(user_id=principal.user_id, session_id=uuid4(), message="Show me"))
    assert response.gallery_selection is not None
    assert response.gallery_selection.garment_ids == [second.garment_id]
    assert first.garment_id not in response.gallery_selection.garment_ids


def test_selection_is_scoped_to_current_turn_and_confirmation_has_none(local_paths):
    settings, database_path, memory_path = local_paths
    principal = AuthenticatedUser(uuid4())
    garment = _seed(settings, database_path, principal, "jacket", "black")
    session_id = uuid4()
    with BO1AgentRunner(principal, settings=settings, database_path=database_path, memory_path=memory_path,
                        llm=ScriptedModel([
                            _call("list_wardrobe", {}, 1), _answer("Found a garment."),
                            _answer("No new lookup this turn."),
                        ])) as runner:
        first = runner.submit(AgentRequest(user_id=principal.user_id, session_id=session_id, message="List"))
        second = runner.submit(AgentRequest(user_id=principal.user_id, session_id=session_id, message="Tell me again"))
    assert first.gallery_selection is not None and first.gallery_selection.garment_ids == [garment.garment_id]
    assert second.gallery_selection is None

    confirmation_model = ScriptedModel([_call("request_confirmation", {
        "action": "delete_garment", "target_garment_ids": [str(garment.garment_id)], "reason": "Remove garment",
    }, 1)])
    with BO1AgentRunner(principal, settings=settings, database_path=database_path,
                        memory_path=memory_path, llm=confirmation_model) as runner:
        pending = runner.submit(AgentRequest(user_id=principal.user_id, session_id=uuid4(), message="Delete it"))
    assert pending.status is ExecutionStatus.AWAITING_CONFIRMATION
    assert pending.gallery_selection is None


def test_gallery_selection_contract_rejects_inconsistent_counts():
    with pytest.raises(ValueError, match="match_count"):
        GallerySelection(garment_ids=[uuid4()], source="list_wardrobe", match_count=0)
