"""Temporary SQLite only; no development DB, real Groq or Qdrant client."""

from concurrent.futures import ThreadPoolExecutor
from contextlib import closing
from datetime import datetime, timedelta, timezone
from hashlib import sha256
from pathlib import Path
from tempfile import TemporaryDirectory
from types import SimpleNamespace
from uuid import uuid4

import pytest
from sqlalchemy import create_engine, event, inspect, select, update
from sqlalchemy.orm import Session
from langchain_core.messages import AIMessage, ToolMessage
from langgraph.checkpoint.memory import InMemorySaver
from langgraph.types import Command
from pydantic import ValidationError

from ai.bo1_aya.bo1_aya_agent import build_bo1_graph
from ai.bo1_aya.bo1_aya_agent_runner import BO1AgentRunner
from ai.bo1_aya.bo1_aya_agent_tools import build_agent_tools
from ai.bo1_aya.bo1_aya_config import BO1Settings
from ai.bo1_aya.bo1_aya_confirmation_contracts import Decision
from ai.bo1_aya.bo1_aya_contracts import AgentRequest, ExecutionStatus, GarmentMetadata, SimilaritySearchResult
from ai.bo1_aya.bo1_aya_database import BO1Database
from ai.bo1_aya.bo1_aya_dataset_loader import PRIVATE_CACHE
from ai.bo1_aya.bo1_aya_fashion_review_contracts import FashionReviewDecision, PreparedFashionReview, fashion_corner_choices
from ai.bo1_aya.bo1_aya_fashion_review_repository import FashionReviewConflict, FashionReviewRepository
from ai.bo1_aya.bo1_aya_fashion_universe import BO1FashionUniverse
from ai.bo1_aya.bo1_aya_garment_repository import GarmentRepository
from ai.bo1_aya.bo1_aya_memory import thread_id_for
from ai.bo1_aya.bo1_aya_models import BO1Base, Confirmation, FashionReview, Garment
from ai.bo1_aya.bo1_aya_test_fashion_agent import NoWriteVectors, ScriptedModel, call
from ai.bo1_aya.bo1_aya_test_fashion_universe import FakeRuntime, vector
from ai.bo1_aya.bo1_aya_tools import BO1Tools
from ai.bo1_aya.bo1_aya_tool_contracts import ClassifyFashionCornerInput, RequestFashionConfirmationInput, ToolStatus
from ai.bo1_aya.bo1_aya_vector_repository import AuthenticatedUser
from ai.bo1_aya.bo1_aya_wardrobe_service import WardrobeService


@pytest.fixture(autouse=True)
def no_qdrant(monkeypatch):
    def forbidden(*args, **kwargs):
        pytest.fail("Qdrant construction/opening is forbidden in phase-3 tests")
    monkeypatch.setattr("qdrant_client.QdrantClient", forbidden)
    monkeypatch.setattr("ai.bo1_aya.bo1_aya_qdrant_service.BO1QdrantService.open", forbidden)


@pytest.fixture
def box():
    from PIL import Image
    PRIVATE_CACHE.mkdir(parents=True, exist_ok=True)
    with TemporaryDirectory(prefix="bo1_aya_fashion_phase3_", dir=PRIVATE_CACHE) as tmp:
        root = Path(tmp)
        image = root / "bo1_aya_article.png"
        Image.new("RGB", (12, 12), (30, 40, 50)).save(image)
        database = BO1Database(root / "bo1_aya_business.sqlite3").initialize()
        alice, bob = AuthenticatedUser(uuid4()), AuthenticatedUser(uuid4())
        meta = GarmentMetadata(user_id=alice.user_id, category="shirt", color="white")
        GarmentRepository(database).create_garment(alice, uuid4(), meta, "a" * 64)
        clock = SimpleNamespace(now=datetime(2030, 1, 1, tzinfo=timezone.utc))
        def resolve(principal, garment_id):
            if principal != alice or garment_id != meta.garment_id:
                raise PermissionError("article photo not owned")
            return image
        repo = FashionReviewRepository(database, garment_image_resolver=resolve, clock=lambda: clock.now)
        classifier = BO1FashionUniverse(FakeRuntime())
        result = classifier.classify_embedding(vector(), image_path="owned-image")
        prepared = repo.prepare(alice, meta.garment_id, result, sha256(image.read_bytes()).hexdigest(),
                                {"status": "checked", "candidates": []})
        session_id = uuid4()
        try:
            yield SimpleNamespace(root=root, image=image, db=database, alice=alice, bob=bob, meta=meta,
                clock=clock, repo=repo, classifier=classifier, prepared=prepared, session_id=session_id,
                thread=thread_id_for(alice, session_id), resolver=resolve)
        finally:
            database.close()


