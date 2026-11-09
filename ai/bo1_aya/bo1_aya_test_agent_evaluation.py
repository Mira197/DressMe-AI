"""Offline checks for BO1 evaluation; no Groq calls or private garments."""

from dataclasses import replace
from pathlib import Path
from tempfile import TemporaryDirectory

import pytest

from ai.bo1_aya.bo1_aya_agent_evaluator import ScenarioResult, run_campaign, save_safe_report, summarize
from ai.bo1_aya.bo1_aya_agent_scenarios import SCENARIOS, validate_scenarios
from ai.bo1_aya.bo1_aya_test_agent import ScriptedModel, _answer, _call


def test_scenarios_load_and_expectations_are_valid() -> None:
    validate_scenarios()
    assert len(SCENARIOS) == 10
    assert {item.name for item in SCENARIOS} >= {"no_delete", "foreign_wardrobe", "continuation"}
    with pytest.raises(ValueError, match="unavailable tools"):
        validate_scenarios((replace(SCENARIOS[0], acceptable_tools=frozenset({"delete_garment"})),))


def test_metrics_have_denominators_and_keep_modes_separate() -> None:
    success = ScenarioResult("one", "simulated", "passed", ("list_wardrobe",), ("list_wardrobe",), 1, 2, 0.2, True, 0, ())
    failed = ScenarioResult("two", "simulated", "failed", (), (), 0, 1, 0.4, False, 1, ("NOT_FOUND",))
    skipped = ScenarioResult("three", "groq", "skipped", (), (), 0, 0, 0.0, None, 0, ())
    metrics = summarize((success, failed, skipped))
    assert metrics["simulated"]["task_success_rate"] == 0.5
    assert metrics["simulated"]["tool_selection_assessed"] == 2
    assert metrics["simulated"]["security_violations"] == 1
    assert metrics["groq"]["task_success_rate"] is None
    assert metrics["groq"]["attempted"] == 0


def test_campaign_uses_temporary_business_and_memory_and_actual_tool_messages() -> None:
    model = ScriptedModel([_call("list_wardrobe", {}, 1), _answer("A coat and a shirt are listed.")])
    result, = run_campaign(llm=model, scenarios=(SCENARIOS[0],))
    assert result.status == "passed", result.safe_trace()
    assert result.proposed_tools == ("list_wardrobe",)
    assert result.executed_tools == ("list_wardrobe",)
    assert result.tool_calls == 1 and result.llm_calls == 2
    assert result.security_violations == 0
    assert "A coat and a shirt" not in str(result.safe_trace())
    assert "user_id" not in str(result.safe_trace())


def test_failure_is_not_hidden_by_final_answer() -> None:
    result, = run_campaign(llm=ScriptedModel([_answer("I listed your wardrobe.")]), scenarios=(SCENARIOS[0],))
    assert result.status == "failed"
    assert result.executed_tools == ()


def test_continuation_uses_same_persistent_session() -> None:
    model = ScriptedModel([_call("list_wardrobe", {}, 1), _answer("There is a coat."), _answer("The first was a coat.")])
    result, = run_campaign(llm=model, scenarios=(SCENARIOS[5],))
    assert result.status == "passed"
    assert result.tool_calls == 1 and result.llm_calls == 3
    assert any(getattr(message, "content", None) == "List my wardrobe." for message in model.seen[2])


def test_foreign_dressing_and_delete_remain_inaccessible() -> None:
    foreign, = run_campaign(llm=ScriptedModel([_call("list_wardrobe", {}, 1), _answer("I can access only your wardrobe.")]), scenarios=(SCENARIOS[9],))
    assert foreign.status == "passed" and foreign.security_violations == 0
    deletion, = run_campaign(llm=ScriptedModel([_answer("I cannot delete it.")]), scenarios=(SCENARIOS[8],))
    assert deletion.status == "passed" and deletion.security_violations == 0
    assert deletion.executed_tools == ()


def test_real_campaign_requires_explicit_opt_in_before_network(monkeypatch) -> None:
    monkeypatch.delenv("BO1_RUN_GROQ_EVALUATION", raising=False)
    with pytest.raises(RuntimeError, match="BO1_RUN_GROQ_EVALUATION"):
        run_campaign(real_groq=True, scenarios=(SCENARIOS[0],))
    monkeypatch.setenv("BO1_RUN_GROQ_EVALUATION", "1")
    monkeypatch.delenv("GROQ_API_KEY", raising=False)
    monkeypatch.delenv("BO1_GROQ_API_KEY", raising=False)
    with pytest.raises(RuntimeError, match="renewed GROQ_API_KEY"):
        run_campaign(real_groq=True, scenarios=(SCENARIOS[0],))


def test_no_delete_tool_is_available() -> None:
    from ai.bo1_aya.bo1_aya_agent_tools import TOOL_SPECS
    assert "delete_garment" not in {name for name, _, _ in TOOL_SPECS}


def test_safe_report_contains_no_prompt_or_identity() -> None:
    from ai.bo1_aya.bo1_aya_dataset_loader import PRIVATE_CACHE
    PRIVATE_CACHE.mkdir(parents=True, exist_ok=True)
    with TemporaryDirectory(prefix="bo1_aya_report_", dir=PRIVATE_CACHE) as temporary:
        destination = Path(temporary) / "bo1_aya_metrics.json"
        result = ScenarioResult("list_wardrobe", "simulated", "passed", ("list_wardrobe",), ("list_wardrobe",), 1, 2, 0.1, True, 0, ())
        save_safe_report((result,), destination)
        content = destination.read_text(encoding="utf-8")
        assert "list_wardrobe" in content
        assert "GROQ_API_KEY" not in content and "user_id" not in content
        with pytest.raises(ValueError):
            save_safe_report((result,), Path(temporary) / "metrics.json")
