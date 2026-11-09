"""Offline BO1 confirmation and soft-delete tests on isolated SQLite/Qdrant."""

from datetime import datetime, timedelta, timezone
from concurrent.futures import ThreadPoolExecutor
from uuid import uuid4

import pytest

from ai.bo1_aya.bo1_aya_agent_runner import BO1AgentRunner
from ai.bo1_aya.bo1_aya_confirmation_contracts import ConfirmationState, Decision
from ai.bo1_aya.bo1_aya_confirmation_repository import ConfirmationConflict, ConfirmationRepository
from ai.bo1_aya.bo1_aya_contracts import AgentRequest, ExecutionStatus
from ai.bo1_aya.bo1_aya_database import BO1Database
from ai.bo1_aya.bo1_aya_garment_repository import GarmentRepository
from ai.bo1_aya.bo1_aya_memory import thread_id_for
from ai.bo1_aya.bo1_aya_models import Garment
from ai.bo1_aya.bo1_aya_test_agent import ScriptedModel, _call, _seed, local_paths
from ai.bo1_aya.bo1_aya_tool_contracts import RequestConfirmationInput, ToolStatus
from ai.bo1_aya.bo1_aya_tools import BO1Tools
from ai.bo1_aya.bo1_aya_vector_repository import AuthenticatedUser, BO1VectorRepository
from ai.bo1_aya.bo1_aya_wardrobe_service import WardrobeService


def _propose(runner, principal, garment):
    request = AgentRequest(user_id=principal.user_id, session_id=uuid4(), message="Please delete my coat")
    response = runner.submit(request)
    assert response.status is ExecutionStatus.AWAITING_CONFIRMATION
    assert response.confirmation is not None
    assert response.confirmation_required.confirmation_token == response.confirmation.confirmation_id
    assert response.confirmation.user_id == principal.user_id
    assert response.confirmation.garment_id == garment.garment_id
    return request, response.confirmation


def _model(garment):
    return ScriptedModel([_call("request_confirmation", {
        "action": "delete_garment", "target_garment_ids": [str(garment.garment_id)],
        "reason": "User requested deletion",
    }, 1)])


def test_interrupt_approve_soft_delete_and_no_replay(local_paths):
    settings, database_path, memory_path = local_paths
    principal = AuthenticatedUser(uuid4())
    garment = _seed(settings, database_path, principal)
    with BO1AgentRunner(principal, settings=settings, database_path=database_path, memory_path=memory_path, llm=_model(garment)) as runner:
        request, confirmation = _propose(runner, principal, garment)
        snapshot = runner._graph.get_state({"configurable": {"thread_id": thread_id_for(principal, request.session_id)}})
        assert "confirm" in snapshot.next
        assert any(task.interrupts for task in snapshot.tasks)
        assert GarmentRepository(runner.database).get_garment(principal, garment.garment_id) is not None
        assert BO1VectorRepository(runner.qdrant).get_garment_vector(principal, garment.garment_id) is not None
        outcome = runner.resume_confirmation(principal, confirmation.confirmation_id, session_id=request.session_id, decision=Decision.APPROVE)
        assert outcome.status is ConfirmationState.CONSUMED
        assert outcome.garment_deleted and outcome.vector_synchronized
        assert GarmentRepository(runner.database).get_garment(principal, garment.garment_id) is None
        assert BO1VectorRepository(runner.qdrant).get_garment_vector(principal, garment.garment_id) is None
        assert GarmentRepository(runner.database).list_garments(principal) == []
        with pytest.raises(PermissionError, match="not pending"):
            runner.resume_confirmation(principal, confirmation.confirmation_id, session_id=request.session_id, decision=Decision.APPROVE)
    with BO1Database(database_path) as database:
        with database.transaction() as session:
            row = session.get(Garment, garment.garment_id)
            assert row is not None and row.deleted_at is not None