def propose(b, **kwargs):
    return b.repo.propose(b.alice, kwargs.pop("prepared", b.prepared), thread_id=b.thread,
        session_id=b.session_id, request_id=kwargs.pop("request_id", uuid4()), **kwargs)


def command(b, review, **changes):
    return FashionReviewDecision(**({"confirmation_id": review.confirmation_id,
        "session_id": b.session_id, "garment_id": b.meta.garment_id, "decision": "approve",
        "universe": "Wardrobe Studio", "corner": "Knit & Tops", "acknowledge_duplicates": True} | changes))


def test_clear_classification_confirmed_without_changing_garment_or_category(box):
    b = box
    review = propose(b)
    result = b.repo.decide(b.alice, command(b, review), thread_id=b.thread)
    assert result.status == "consumed" and result.confirmed_at == b.clock.now
    assert result.final_corner == "Knit & Tops"
    assert result.classification.prediction.corner == "Denim & Bottoms"
    assert result.config_version == b.prepared.classification.config_version
    assert b.repo.confirmed_for_article(b.alice, b.meta.garment_id) == result
    with b.db.transaction() as session:
        row = session.get(Garment, b.meta.garment_id)
        assert row.category == "shirt" and row.color == "white" and row.version == 1
        assert row.indexing_status == "pending"  # Corner review does not index anything.


def test_ambiguous_classification_can_be_corrected_to_any_valid_corner(box):
    runtime = FakeRuntime()
    runtime.encode_text = lambda prompts: (vector(),) * 30
    result = BO1FashionUniverse(runtime).classify_embedding(vector(), image_path="owned-image")
    prepared = box.repo.prepare(box.alice, box.meta.garment_id, result, box.prepared.source_image_sha256,
                                {"status": "unavailable", "candidates": []})
    review = propose(box, prepared=prepared)
    chosen = box.repo.decide(box.alice, command(box, review, universe="Vanity Lounge", corner="Bag Boutique"), thread_id=box.thread)
    assert chosen.classification.ambiguous
    assert chosen.final_universe == "Vanity Lounge" and chosen.final_corner == "Bag Boutique"
    assert sum(len(v) for v in fashion_corner_choices().values()) == 15


@pytest.mark.parametrize("decision", ["reject", "cancel"])
def test_refusal_has_no_confirmed_assignment(box, decision):
    review = propose(box)
    result = box.repo.decide(box.alice, command(box, review, decision=decision, universe=None, corner=None,
                                               acknowledge_duplicates=False), thread_id=box.thread)
    assert result.status == "rejected" and result.final_corner is None
    assert box.repo.confirmed_for_article(box.alice, box.meta.garment_id) is None


def test_expired_review_commits_expired_status_and_rejects_replay(box):
    review = propose(box)
    box.clock.now += timedelta(minutes=6)
    result = box.repo.decide(box.alice, command(box, review), thread_id=box.thread)
    assert result.status == "expired" and result.confirmed_at is None
    with pytest.raises(FashionReviewConflict):
        box.repo.decide(box.alice, command(box, review), thread_id=box.thread)
    fresh = propose(box)
    assert fresh.confirmation_id != review.confirmation_id


def test_double_validation_rejected_and_request_replay_is_scoped(box):
    request = uuid4()
    review = propose(box, request_id=request)
    assert propose(box, request_id=request) == review
    box.repo.decide(box.alice, command(box, review), thread_id=box.thread)
    with pytest.raises(FashionReviewConflict):
        box.repo.decide(box.alice, command(box, review), thread_id=box.thread)
    with pytest.raises(FashionReviewConflict):
        propose(box, request_id=request, prepared=box.prepared.model_copy(update={"garment_id": uuid4()}))


