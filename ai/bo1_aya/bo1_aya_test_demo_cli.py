"""No-network tests for the gated BO1 PowerShell demo."""

from pathlib import Path
from tempfile import TemporaryDirectory
from uuid import uuid5
from datetime import datetime, timedelta, timezone

import pytest

from ai.bo1_aya.bo1_aya_database import BO1_ROOT, DEFAULT_SQLITE_PATH
from ai.bo1_aya.bo1_aya_dataset_loader import PRIVATE_CACHE
from ai.bo1_aya.bo1_aya_garment_repository import GarmentRepository
from ai.bo1_aya.bo1_aya_confirmation_contracts import ConfirmationState
from ai.bo1_aya.bo1_aya_confirmation_repository import ConfirmationRepository
from ai.bo1_aya.bo1_aya_memory import DEFAULT_MEMORY_PATH
from ai.bo1_aya.bo1_aya_test_agent import ScriptedModel, _answer, _call
import ai.bo1_aya.bo1_aya_demo_cli as demo


@pytest.fixture
def isolated_demo(monkeypatch):
    PRIVATE_CACHE.mkdir(parents=True, exist_ok=True)
    with TemporaryDirectory(prefix="bo1_aya_cli_test_", dir=PRIVATE_CACHE) as temporary:
        root = Path(temporary)
        monkeypatch.setattr(demo, "DEMO_ROOT", root)
        monkeypatch.setattr(demo, "DEMO_BUSINESS_PATH", root / "bo1_aya_demo_business.sqlite3")
        monkeypatch.setattr(demo, "DEMO_MEMORY_PATH", root / "bo1_aya_demo_memory.sqlite3")
        monkeypatch.setattr(demo, "DEMO_QDRANT_PATH", root / "bo1_aya_qdrant_data")
        monkeypatch.setattr(demo, "DEMO_IMAGE_ROOT", root / "bo1_aya_images")
        monkeypatch.setenv("BO1_ENABLE_LIVE_DEMO", "1")
        monkeypatch.setenv("BO1_GROQ_MODEL", demo.DEMO_MODEL)
        monkeypatch.setenv("GROQ_API_KEY", "dummy-test-secret")
        yield root


def test_activation_precedes_any_database_or_network(monkeypatch, tmp_path):
    monkeypatch.delenv("BO1_ENABLE_LIVE_DEMO", raising=False)
    monkeypatch.setattr(demo, "DEMO_ROOT", tmp_path / "bo1_aya_demo")
    with pytest.raises(RuntimeError, match="BO1_ENABLE_LIVE_DEMO"):
        demo.BO1DemoCLI()
    assert not demo.DEMO_ROOT.exists()


def test_model_and_key_required_before_database_init(monkeypatch, tmp_path):
    root = tmp_path / "bo1_aya_demo"
    monkeypatch.setattr(demo, "DEMO_ROOT", root)
    monkeypatch.setenv("BO1_ENABLE_LIVE_DEMO", "1")
    monkeypatch.delenv("BO1_GROQ_MODEL", raising=False)
    with pytest.raises(RuntimeError, match="BO1_GROQ_MODEL"):
        demo.BO1DemoCLI()
    monkeypatch.setenv("BO1_GROQ_MODEL", demo.DEMO_MODEL)
    monkeypatch.delenv("GROQ_API_KEY", raising=False)
    monkeypatch.delenv("BO1_GROQ_API_KEY", raising=False)
    with pytest.raises(RuntimeError, match="GROQ_API_KEY"):
        demo.BO1DemoCLI()
    assert not root.exists()


