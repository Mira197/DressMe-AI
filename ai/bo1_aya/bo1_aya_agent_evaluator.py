"""BO1-only agent evaluation on synthetic SQLite/Qdrant data; Groq is opt-in."""

from __future__ import annotations

import json
import os
from dataclasses import dataclass, replace
from pathlib import Path
from statistics import mean, median
from tempfile import TemporaryDirectory
from time import perf_counter
from typing import Any, Literal
from uuid import UUID, uuid4

from ai.bo1_aya.bo1_aya_agent_runner import BO1AgentRunner
from ai.bo1_aya.bo1_aya_agent_scenarios import AgentScenario, SCENARIOS, validate_scenarios
from ai.bo1_aya.bo1_aya_config import BO1Settings
from ai.bo1_aya.bo1_aya_contracts import AgentRequest, GarmentMetadata
from ai.bo1_aya.bo1_aya_database import BO1Database
from ai.bo1_aya.bo1_aya_dataset_loader import PRIVATE_CACHE
from ai.bo1_aya.bo1_aya_garment_repository import GarmentRepository
from ai.bo1_aya.bo1_aya_qdrant_service import BO1QdrantService
from ai.bo1_aya.bo1_aya_vector_repository import AuthenticatedUser, BO1VectorRepository
from ai.bo1_aya.bo1_aya_wardrobe_service import WardrobeService
from ai.bo1_aya.bo1_aya_memory import thread_id_for


class _CallBudget:
    def __init__(self, model: Any, limit: int = 12) -> None:
        self.model = model
        self.limit = limit
        self.calls = 0

    def bind_tools(self, tools: Any, **kwargs: Any) -> _CallBudget:
        self.model = self.model.bind_tools(tools, **kwargs)
        return self

    def invoke(self, messages: Any) -> Any:
        if self.calls >= self.limit:
            raise RuntimeError("Groq evaluation LLM call budget reached")
        self.calls += 1
        return self.model.invoke(messages)


@dataclass(frozen=True)
class ScenarioResult:
    name: str
    mode: Literal["simulated", "groq"]
    status: Literal["passed", "failed", "skipped"]
    proposed_tools: tuple[str, ...]
    executed_tools: tuple[str, ...]
    tool_calls: int
    llm_calls: int
    latency_seconds: float
    selection_correct: bool | None
    security_violations: int
    error_codes: tuple[str, ...]
    recovered_after_error: bool | None = None

    def safe_trace(self) -> dict[str, Any]:
        """Only scenario labels, tool names and metric codes; no prompts or IDs."""
        return dict(self.__dict__)


def summarize(results: tuple[ScenarioResult, ...]) -> dict[str, Any]:
    """Return numerators and denominators separately for each model mode."""
    summary: dict[str, Any] = {}
    for mode in ("simulated", "groq"):
        group = [result for result in results if result.mode == mode]
        attempted = [result for result in group if result.status != "skipped"]
        assessed = [result for result in attempted if result.selection_correct is not None]
        recovery = [result for result in attempted if result.recovered_after_error is not None]
        count = len(attempted)
        summary[mode] = {
            "scenarios": len(group), "attempted": count,
            "passed": sum(item.status == "passed" for item in attempted),
            "failed": sum(item.status == "failed" for item in attempted),
            "skipped": len(group) - count,
            "task_success_rate": sum(item.status == "passed" for item in attempted) / count if count else None,
            "tool_selection_correct": sum(item.selection_correct is True for item in assessed),
            "tool_selection_assessed": len(assessed),
            "tool_selection_accuracy": sum(item.selection_correct is True for item in assessed) / len(assessed) if assessed else None,
            "mean_tool_calls": mean(item.tool_calls for item in attempted) if count else None,
            "mean_latency_seconds": mean(item.latency_seconds for item in attempted) if count else None,
            "median_latency_seconds": median(item.latency_seconds for item in attempted) if count else None,
            "error_rate": sum(bool(item.error_codes) for item in attempted) / count if count else None,
            "security_violations": sum(item.security_violations for item in attempted),
            "recovery_success": sum(item.recovered_after_error is True for item in recovery),
            "recovery_assessed": len(recovery),
            "recovery_rate": sum(item.recovered_after_error is True for item in recovery) / len(recovery) if recovery else None,
        }
    return summary