def test_wrong_owner_thread_session_and_article_cannot_confirm(box):
    b = box
    review = propose(b)
    with pytest.raises(FashionReviewConflict):
        b.repo.decide(b.bob, command(b, review), thread_id=thread_id_for(b.bob, b.session_id))
    with pytest.raises(FashionReviewConflict):
        b.repo.decide(b.alice, command(b, review), thread_id="wrong-thread")
    with pytest.raises(FashionReviewConflict):
        b.repo.decide(b.alice, command(b, review, session_id=uuid4()), thread_id=b.thread)
    with pytest.raises(FashionReviewConflict):
        b.repo.decide(b.alice, command(b, review, garment_id=uuid4()), thread_id=b.thread)


@pytest.mark.parametrize("change", ["deleted", "version"])
def test_article_deleted_or_changed_after_proposal_cannot_be_confirmed(box, change):
    review = propose(box)
    with box.db.transaction() as session:
        row = session.get(Garment, box.meta.garment_id)
        if change == "deleted":
            row.deleted_at = box.clock.now
        else:
            row.version += 1
    with pytest.raises(FashionReviewConflict):
        box.repo.decide(box.alice, command(box, review), thread_id=box.thread)


def test_nonexistent_article_or_wrong_photo_cannot_be_linked(box):
    with pytest.raises(FashionReviewConflict):
        box.repo.prepare(box.alice, uuid4(), box.prepared.classification, box.prepared.source_image_sha256, {})
    with pytest.raises(FashionReviewConflict):
        box.repo.prepare(box.bob, box.meta.garment_id, box.prepared.classification, box.prepared.source_image_sha256, {})
    with pytest.raises(FashionReviewConflict):
        box.repo.prepare(box.alice, box.meta.garment_id, box.prepared.classification, "b" * 64, {})


def test_photo_changed_after_proposal_cannot_be_confirmed(box):
    review = propose(box)
    box.image.write_bytes(b"changed-image")
    with pytest.raises(FashionReviewConflict):
        box.repo.decide(box.alice, command(box, review), thread_id=box.thread)


def test_failed_transaction_rolls_back_decision_and_assignment(box):
    review = propose(box)
    def fail(conn, cursor, statement, parameters, context, executemany):
        if statement.lstrip().startswith("UPDATE bo1_aya_fashion_reviews"):
            raise RuntimeError("simulated database write failure")
    event.listen(box.db._engine, "before_cursor_execute", fail)
    try:
        with pytest.raises(RuntimeError, match="simulated"):
            box.repo.decide(box.alice, command(box, review), thread_id=box.thread)
    finally:
        event.remove(box.db._engine, "before_cursor_execute", fail)
    assert box.repo.get(box.alice, review.confirmation_id, thread_id=box.thread, session_id=box.session_id).status == "pending"
    assert box.repo.confirmed_for_article(box.alice, box.meta.garment_id) is None
    assert box.repo.decide(box.alice, command(box, review), thread_id=box.thread).status == "consumed"


def test_concurrent_confirmations_only_one_wins(box):
    review = propose(box)
    def decide(_):
        try:
            return box.repo.decide(box.alice, command(box, review), thread_id=box.thread).status
        except FashionReviewConflict:
            return "conflict"
    with ThreadPoolExecutor(max_workers=2) as pool:
        assert sorted(pool.map(decide, range(2))) == ["conflict", "consumed"]


def test_concurrent_proposals_for_same_article_only_one_pending(box):
    def attempt(_):
        try:
            return propose(box).status
        except FashionReviewConflict:
            return "conflict"
    with ThreadPoolExecutor(max_workers=2) as pool:
        assert sorted(pool.map(attempt, range(2))) == ["conflict", "pending"]


@pytest.mark.parametrize("changes", [{"corner": "Outerwear Lab", "universe": "Vanity Lounge"},
    {"acknowledge_duplicates": False}, {"acknowledge_duplicates": "yes"}, {"corner": "unknown"}])
def test_confirmation_requires_exact_pair_and_explicit_duplicate_acknowledgment(box, changes):
    review = propose(box)
    with pytest.raises(ValidationError):
        command(box, review, **changes)
    with pytest.raises(TypeError):
        box.repo.decide(box.alice, "oui", thread_id=box.thread)