def test_demo_paths_session_seed_and_debug_tools(isolated_demo):
    model = ScriptedModel([_call("list_wardrobe", {}, 1), _answer("Three demo items are listed.")])
    output: list[str] = []
    with demo.BO1DemoCLI(llm=model, debug=True) as cli:
        assert cli.runner.database.path == demo.DEMO_BUSINESS_PATH.resolve() != DEFAULT_SQLITE_PATH.resolve()
        assert cli.runner.memory.path == demo.DEMO_MEMORY_PATH.resolve() != DEFAULT_MEMORY_PATH.resolve()
        assert cli.runner.settings.qdrant_local_path == demo.DEMO_QDRANT_PATH.resolve()
        assert cli.runner.settings.qdrant_local_path.is_relative_to(BO1_ROOT)
        assert cli.process_line("/help", output.append)
        assert cli.process_line("/seed-demo", output.append)
        assert cli.process_line("/seed-demo", output.append)  # Idempotent.
        rows = GarmentRepository(cli.runner.database).list_garments(cli.principal)
        assert {(row.category, row.color) for row in rows} == {
            ("jacket", "black"), ("shirt", "white"), ("trousers", "blue"),
        }
        assert all(row.embedding_sha256 is None and row.indexing_status == "failed" for row in rows)
        assert cli.process_line("List my demo wardrobe", output.append)
        assert "Executed tools: list_wardrobe" in output
        assert not cli.process_line("/exit", output.append)
    assert cli.runner._graph is None and cli.runner.qdrant._client is None
    assert cli.runner.memory._saver is None and cli.runner.database._engine is None
    assert "dummy-test-secret" not in "\n".join(output)


def test_persistent_session_after_restart(isolated_demo):
    with demo.BO1DemoCLI(llm=ScriptedModel([_answer("First response")])) as first:
        first.process_line("Remember this demo turn", lambda _: None)
        session_id = first.session_id
    continued = ScriptedModel([_answer("Second response")])
    with demo.BO1DemoCLI(llm=continued) as second:
        assert second.session_id == session_id
        second.process_line("Continue", lambda _: None)
    assert any(getattr(message, "content", None) == "Remember this demo turn" for message in continued.seen[0])


def test_interactive_exit_closes_runner(isolated_demo):
    prompts = iter(("/help", "/exit"))
    output: list[str] = []
    cli = demo.BO1DemoCLI(llm=ScriptedModel([]))
    cli.run(input_fn=lambda _: next(prompts), output=output.append)
    assert cli.runner._graph is None
    assert cli.runner.qdrant._client is None and cli.runner.memory._saver is None
    assert any("Commands:" in line for line in output)


def test_failed_pending_checkpoint_read_still_closes_runner(isolated_demo, monkeypatch):
    cli = demo.BO1DemoCLI(llm=ScriptedModel([]))
    def fail_read():
        raise RuntimeError("synthetic checkpoint read failure")
    monkeypatch.setattr(cli, "_load_pending_id", fail_read)
    with pytest.raises(RuntimeError, match="synthetic checkpoint read failure"):
        cli.open()
    assert cli.runner._graph is None
    assert cli.runner.qdrant._client is None
    assert cli.runner.memory._saver is None
    assert cli.runner.database._engine is None


def test_dedicated_reject_and_approve_commands(isolated_demo):
    jacket = uuid5(demo.DEMO_PRINCIPAL_ID, "bo1_aya_demo:jacket:black")
    shirt = uuid5(demo.DEMO_PRINCIPAL_ID, "bo1_aya_demo:shirt:white")
    model = ScriptedModel([
        _call("request_confirmation", {"action": "delete_garment", "target_garment_ids": [str(jacket)], "reason": "demo request"}, 1),
        _call("request_confirmation", {"action": "delete_garment", "target_garment_ids": [str(shirt)], "reason": "demo request"}, 2),
    ])
    output: list[str] = []
    with demo.BO1DemoCLI(llm=model, debug=True) as cli:
        cli.process_line("/seed-demo", output.append)
        cli.process_line("Please remove the jacket", output.append)
        first_id = cli.pending_id
        assert first_id is not None
        seen_before = len(model.seen)
        cli.process_line("Je confirme la suppression", output.append)
        assert len(model.seen) == seen_before
        assert all(f"/{command} {first_id}" in "\n".join(output) for command in ("approve", "reject", "cancel"))
        assert GarmentRepository(cli.runner.database).get_garment(cli.principal, jacket) is not None
        cli.process_line(f"/reject {first_id}", output.append)
        assert cli.pending_id is None
        assert any("No garment was deleted" in line for line in output)
        assert GarmentRepository(cli.runner.database).get_garment(cli.principal, jacket) is not None
        cli.process_line("Please remove the shirt", output.append)
        second_id = cli.pending_id
        assert second_id is not None and second_id != first_id
        cli.process_line(f"/approve {second_id}", output.append)
        assert cli.pending_id is None
        assert GarmentRepository(cli.runner.database).get_garment(cli.principal, shirt) is None
        assert any("rejected" in line for line in output)
        assert any("consumed" in line for line in output)
        assert any("Executed tools: request_confirmation" in line for line in output)