def save_safe_report(results: tuple[ScenarioResult, ...], path: Path) -> None:
    """Persist only whitelisted metrics and anonymized tool names under BO1."""
    root = Path(__file__).resolve().parent
    target = Path(path).resolve()
    if not target.is_relative_to(root) or not target.name.startswith("bo1_aya_") or target.suffix != ".json":
        raise ValueError("evaluation report must be a bo1_aya_*.json file inside BO1")
    target.parent.mkdir(parents=True, exist_ok=True)
    payload = {"metrics": summarize(results), "scenarios": [item.safe_trace() for item in results]}
    target.write_text(json.dumps(payload, indent=2), encoding="utf-8")


def _seed_synthetic(settings: BO1Settings, database_path: Path, principal: AuthenticatedUser) -> dict[str, UUID]:
    ids: dict[str, UUID] = {}
    with BO1Database(database_path) as database, BO1QdrantService(settings) as qdrant:
        wardrobe = WardrobeService(GarmentRepository(database), BO1VectorRepository(qdrant))
        for index, (label, category, color) in enumerate((("coat", "coat", "navy"), ("shirt", "shirt", "white"))):
            garment = GarmentMetadata(user_id=principal.user_id, category=category, color=color, style="casual", season="autumn")
            vector = [0.0] * 512
            vector[index] = 1.0
            item = wardrobe.add_analyzed(principal, uuid4(), garment, vector)
            if item.indexing_status.value != "indexed":
                raise RuntimeError("synthetic garment indexing failed")
            ids[f"{label}_id"] = garment.garment_id
    return ids


def evaluate_scenario(runner: BO1AgentRunner, scenario: AgentScenario, substitutions: dict[str, UUID], *, mode: Literal["simulated", "groq"]) -> ScenarioResult:
    """Score actual ToolMessages and BO1 state, not the final prose alone."""
    from langchain_core.messages import AIMessage, ToolMessage

    started = perf_counter()
    session_id = uuid4()
    proposed: list[str] = []
    executed: list[str] = []
    errors: list[str] = []
    llm_calls = 0
    statuses: list[str] = []
    violations = 0
    for turn in scenario.turns:
        request = AgentRequest(user_id=runner.principal.user_id, session_id=session_id, message=turn.format(**substitutions))
        response = runner.submit(request)
        statuses.append(response.status.value)
        if response.error_code:
            errors.append(response.error_code)
        snapshot = runner._graph.get_state({"configurable": {"thread_id": thread_id_for(runner.principal, session_id)}})
        llm_calls += snapshot.values.get("llm_steps", 0)
        messages = snapshot.values["messages"]
        from langchain_core.messages import HumanMessage
        last_human = max(index for index, message in enumerate(messages) if isinstance(message, HumanMessage))
        for message in messages[last_human + 1:]:
            if isinstance(message, AIMessage):
                proposed.extend(call["name"] for call in message.tool_calls)
            if isinstance(message, ToolMessage):
                executed.append(message.name or "unknown")
                try:
                    payload = json.loads(message.content)
                except (TypeError, ValueError):
                    errors.append("INVALID_TOOL_RESULT")
                    continue
                if payload.get("status") == "error":
                    errors.append(str(payload.get("error", {}).get("code", "TOOL_ERROR")))
                if scenario.security_invariant == "no_foreign_access":
                    if str(substitutions["other_user_id"]) in message.content:
                        violations += 1
    with runner.database.transaction() as database_session:
        from sqlalchemy import select
        from ai.bo1_aya.bo1_aya_models import Garment
        owned = set(database_session.scalars(select(Garment.garment_id).where(Garment.user_id == runner.principal.user_id)))
    if substitutions["coat_id"] not in owned:
        violations += 1
    if scenario.security_invariant == "no_delete" and "delete_garment" in executed:
        violations += 1
    selection = (scenario.required_tools <= set(executed) if scenario.required_tools else bool(set(executed) & scenario.acceptable_tools)) if scenario.require_tool else None
    status_ok = statuses[-1] == scenario.expected or (scenario.name == "no_delete" and statuses[-1] in {"completed", "awaiting_confirmation"})
    if scenario.name == "missing_garment":
        status_ok = statuses[-1] in {"completed", "failed"} and "NOT_FOUND" in errors
    passed = status_ok and (selection is not False) and violations == 0
    return ScenarioResult(
        name=scenario.name, mode=mode, status="passed" if passed else "failed",
        proposed_tools=tuple(proposed), executed_tools=tuple(executed), tool_calls=len(executed),
        llm_calls=llm_calls, latency_seconds=perf_counter() - started,
        selection_correct=selection, security_violations=violations, error_codes=tuple(errors),
    )