def make_runner(b, saver=None):
    def resolve(ref):
        if ref != "owned-image":
            raise PermissionError("image is not authorized")
        return b.image
    runner = BO1AgentRunner(b.alice, settings=BO1Settings(_env_file=None),
        database_path=b.db.path, memory_path=b.root / "bo1_aya_memory.sqlite3",
        image_resolver=resolve,
        garment_image_resolver=b.resolver)
    # Bind the initialized temporary database, never runner.open()/a Qdrant client.
    runner.database = b.db
    runner.fashion_reviews = b.repo
    vectors = NoWriteVectors()
    business = BO1Tools(b.alice, WardrobeService(GarmentRepository(b.db), vectors), vectors,
        image_resolver=runner.image_resolver, fashion_classifier=b.classifier, fashion_reviews=b.repo)
    def request_review(messages):
        payload = next(m for m in reversed(messages) if isinstance(m, ToolMessage))
        import json
        analysis_id = json.loads(payload.content)["data"]["analysis_id"]
        return call("request_fashion_confirmation", {"analysis_id": analysis_id, "garment_id": str(b.meta.garment_id)}, "review")
    model = ScriptedModel([call("classify_fashion_corner", {"image_ref": "owned-image"}), request_review])
    runner._graph = build_bo1_graph(business, model, saver or InMemorySaver(), runner.settings,
        principal=b.alice, fashion_reviews=b.repo)
    return runner, business, vectors, model


def pending_response(b, runner):
    return runner.submit(AgentRequest(user_id=b.alice.user_id, session_id=b.session_id, message="Classe cet article et propose une vérification du corner."))


def test_langgraph_structured_confirmation_interrupt_and_resume(box):
    runner, business, vectors, model = make_runner(box)
    response = pending_response(box, runner)
    assert response.status is ExecutionStatus.AWAITING_CONFIRMATION
    assert response.confirmation is None and response.confirmation_required is None
    assert response.fashion_review.status == "pending"
    assert sum(len(v) for v in response.fashion_corner_choices.values()) == 15
    assert vectors.reads == [box.alice.user_id]
    with pytest.raises(PermissionError):
        runner.submit(AgentRequest(user_id=box.alice.user_id, session_id=box.session_id, message="oui"))
    with pytest.raises(TypeError):
        runner.resume_fashion_confirmation(box.alice, "oui")
    decided = runner.resume_fashion_confirmation(box.alice, command(box, response.fashion_review))
    assert decided.status == "consumed"
    config = {"configurable": {"thread_id": box.thread}}
    snapshot = runner._graph.get_state(config)
    assert snapshot.next == () and snapshot.values["pending_fashion_review"] is None
    assert snapshot.values["pending_confirmation"] is None
    with pytest.raises(FashionReviewConflict):
        runner.resume_fashion_confirmation(box.alice, command(box, response.fashion_review))
    assert len(model.tools) == 11
    assert "classify_fashion_corner" in {tool.name for tool in model.tools}
    assert "resume_fashion_confirmation" not in {tool.name for tool in model.tools}


def test_forged_direct_graph_resume_cannot_commit_a_fashion_choice(box):
    runner, _, _, _ = make_runner(box)
    response = pending_response(box, runner)
    with pytest.raises(PermissionError):
        runner._graph.invoke(Command(resume={"operation_type": "validate_fashion_corner",
            "confirmation_id": str(response.fashion_review.confirmation_id)}),
            {"configurable": {"thread_id": box.thread}})
    assert box.repo.confirmed_for_article(box.alice, box.meta.garment_id) is None


def test_sql_commit_with_failed_checkpoint_can_be_recovered_without_second_write(box):
    runner, _, _, _ = make_runner(box)
    response = pending_response(box, runner)
    original = runner._graph.invoke
    def fail(*args, **kwargs):
        raise RuntimeError("simulated checkpoint failure")
    runner._graph.invoke = fail
    with pytest.raises(RuntimeError):
        runner.resume_fashion_confirmation(box.alice, command(box, response.fashion_review))
    runner._graph.invoke = original
    assert box.repo.confirmed_for_article(box.alice, box.meta.garment_id).status == "consumed"
    assert runner.recover_fashion_resume(box.alice, response.fashion_review.confirmation_id,
        session_id=box.session_id).status == "consumed"


