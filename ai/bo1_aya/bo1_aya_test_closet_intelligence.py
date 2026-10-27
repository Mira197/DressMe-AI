"""Offline tests for Aya's read-only wardrobe insights tool and LangGraph selection."""

from __future__ import annotations

import json
from uuid import uuid4

import pytest
from langchain_core.messages import ToolMessage
from pydantic import ValidationError
from sqlalchemy import event, select

from ai.bo1_aya.bo1_aya_agent import SYSTEM_RULES
from ai.bo1_aya.bo1_aya_agent_runner import BO1AgentRunner
from ai.bo1_aya.bo1_aya_contracts import AgentRequest, AttributeProvenance, ExecutionStatus, GarmentMetadata
from ai.bo1_aya.bo1_aya_database import BO1Database
from ai.bo1_aya.bo1_aya_garment_repository import GarmentRepository
from ai.bo1_aya.bo1_aya_memory import thread_id_for
from ai.bo1_aya.bo1_aya_models import Garment
from ai.bo1_aya.bo1_aya_test_agent import ScriptedModel, _answer, _call, local_paths
from ai.bo1_aya.bo1_aya_tool_contracts import GetWardrobeInsightsInput, ToolStatus
from ai.bo1_aya.bo1_aya_tools import BO1Tools
from ai.bo1_aya.bo1_aya_vector_repository import AuthenticatedUser
from ai.bo1_aya.bo1_aya_wardrobe_service import WardrobeService


class NoVectors:
    def __getattr__(self, name):
        raise AssertionError(f"Insights touched vectors: {name}")


def add(database, principal, *, category="jacket", color=None, season=None, **other):
    metadata = GarmentMetadata(user_id=principal.user_id, category=category, color=color, season=season, **other)
    GarmentRepository(database).create_garment(principal, uuid4(), metadata, "0" * 64)
    return metadata.garment_id


def facade(database, principal):
    vectors = NoVectors()
    return BO1Tools(principal, WardrobeService(GarmentRepository(database), vectors), vectors, analyzer=object())


def test_empty_tool_preserves_nullable_rates_and_has_no_user_input(local_paths):
    _, database_path, _ = local_paths
    principal = AuthenticatedUser(uuid4())
    with BO1Database(database_path) as database:
        result = facade(database, principal).get_wardrobe_insights(GetWardrobeInsightsInput())
    assert result.status is ToolStatus.SUCCESS
    assert result.data.dna.total_unique == 0
    assert result.data.dna.overall_completeness_rate is None
    assert result.data.xray.duplicate_candidates is None
    assert "user_id" not in GetWardrobeInsightsInput.model_json_schema()["properties"]
    with pytest.raises(ValidationError):
        GetWardrobeInsightsInput(user_id=str(principal.user_id))
    with pytest.raises(ValidationError):
        GetWardrobeInsightsInput(season="all_seasons")


def test_exact_stats_isolation_and_no_writes(local_paths):
    _, database_path, _ = local_paths
    alice, bob = AuthenticatedUser(uuid4()), AuthenticatedUser(uuid4())
    with BO1Database(database_path) as database:
        jacket = add(database, alice, category="jacket", color="black", season="all_seasons",
                     attribute_provenance={"color": AttributeProvenance.PREDICTED})
        add(database, alice, category="shirt", color="unknown", season="winter")
        removed = add(database, alice, category="coat", color="red")
        add(database, bob, category="dress", color="blue")
        with database.transaction() as session:
            from datetime import datetime, timezone
            session.scalar(select(Garment).where(Garment.garment_id == removed)).deleted_at = datetime.now(timezone.utc)
        statements = []

        def record(_conn, _cursor, statement, _parameters, _context, _many):
            statements.append(statement.lstrip().upper())

        event.listen(database._engine, "before_cursor_execute", record)
        try:
            tool = facade(database, alice)
            result = tool.get_wardrobe_insights(GetWardrobeInsightsInput(season="winter"))
            again = tool.get_wardrobe_insights(GetWardrobeInsightsInput(season="winter"))
            other = facade(database, bob).get_wardrobe_insights(GetWardrobeInsightsInput())
        finally:
            event.remove(database._engine, "before_cursor_execute", record)
    assert statements and all(item.startswith("SELECT") for item in statements)
    assert result.status is ToolStatus.SUCCESS and result.data == again.data
    assert result.data.dna.total_unique == 2
    assert result.data.dna.distributions["category"] == {"jacket": 1, "shirt": 1}
    assert result.data.dna.distributions["color"] == {"black": 1}
    assert result.data.dna.coverage["color"].missing_or_unknown == 1
    assert result.data.dna.compatible_with_selected_season == 2
    assert result.data.dna.all_seasons_count == 1
    assert result.data.xray.non_indexed_garments == 2
    assert any(row.garment_id == jacket and row.predicted_to_verify == ["color"]
               for row in result.data.xray.garment_quality)
    assert other.data.dna.total_unique == 1
    assert "dress" not in result.data.dna.distributions["category"]


def test_langgraph_selects_insights_and_preserves_memory(local_paths):
    settings, database_path, memory_path = local_paths
    principal = AuthenticatedUser(uuid4())
    with BO1Database(database_path) as database:
        add(database, principal, category="jacket", color="black", season="all_seasons")
    session_id = uuid4()
    model = ScriptedModel([_call("get_wardrobe_insights", {"season": "winter"}, 1),
                           _answer("Votre dressing contient une veste noire, compatible avec l'hiver.")])
    with BO1AgentRunner(principal, settings=settings, database_path=database_path,
                        memory_path=memory_path, llm=model) as runner:
        response = runner.submit(AgentRequest(user_id=principal.user_id, session_id=session_id,
                                              message="Aya, analyse mon dressing en hiver."))
        state = runner._graph.get_state({"configurable": {"thread_id": thread_id_for(principal, session_id)}})
        tool_messages = [item for item in state.values["messages"] if isinstance(item, ToolMessage)]
        payload = json.loads(tool_messages[-1].content)
        assert response.status is ExecutionStatus.COMPLETED
        assert state.values["action_log"] == ["get_wardrobe_insights"]
        assert payload["status"] == "success"
        assert payload["data"]["dna"]["total_unique"] == 1
        assert payload["data"]["dna"]["compatible_with_selected_season"] == 1
        assert state.values["last_read_wardrobe_revision"] is not None
        assert all("user_id" not in tool.args_schema.model_json_schema()["properties"] for tool in model.tools)
        assert {tool.name for tool in model.tools} >= {
            "analyze_garment", "add_garment", "list_wardrobe", "search_wardrobe",
            "find_similar", "check_duplicates", "update_garment", "request_confirmation",
        }
    continued = ScriptedModel([_answer("Je conserve le contexte de cette conversation.")])
    with BO1AgentRunner(principal, settings=settings, database_path=database_path,
                        memory_path=memory_path, llm=continued) as runner:
        runner.submit(AgentRequest(user_id=principal.user_id, session_id=session_id,
                                   message="Merci, continue."))
    assert any(getattr(item, "content", None) == "Aya, analyse mon dressing en hiver." for item in continued.seen[0])


def test_prompt_preserves_limitations_and_confirmations():
    for phrase in ("get_wardrobe_insights", "null rate", "Qdrant", "request_confirmation",
                   "never approves deletion", "Duplicate-radar"):
        assert phrase in SYSTEM_RULES