def test_reject_wrong_identity_thread_and_plain_text(local_paths):
    settings, database_path, memory_path = local_paths
    principal, other = AuthenticatedUser(uuid4()), AuthenticatedUser(uuid4())
    garment = _seed(settings, database_path, principal)
    with BO1AgentRunner(principal, settings=settings, database_path=database_path, memory_path=memory_path, llm=_model(garment)) as runner:
        request, confirmation = _propose(runner, principal, garment)
        with pytest.raises(PermissionError):
            runner.resume_confirmation(other, confirmation.confirmation_id, session_id=request.session_id, decision=Decision.APPROVE)
        with pytest.raises(ConfirmationConflict):
            runner.resume_confirmation(principal, confirmation.confirmation_id, session_id=uuid4(), decision=Decision.APPROVE)
        with pytest.raises(TypeError):
            runner.resume_confirmation(principal, confirmation.confirmation_id, session_id=request.session_id, decision="yes")
        with pytest.raises(PermissionError, match="pending authenticated confirmation"):
            runner.submit(AgentRequest(user_id=principal.user_id, session_id=request.session_id, message="yes"))
        result = runner.resume_confirmation(principal, confirmation.confirmation_id, session_id=request.session_id, decision=Decision.REJECT)
        assert result.status is ConfirmationState.REJECTED and not result.garment_deleted
        assert GarmentRepository(runner.database).get_garment(principal, garment.garment_id) is not None


def test_confirmation_persists_after_restart(local_paths):
    settings, database_path, memory_path = local_paths
    principal = AuthenticatedUser(uuid4())
    garment = _seed(settings, database_path, principal)
    with BO1AgentRunner(principal, settings=settings, database_path=database_path, memory_path=memory_path, llm=_model(garment)) as runner:
        request, confirmation = _propose(runner, principal, garment)
    with BO1AgentRunner(principal, settings=settings, database_path=database_path, memory_path=memory_path, llm=ScriptedModel([])) as runner:
        record = runner.confirmations.get(principal, confirmation.confirmation_id, thread_id=thread_id_for(principal, request.session_id), session_id=request.session_id)
        assert record.status is ConfirmationState.PENDING
        result = runner.resume_confirmation(principal, confirmation.confirmation_id, session_id=request.session_id, decision=Decision.CANCEL)
        assert result.status is ConfirmationState.REJECTED


def test_version_change_blocks_approval(local_paths):
    settings, database_path, memory_path = local_paths
    principal = AuthenticatedUser(uuid4())
    garment = _seed(settings, database_path, principal)
    with BO1AgentRunner(principal, settings=settings, database_path=database_path, memory_path=memory_path, llm=_model(garment)) as runner:
        request, confirmation = _propose(runner, principal, garment)
        with runner.database.transaction() as session:
            row = session.get(Garment, garment.garment_id)
            row.version += 1
        with pytest.raises(ConfirmationConflict, match="version changed"):
            runner.resume_confirmation(principal, confirmation.confirmation_id, session_id=request.session_id, decision=Decision.APPROVE)
        assert GarmentRepository(runner.database).get_garment(principal, garment.garment_id) is not None


def test_expiration_and_atomic_consumption(local_paths):
    settings, database_path, memory_path = local_paths
    principal = AuthenticatedUser(uuid4())
    garment = _seed(settings, database_path, principal)
    with BO1AgentRunner(principal, settings=settings, database_path=database_path, memory_path=memory_path, llm=_model(garment)) as runner:
        request, confirmation = _propose(runner, principal, garment)
        with runner.database.transaction() as session:
            from ai.bo1_aya.bo1_aya_models import Confirmation
            row = session.get(Confirmation, confirmation.confirmation_id)
            row.expires_at = datetime.now(timezone.utc) - timedelta(seconds=1)
        outcome = runner.resume_confirmation(principal, confirmation.confirmation_id, session_id=request.session_id, decision=Decision.APPROVE)
        assert outcome.status is ConfirmationState.EXPIRED and not outcome.garment_deleted
        assert GarmentRepository(runner.database).get_garment(principal, garment.garment_id) is not None