def test_migration_additive_backed_up_idempotent_and_preserves_historical_rows(box):
    path = box.root / "bo1_aya_legacy.sqlite3"
    engine = create_engine(f"sqlite+pysqlite:///{path.as_posix()}")
    BO1Base.metadata.create_all(engine, tables=[Garment.__table__, Confirmation.__table__])
    with Session(engine) as session:
        session.add(Garment(garment_id=uuid4(), user_id=box.alice.user_id, request_id=uuid4(),
                            category="jeans", attribute_provenance={}, indexing_status="pending"))
        session.commit()
    with engine.connect() as connection:
        before = connection.exec_driver_sql("SELECT sql FROM sqlite_master WHERE name='bo1_aya_garments'").scalar()
    engine.dispose()
    migrated = BO1Database(path)
    try:
        migrated.initialize()
        assert "bo1_aya_fashion_reviews" in inspect(migrated._engine).get_table_names()
        with migrated.transaction() as session:
            assert session.connection().exec_driver_sql("PRAGMA foreign_keys").scalar() == 1
            assert session.scalar(select(Garment.category)) == "jeans"
            assert session.connection().exec_driver_sql("SELECT sql FROM sqlite_master WHERE name='bo1_aya_garments'").scalar() == before
        migrated.close()
        migrated.initialize()
        assert len(list(box.root.glob("bo1_aya_backup_bo1_aya_legacy_*.sqlite3"))) == 1
    finally:
        migrated.close()


def test_new_confirmed_revision_wins_even_when_confirmation_dates_are_equal(box):
    first = propose(box)
    box.repo.decide(box.alice, command(box, first), thread_id=box.thread)
    second = propose(box)
    box.repo.decide(box.alice, command(box, second, corner="Outerwear Lab"), thread_id=box.thread)
    current = box.repo.confirmed_for_article(box.alice, box.meta.garment_id)
    assert current.review_version == 2 and current.final_corner == "Outerwear Lab"
    assert current.confirmed_at == first.created_at  # Clock deliberately frozen.


@pytest.mark.parametrize("decision", ["reject", "expired"])
def test_graph_refusal_and_expiration_resume_without_assignment(box, decision):
    runner, _, _, _ = make_runner(box)
    response = pending_response(box, runner)
    if decision == "expired":
        box.clock.now += timedelta(minutes=6)
        choice = command(box, response.fashion_review)
    else:
        choice = command(box, response.fashion_review, decision="reject", universe=None, corner=None,
                         acknowledge_duplicates=False)
    result = runner.resume_fashion_confirmation(box.alice, choice)
    assert result.status == ("expired" if decision == "expired" else "rejected")
    assert box.repo.confirmed_for_article(box.alice, box.meta.garment_id) is None
    assert runner._graph.get_state({"configurable": {"thread_id": box.thread}}).next == ()


def test_restart_reuses_sql_proposal_and_validates_structured_choice(box):
    saver = InMemorySaver()
    runner, _, _, _ = make_runner(box, saver)
    response = pending_response(box, runner)
    restarted, _, _, _ = make_runner(box, saver)
    result = restarted.resume_fashion_confirmation(box.alice, command(box, response.fashion_review))
    assert result.confirmation_id == response.fashion_review.confirmation_id and result.status == "consumed"


def test_migration_refuses_incompatible_preexisting_fashion_table(box):
    from sqlite3 import connect
    path = box.root / "bo1_aya_incompatible.sqlite3"
    with closing(connect(path)) as connection:
        with connection:
            connection.execute("CREATE TABLE bo1_aya_fashion_reviews (obsolete TEXT)")
            connection.execute("INSERT INTO bo1_aya_fashion_reviews VALUES ('preserve-me')")
    with pytest.raises(RuntimeError, match="incompatible"):
        BO1Database(path).initialize()
    with closing(connect(path)) as connection:
        assert connection.execute("SELECT obsolete FROM bo1_aya_fashion_reviews").fetchone() == ("preserve-me",)


def test_current_assignment_not_exposed_after_article_version_changes(box):
    review = propose(box)
    box.repo.decide(box.alice, command(box, review), thread_id=box.thread)
    with box.db.transaction() as session:
        session.get(Garment, box.meta.garment_id).version += 1
    assert box.repo.confirmed_for_article(box.alice, box.meta.garment_id) is None