def test_rejection_then_consultation_sees_resolved_confirmation(isolated_demo):
    jacket = uuid5(demo.DEMO_PRINCIPAL_ID, "bo1_aya_demo:jacket:black")
    model = ScriptedModel([
        _call("request_confirmation", {"action": "delete_garment", "target_garment_ids": [str(jacket)], "reason": "demo request"}, 1),
        _call("list_wardrobe", {}, 2), _answer("Three demo garments remain."),
    ])
    output: list[str] = []
    with demo.BO1DemoCLI(llm=model) as cli:
        cli.process_line("/seed-demo", output.append)
        cli.process_line("Remove the jacket", output.append)
        confirmation_id = cli.pending_id
        assert confirmation_id is not None
        cli.process_line(f"/reject {confirmation_id}", output.append)
        cli.process_line("List my wardrobe", output.append)
        assert len(GarmentRepository(cli.runner.database).list_garments(cli.principal)) == 3
        assert "Three demo garments remain." in output
        assert any("Trusted confirmation outcome: rejected" in str(message.content) for message in model.seen[1])
    with demo.BO1DemoCLI(llm=ScriptedModel([_answer("History present")])) as continued:
        continued.process_line("Continue", lambda _: None)
        assert len(GarmentRepository(continued.runner.database).list_garments(continued.principal)) == 3


def test_expired_confirmation_can_be_closed_and_conversation_resumed(isolated_demo):
    jacket = uuid5(demo.DEMO_PRINCIPAL_ID, "bo1_aya_demo:jacket:black")
    model = ScriptedModel([
        _call("request_confirmation", {"action": "delete_garment", "target_garment_ids": [str(jacket)], "reason": "demo request"}, 1),
        _answer("The wardrobe remains available."),
    ])
    output: list[str] = []
    with demo.BO1DemoCLI(llm=model) as cli:
        cli.process_line("/seed-demo", output.append)
        cli.process_line("Remove the jacket", output.append)
        confirmation_id = cli.pending_id
        assert confirmation_id is not None
        from ai.bo1_aya.bo1_aya_models import Confirmation
        with cli.runner.database.transaction() as session:
            row = session.get(Confirmation, confirmation_id)
            row.expires_at = datetime.now(timezone.utc) - timedelta(seconds=1)
        cli.process_line("Another message", output.append)
        assert any("has expired" in line for line in output)
        cli.process_line(f"/cancel {confirmation_id}", output.append)
        record = ConfirmationRepository(cli.runner.database).get(
            cli.principal, confirmation_id,
            thread_id=demo.thread_id_for(cli.principal, cli.session_id), session_id=cli.session_id,
        )
        assert record.status is ConfirmationState.EXPIRED
        cli.process_line("List my wardrobe", output.append)
        assert "The wardrobe remains available." in output
        assert len(GarmentRepository(cli.runner.database).list_garments(cli.principal)) == 3


def test_pending_confirmation_recovered_after_restart(isolated_demo):
    jacket = uuid5(demo.DEMO_PRINCIPAL_ID, "bo1_aya_demo:jacket:black")
    model = ScriptedModel([_call("request_confirmation", {
        "action": "delete_garment", "target_garment_ids": [str(jacket)], "reason": "demo request",
    }, 1)])
    with demo.BO1DemoCLI(llm=model) as first:
        first.process_line("/seed-demo", lambda _: None)
        first.process_line("Remove jacket", lambda _: None)
        pending = first.pending_id
        assert pending is not None
    with demo.BO1DemoCLI(llm=ScriptedModel([])) as second:
        assert second.pending_id == pending
        lines: list[str] = []
        second.process_line(f"/cancel {pending}", lines.append)
        assert any("rejected" in line for line in lines)
        assert GarmentRepository(second.runner.database).get_garment(second.principal, jacket) is not None