def test_qdrant_failure_keeps_repairable_tombstone(local_paths, monkeypatch):
    settings, database_path, memory_path = local_paths
    principal = AuthenticatedUser(uuid4())
    garment = _seed(settings, database_path, principal)
    with BO1AgentRunner(principal, settings=settings, database_path=database_path, memory_path=memory_path, llm=_model(garment)) as runner:
        request, confirmation = _propose(runner, principal, garment)
        original_delete = runner.qdrant.delete
        def fail_delete(*_):
            raise ConnectionError("synthetic Qdrant failure")
        monkeypatch.setattr(runner.qdrant, "delete", fail_delete)
        outcome = runner.resume_confirmation(principal, confirmation.confirmation_id, session_id=request.session_id, decision=Decision.APPROVE)
        assert outcome.garment_deleted and not outcome.vector_synchronized
        repository = GarmentRepository(runner.database)
        assert repository.get_garment(principal, garment.garment_id) is None
        assert repository.deletion_state(principal, garment.garment_id) == (True, "failed")
        assert BO1VectorRepository(runner.qdrant).get_garment_vector(principal, garment.garment_id) is not None
        vectors = BO1VectorRepository(runner.qdrant)
        wardrobe = WardrobeService(repository, vectors)
        tools = BO1Tools(principal, wardrobe, vectors)
        raw_hits = vectors.search_similar(principal, [1.0] + [0.0] * 511, 5)
        assert raw_hits  # The stale Qdrant point is still present after the injected failure.
        assert tools._owned_hits(raw_hits) == []  # Agent-facing retrieval filters SQL tombstones.
        monkeypatch.setattr(runner.qdrant, "delete", original_delete)
        assert runner.repair_deleted_vector(principal, garment.garment_id)
        assert repository.deletion_state(principal, garment.garment_id) == (True, "synced")
        assert BO1VectorRepository(runner.qdrant).get_garment_vector(principal, garment.garment_id) is None


def test_llm_arguments_and_plain_yes_cannot_authorize(local_paths):
    settings, database_path, memory_path = local_paths
    principal = AuthenticatedUser(uuid4())
    garment = _seed(settings, database_path, principal)
    invalid = ScriptedModel([_call("request_confirmation", {
        "action": "delete_garment", "target_garment_ids": [str(garment.garment_id)],
        "reason": "User asked", "user_id": str(principal.user_id), "decision": "approve",
    }, 1), _call("list_wardrobe", {}, 2),])
    with BO1AgentRunner(principal, settings=settings, database_path=database_path, memory_path=memory_path, llm=invalid) as runner:
        response = runner.submit(AgentRequest(user_id=principal.user_id, session_id=uuid4(), message="yes"))
        assert response.confirmation is None
        assert GarmentRepository(runner.database).get_garment(principal, garment.garment_id) is not None


def test_double_confirmation_has_single_winner(local_paths):
    settings, database_path, memory_path = local_paths
    principal = AuthenticatedUser(uuid4())
    garment = _seed(settings, database_path, principal)
    with BO1AgentRunner(principal, settings=settings, database_path=database_path, memory_path=memory_path, llm=_model(garment)) as runner:
        request, confirmation = _propose(runner, principal, garment)
        repository = ConfirmationRepository(runner.database)
        thread_id = thread_id_for(principal, request.session_id)
        def decide():
            try:
                return repository.decide(principal, confirmation.confirmation_id, thread_id=thread_id,
                                         session_id=request.session_id, decision=Decision.APPROVE).status
            except Exception as error:
                return type(error).__name__
        with ThreadPoolExecutor(max_workers=2) as pool:
            outcomes = list(pool.map(lambda _: decide(), range(2)))
        assert outcomes.count(ConfirmationState.CONSUMED) == 1
        assert outcomes.count("ConfirmationConflict") == 1, outcomes
        assert GarmentRepository(runner.database).get_garment(principal, garment.garment_id) is None


def test_multi_target_delete_is_rejected_before_persistence(local_paths):
    settings, database_path, memory_path = local_paths
    principal = AuthenticatedUser(uuid4())
    garment = _seed(settings, database_path, principal)
    with BO1AgentRunner(principal, settings=settings, database_path=database_path, memory_path=memory_path, llm=ScriptedModel([])) as runner:
        vectors = BO1VectorRepository(runner.qdrant)
        tools = BO1Tools(principal, WardrobeService(GarmentRepository(runner.database), vectors), vectors)
        result = tools.request_confirmation(RequestConfirmationInput(
            action="delete_garment", target_garment_ids=[garment.garment_id, uuid4()], reason="bulk deletion",
        ))
        assert result.status is ToolStatus.ERROR
        assert GarmentRepository(runner.database).get_garment(principal, garment.garment_id) is not None