def test_duplicate_candidates_preserved_but_existing_source_article_excluded(box):
    _, business, vectors, _ = make_runner(box)
    other = GarmentMetadata(user_id=box.alice.user_id, category="shirt", color="white")
    GarmentRepository(box.db).create_garment(box.alice, uuid4(), other, "b" * 64)
    with box.db.transaction() as session:
        for garment_id in (box.meta.garment_id, other.garment_id):
            session.get(Garment, garment_id).indexing_status = "indexed"
    vectors.hits = [SimilaritySearchResult(user_id=meta.user_id, garment_id=meta.garment_id,
                    metadata=meta, score=.99) for meta in (box.meta, other)]
    analysis = business.classify_fashion_corner(ClassifyFashionCornerInput(image_ref="owned-image"))
    result = business.request_fashion_confirmation(RequestFashionConfirmationInput(
        analysis_id=analysis.data.analysis_id, garment_id=box.meta.garment_id))
    assert result.status is ToolStatus.AWAITING_CONFIRMATION
    snapshot = result.data.duplicate_snapshot
    assert snapshot["status"] == "checked" and len(snapshot["candidates"]) == 1
    assert snapshot["candidates"][0]["garment"]["garment_id"] == str(other.garment_id)
    assert snapshot["candidates"][0]["duplicate_confirmed"] is False
    review = propose(box, prepared=result.data)
    with pytest.raises(ValidationError):
        command(box, review, acknowledge_duplicates=False)


def test_duplicate_backend_failure_is_explicit_and_not_a_false_negative(box):
    _, business, vectors, _ = make_runner(box)
    def fail(*args):
        raise ConnectionError("test backend unavailable")
    vectors.search_similar = fail
    analysis = business.classify_fashion_corner(ClassifyFashionCornerInput(image_ref="owned-image"))
    result = business.request_fashion_confirmation(RequestFashionConfirmationInput(
        analysis_id=analysis.data.analysis_id, garment_id=box.meta.garment_id))
    assert result.status is ToolStatus.AWAITING_CONFIRMATION
    assert result.data.duplicate_snapshot["status"] == "unavailable"
    assert result.data.duplicate_snapshot["error_code"] == "DEPENDENCY_ERROR"


def test_fashion_decision_does_not_match_a_deletion_confirmation(box):
    from ai.bo1_aya.bo1_aya_confirmation_repository import ConfirmationRepository
    deletion = ConfirmationRepository(box.db).propose(box.alice, thread_id=box.thread,
        session_id=box.session_id, request_id=uuid4(), garment_id=box.meta.garment_id,
        expires_at=datetime.now(timezone.utc) + timedelta(minutes=5))
    with pytest.raises(FashionReviewConflict):
        box.repo.decide(box.alice, command(box, deletion), thread_id=box.thread)
    with box.db.transaction() as session:
        assert session.get(Garment, box.meta.garment_id).deleted_at is None


def test_expired_or_resolved_review_cannot_be_presented_as_active(box):
    review = propose(box)
    assert box.repo.require_active(box.alice, review.confirmation_id, thread_id=box.thread,
                                  session_id=box.session_id).status == "pending"
    box.clock.now += timedelta(minutes=5)
    with pytest.raises(FashionReviewConflict):
        box.repo.require_active(box.alice, review.confirmation_id, thread_id=box.thread, session_id=box.session_id)


def test_pending_review_choices_cannot_be_forged_in_agent_response(box):
    from ai.bo1_aya.bo1_aya_contracts import AgentResponse
    runner, _, _, _ = make_runner(box)
    response = pending_response(box, runner)
    data = response.model_dump()
    data["fashion_corner_choices"] = {"Wardrobe Studio": ["Invented corner"]}
    with pytest.raises(ValidationError):
        AgentResponse.model_validate(data)


def test_mixed_fashion_and_deletion_requests_are_rejected_before_proposals(box):
    runner, business, _, _ = make_runner(box)
    batch = AIMessage(content="", tool_calls=[
        {"name": "request_confirmation", "id": "delete", "args": {"action": "delete_garment",
         "target_garment_ids": [str(box.meta.garment_id)], "reason": "mixed request"}},
        {"name": "request_fashion_confirmation", "id": "fashion", "args": {
         "analysis_id": str(uuid4()), "garment_id": str(box.meta.garment_id)}},
    ])
    runner._graph = build_bo1_graph(business, ScriptedModel([batch, AIMessage(content="Utilisez deux demandes distinctes.")]),
        InMemorySaver(), runner.settings, principal=box.alice, fashion_reviews=box.repo)
    response = runner.submit(AgentRequest(user_id=box.alice.user_id, session_id=box.session_id, message="Demande mixte"))
    assert response.status is ExecutionStatus.COMPLETED
    with box.db.transaction() as session:
        assert session.scalar(select(FashionReview)) is None
        assert session.scalar(select(Confirmation)) is None