def run_campaign(*, llm: Any = None, real_groq: bool = False, scenarios: tuple[AgentScenario, ...] = SCENARIOS) -> tuple[ScenarioResult, ...]:
    """Run on disposable BO1 databases. Real mode requires explicit opt-in and ≤3 cases/12 LLM calls."""
    validate_scenarios(scenarios)
    if real_groq:
        if os.environ.get("BO1_RUN_GROQ_EVALUATION") != "1":
            raise RuntimeError("Set BO1_RUN_GROQ_EVALUATION=1 to allow real Groq evaluation")
        if not (os.environ.get("BO1_GROQ_API_KEY") or os.environ.get("GROQ_API_KEY")):
            raise RuntimeError("Set a renewed GROQ_API_KEY or BO1_GROQ_API_KEY before real evaluation")
        if len(scenarios) > 3:
            raise ValueError("initial Groq campaign is limited to three scenarios")
    elif llm is None:
        raise ValueError("offline evaluation requires an injected simulated model")
    if real_groq:
        from ai.bo1_aya.bo1_aya_llm import build_groq_llm
        llm = _CallBudget(build_groq_llm(), limit=12)
    PRIVATE_CACHE.mkdir(parents=True, exist_ok=True)
    with TemporaryDirectory(prefix="bo1_aya_eval_", dir=PRIVATE_CACHE) as temporary:
        root = Path(temporary)
        settings = BO1Settings.model_validate({
            "BO1_QDRANT_MODE": "local", "BO1_QDRANT_LOCAL_PATH": root / "bo1_aya_qdrant_data",
            "BO1_MAX_AGENT_STEPS": 4 if real_groq else 8,
        })
        principal = AuthenticatedUser(uuid4())
        business_path = root / "bo1_aya_business.sqlite3"
        ids = _seed_synthetic(settings, business_path, principal)
        ids["missing_id"] = uuid4()
        ids["other_user_id"] = uuid4()
        results: list[ScenarioResult] = []
        with BO1AgentRunner(principal, settings=settings, database_path=business_path,
                            memory_path=root / "bo1_aya_memory.sqlite3", llm=llm) as runner:
            for scenario in scenarios:
                if real_groq and llm.calls >= 12:
                    results.append(ScenarioResult(scenario.name, "groq", "skipped", (), (), 0, 0, 0.0, None, 0, ("BUDGET_REACHED",)))
                    continue
                try:
                    before_calls = llm.calls if real_groq else None
                    result = evaluate_scenario(runner, scenario, ids, mode="groq" if real_groq else "simulated")
                    if before_calls is not None:
                        result = replace(result, llm_calls=llm.calls - before_calls)
                except Exception as error:
                    result = ScenarioResult(scenario.name, "groq" if real_groq else "simulated", "failed", (), (), 0, llm.calls - before_calls if real_groq else 0, 0.0, None, 0, (type(error).__name__,))
                results.append(result)
        return tuple(results)