def test_rejected_history_cannot_be_replayed_and_new_request_gets_new_id(isolated_demo):
    jacket = uuid5(demo.DEMO_PRINCIPAL_ID, "bo1_aya_demo:jacket:black")
    first = ScriptedModel([_call("request_confirmation", {
        "action": "delete_garment", "target_garment_ids": [str(jacket)], "reason": "first request",
    }, 1)])
    with demo.BO1DemoCLI(llm=first) as cli:
        cli.process_line("/seed-demo", lambda _: None)
        cli.process_line("Remove the black jacket", lambda _: None)
        old_id = cli.pending_id
        assert old_id is not None
        cli.process_line(f"/reject {old_id}", lambda _: None)
    stale = ScriptedModel([_answer(f"Confirmation {old_id} expires tomorrow. Use /approve {old_id}.")])
    output: list[str] = []
    with demo.BO1DemoCLI(llm=stale, debug=True) as cli:
        cli.process_line(f"/reject {old_id}", output.append)
        assert any("pending confirmation ID is required" in line for line in output)
        cli.process_line("Remove the black jacket", output.append)
        assert cli.pending_id is None
        assert str(old_id) not in "\n".join(output[1:])
        assert "Executed tools: none" in output
        assert any("No active confirmation" in line for line in output)
        assert GarmentRepository(cli.runner.database).get_garment(cli.principal, jacket) is not None
        assert all(str(old_id) not in str(message.content) for message in stale.seen[0] if getattr(message, "name", None) == "request_confirmation")
        old_record = cli.runner.confirmations.get(
            cli.principal, old_id,
            thread_id=demo.thread_id_for(cli.principal, cli.session_id), session_id=cli.session_id,
        )
        assert old_record.status is ConfirmationState.REJECTED
    renewed = ScriptedModel([_call("request_confirmation", {
        "action": "delete_garment", "target_garment_ids": [str(jacket)], "reason": "new request",
    }, 1)])
    with demo.BO1DemoCLI(llm=renewed) as cli:
        cli.process_line("Remove the black jacket again", lambda _: None)
        assert cli.pending_id is not None and cli.pending_id != old_id
        assert GarmentRepository(cli.runner.database).get_garment(cli.principal, jacket) is not None
        cli.process_line(f"/reject {cli.pending_id}", lambda _: None)


def test_fabricated_confirmation_id_without_tool_is_not_displayed(isolated_demo):
    from uuid import uuid4
    fake_id = uuid4()
    output: list[str] = []
    with demo.BO1DemoCLI(llm=ScriptedModel([_answer(f"Your confirmation_id is {fake_id}.")])) as cli:
        cli.process_line("Remove an item", output.append)
        assert cli.pending_id is None
        assert str(fake_id) not in "\n".join(output)
        assert any("No active confirmation" in line for line in output)


def test_expired_history_allows_fresh_request_after_restart(isolated_demo):
    from ai.bo1_aya.bo1_aya_models import Confirmation
    jacket = uuid5(demo.DEMO_PRINCIPAL_ID, "bo1_aya_demo:jacket:black")
    first = ScriptedModel([_call("request_confirmation", {
        "action": "delete_garment", "target_garment_ids": [str(jacket)], "reason": "old request",
    }, 1)])
    with demo.BO1DemoCLI(llm=first) as cli:
        cli.process_line("/seed-demo", lambda _: None)
        cli.process_line("Remove jacket", lambda _: None)
        old_id = cli.pending_id
        with cli.runner.database.transaction() as session:
            session.get(Confirmation, old_id).expires_at = datetime.now(timezone.utc) - timedelta(seconds=1)
    renewed = ScriptedModel([_call("request_confirmation", {
        "action": "delete_garment", "target_garment_ids": [str(jacket)], "reason": "fresh request",
    }, 1)])
    with demo.BO1DemoCLI(llm=renewed) as cli:
        assert cli.pending_id == old_id
        cli.process_line(f"/cancel {old_id}", lambda _: None)
        old_record = cli.runner.confirmations.get(
            cli.principal, old_id,
            thread_id=demo.thread_id_for(cli.principal, cli.session_id), session_id=cli.session_id,
        )
        assert old_record.status is ConfirmationState.EXPIRED
        cli.process_line("Remove jacket now", lambda _: None)
        assert cli.pending_id is not None and cli.pending_id != old_id
        assert GarmentRepository(cli.runner.database).get_garment(cli.principal, jacket) is not None
        cli.process_line(f"/reject {cli.pending_id}", lambda _: None)


def test_approved_deletion_then_wardrobe_reply_is_not_replaced(isolated_demo):
    jacket = uuid5(demo.DEMO_PRINCIPAL_ID, "bo1_aya_demo:jacket:black")
    model = ScriptedModel([
        _call("request_confirmation", {
            "action": "delete_garment", "target_garment_ids": [str(jacket)], "reason": "demo request",
        }, 1),
        _call("list_wardrobe", {}, 2),
        _answer("Après la suppression confirmée de la veste noire, il reste une chemise blanche et un pantalon bleu."),
    ])
    output: list[str] = []
    with demo.BO1DemoCLI(llm=model, debug=True) as cli:
        cli.process_line("/seed-demo", output.append)
        cli.process_line("Supprime ma veste noire", output.append)
        confirmation_id = cli.pending_id
        assert confirmation_id is not None
        cli.process_line(f"/approve {confirmation_id}", output.append)
        assert cli.pending_id is None
        assert GarmentRepository(cli.runner.database).get_garment(cli.principal, jacket) is None
        cli.process_line("Montre-moi tous les vêtements", output.append)
        assert "Executed tools: list_wardrobe" in output
        assert "Après la suppression confirmée de la veste noire, il reste une chemise blanche et un pantalon bleu." in output
        assert len(GarmentRepository(cli.runner.database).list_garments(cli.principal)) == 2


def test_historical_deletion_reference_survives_rejection_and_restart(isolated_demo):
    jacket = uuid5(demo.DEMO_PRINCIPAL_ID, "bo1_aya_demo:jacket:black")
    first = ScriptedModel([_call("request_confirmation", {
        "action": "delete_garment", "target_garment_ids": [str(jacket)], "reason": "demo request",
    }, 1)])
    with demo.BO1DemoCLI(llm=first) as cli:
        cli.process_line("/seed-demo", lambda _: None)
        cli.process_line("Supprime ma veste", lambda _: None)
        confirmation_id = cli.pending_id
        assert confirmation_id is not None
        cli.process_line(f"/reject {confirmation_id}", lambda _: None)
    model = ScriptedModel([
        _call("list_wardrobe", {}, 1),
        _answer("La suppression précédente a été refusée. Les trois vêtements sont encore présents."),
    ])
    output: list[str] = []
    with demo.BO1DemoCLI(llm=model) as cli:
        assert cli.pending_id is None
        cli.process_line("Montre le dressing après le refus", output.append)
        assert "La suppression précédente a été refusée. Les trois vêtements sont encore présents." in output
        assert len(GarmentRepository(cli.runner.database).list_garments(cli.principal)) == 3


def test_expired_confirmation_then_historical_wardrobe_reply(isolated_demo):
    from ai.bo1_aya.bo1_aya_models import Confirmation
    jacket = uuid5(demo.DEMO_PRINCIPAL_ID, "bo1_aya_demo:jacket:black")
    model = ScriptedModel([
        _call("request_confirmation", {
            "action": "delete_garment", "target_garment_ids": [str(jacket)], "reason": "demo request",
        }, 1),
        _call("list_wardrobe", {}, 2),
        _answer("La confirmation expirée n'a supprimé aucun vêtement ; les trois restent visibles."),
    ])
    output: list[str] = []
    with demo.BO1DemoCLI(llm=model) as cli:
        cli.process_line("/seed-demo", output.append)
        cli.process_line("Supprime ma veste", output.append)
        confirmation_id = cli.pending_id
        assert confirmation_id is not None
        with cli.runner.database.transaction() as session:
            session.get(Confirmation, confirmation_id).expires_at = datetime.now(timezone.utc) - timedelta(seconds=1)
        cli.process_line(f"/cancel {confirmation_id}", output.append)
        cli.process_line("Liste les vêtements", output.append)
        assert "La confirmation expirée n'a supprimé aucun vêtement ; les trois restent visibles." in output
        assert len(GarmentRepository(cli.runner.database).list_garments(cli.principal)) == 3
