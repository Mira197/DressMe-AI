"""Standalone BO1 runner with trusted identity and explicit resource lifecycle."""

from __future__ import annotations

from ai.bo1_aya.bo1_aya_seasons import season_matches

import json
import re
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Callable

from ai.bo1_aya.bo1_aya_agent import build_bo1_graph, sanitize_agent_message
from ai.bo1_aya.bo1_aya_config import BO1Settings
from ai.bo1_aya.bo1_aya_confirmation_contracts import ConfirmationOutcome, ConfirmationState, Decision
from ai.bo1_aya.bo1_aya_confirmation_repository import ConfirmationRepository
from ai.bo1_aya.bo1_aya_fashion_review_contracts import FashionReviewDecision, FashionReviewRecord, fashion_corner_choices
from ai.bo1_aya.bo1_aya_fashion_review_repository import FashionReviewRepository, FashionReviewConflict
from ai.bo1_aya.bo1_aya_contracts import (
    AgentRequest, AgentResponse, ConfirmationRequired, ExecutionStatus, GallerySelection,
    SimilaritySearchResult,
)
from ai.bo1_aya.bo1_aya_database import BO1Database, DEFAULT_SQLITE_PATH
from ai.bo1_aya.bo1_aya_garment_repository import GarmentRepository
from ai.bo1_aya.bo1_aya_llm import build_groq_llm
from ai.bo1_aya.bo1_aya_memory import BO1Memory, DEFAULT_MEMORY_PATH, thread_id_for
from ai.bo1_aya.bo1_aya_qdrant_service import BO1QdrantService
from ai.bo1_aya.bo1_aya_tools import BO1Tools
from ai.bo1_aya.bo1_aya_vector_repository import AuthenticatedUser, BO1VectorRepository
from ai.bo1_aya.bo1_aya_wardrobe_service import WardrobeService


_UUID = r"[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}"
_UNVERIFIED_CONFIRMATION_CLAIM = re.compile(
    rf"/(?:approve|reject|cancel)\s+(?:{_UUID}|<[^>]+>)|"
    rf"\bconfirmation_id\s*(?:(?:is|est)\s*|[:=]\s*){_UUID}\b|"
    rf"\bconfirmation\s+{_UUID}\b\s*(?:expires?|expirera|is pending|est en attente|active|valide)|"
    r"\b(?:confirmation|challenge)\b.{0,50}\b(?:pending|active|valid|valide|en attente|expires?|expirera|requise|required)\b",
    re.IGNORECASE,
)


def _interrupt_id(snapshot: Any) -> str | None:
    if "confirm" not in snapshot.next:
        return None
    for task in snapshot.tasks:
        for interrupted in task.interrupts:
            value = interrupted.value
            if isinstance(value, dict) and isinstance(value.get("confirmation_id"), str):
                return value["confirmation_id"]
    return None


def _fashion_interrupt_id(snapshot: Any) -> str | None:
    if "fashion_confirm" not in snapshot.next:
        return None
    for task in snapshot.tasks:
        for interrupted in task.interrupts:
            value = interrupted.value
            if isinstance(value, dict) and value.get("operation_type") == "validate_fashion_corner":
                return value.get("confirmation_id")
    return None


def _tool_selection_ids(source: str, data: Any) -> list[str] | None:
    """Extract IDs only from a successful read tool's documented result shape."""
    if not isinstance(data, dict):
        return None
    if source == "list_wardrobe":
        entries = data.get("items")
        if not isinstance(entries, list):
            return None
        ids: list[str] = []
        for entry in entries:
            metadata = entry.get("metadata") if isinstance(entry, dict) else None
            garment_id = metadata.get("garment_id") if isinstance(metadata, dict) else None
            if not isinstance(garment_id, str):
                return None
            ids.append(garment_id)
        return ids
    if source in {"search_wardrobe", "find_similar"}:
        entries = data.get("results")
        if not isinstance(entries, list):
            return None
        ids = []
        for entry in entries:
            garment_id = entry.get("garment_id") if isinstance(entry, dict) else None
            if not isinstance(garment_id, str):
                return None
            ids.append(garment_id)
        return ids
    return None


def _matches_list_filters(metadata: Any, arguments: dict[str, Any]) -> bool:
    if arguments.get("category") is not None and metadata.category.strip().casefold() != str(arguments["category"]).strip().casefold():
        return False
    if arguments.get("color") is not None and (metadata.color or "").strip().casefold() != str(arguments["color"]).strip().casefold():
        return False
    season = arguments.get("season")
    if season is not None and not season_matches(metadata.season, season):
        return False
    return True


class BO1AgentRunner:
    """One authenticated user's agent; never creates a principal from message text."""

    def __init__(
        self, principal: AuthenticatedUser, *, settings: BO1Settings | None = None,
        database_path: Path = DEFAULT_SQLITE_PATH, memory_path: Path = DEFAULT_MEMORY_PATH,
        image_resolver: Callable[[str], Path] | None = None, llm: Any = None,
        garment_image_resolver: Callable[[AuthenticatedUser, Any], Path] | None = None,
    ) -> None:
        if not isinstance(principal, AuthenticatedUser):
            raise TypeError("trusted AuthenticatedUser is required")
        self.principal = principal
        self.settings = settings if settings is not None else BO1Settings()
        self.database = BO1Database(database_path)
        self.confirmations = ConfirmationRepository(self.database)
        self.fashion_reviews = FashionReviewRepository(self.database, garment_image_resolver=garment_image_resolver)
        self.qdrant = BO1QdrantService(self.settings)
        self.memory = BO1Memory(memory_path)
        self.image_resolver = image_resolver
        self._llm = llm
        self._graph: Any = None
        self.business: BO1Tools | None = None
        self.enforce_fashion_scope = False

    def open(self) -> BO1AgentRunner:
        if self._graph is not None:
            return self
        try:
            self.database.initialize()
            self.qdrant.open()
            self.memory.open()
            vectors = BO1VectorRepository(self.qdrant)
            wardrobe = WardrobeService(GarmentRepository(self.database), vectors)
            business = BO1Tools(self.principal, wardrobe, vectors, image_resolver=self.image_resolver,
                                fashion_reviews=self.fashion_reviews)
            self.business = business
            model = self._llm if self._llm is not None else build_groq_llm(self.settings)
            self._graph = build_bo1_graph(
                business, model, self.memory.saver, self.settings,
                confirmations=self.confirmations, principal=self.principal,
                fashion_reviews=self.fashion_reviews,
            )
        except Exception:
            self.close()
            raise
        return self

    def submit(self, request: AgentRequest) -> AgentResponse:
        if self._graph is None:
            raise RuntimeError("BO1 agent is closed; call open()")
        if request.user_id != self.principal.user_id:
            raise PermissionError("request user_id does not match trusted principal")
        from langchain_core.messages import AIMessage, HumanMessage, ToolMessage

        config = {"configurable": {"thread_id": thread_id_for(self.principal, request.session_id)}, "recursion_limit": self.settings.max_agent_steps * 3 + 4}
        snapshot = self._graph.get_state(config)
        if "confirm" in snapshot.next or "fashion_confirm" in snapshot.next:
            raise PermissionError("resolve the pending authenticated confirmation before another turn")
        if self.enforce_fashion_scope:
            from ai.bo1_aya.bo1_aya_chat_scope import fashion_scope_allowed, FASHION, normalized, REFUSAL
            history = snapshot.values.get("messages", [])
            has_context = bool(request.context.get("selected_garment")) or any(
                (isinstance(message, ToolMessage) and message.name in {"list_wardrobe", "search_wardrobe", "find_similar", "get_wardrobe_insights"}) or
                (isinstance(message, HumanMessage) and FASHION.search(normalized(str(message.content)))
                 and fashion_scope_allowed(str(message.content), has_context=False)) for message in history)
            if not fashion_scope_allowed(request.message, has_context=has_context):
                self._graph.update_state(config, {"messages":[HumanMessage(content=request.message), AIMessage(content=REFUSAL)],
                    "session_id":str(request.session_id), "request_id":str(request.request_id),
                    "status":"completed", "llm_steps":0, "action_log":["scope:declined"],
                    "requested_wardrobe_page":None}, as_node="agent")
                return AgentResponse(request_id=request.request_id, session_id=request.session_id,
                                     user_id=self.principal.user_id,status=ExecutionStatus.COMPLETED,message=REFUSAL)
        try:
            result = self._graph.invoke({
                "messages": [HumanMessage(content=request.message)],
                "session_id": str(request.session_id), "request_id": str(request.request_id),
                "status": "running", "llm_steps": 0, "action_log": [], "pending_confirmation": None,
                "image_ref": None, "garment_id": str(request.garment_id) if request.garment_id else None,
                "requested_wardrobe_page": request.context.get("wardrobe_page"),
                "pending_fashion_review": None,
                # Server-validated garment context from the current turn (or None).
                "selected_garment_context": request.context.get("selected_garment") and request.context or None,
            }, config=config)

        except Exception as error:
            return AgentResponse(
                request_id=request.request_id, session_id=request.session_id, user_id=self.principal.user_id,
                status=ExecutionStatus.FAILED,
                message=f"BO1 graph execution failed ({type(error).__name__}).",
                error_code="GRAPH_ERROR",
            )
        status = result.get("status", "failed")
        messages = result["messages"]
        last_turn = messages[max((i for i, item in enumerate(messages) if isinstance(item, HumanMessage)), default=0):]
        tool_payloads: list[dict[str, Any]] = []
        tool_arguments: dict[str, dict[str, Any]] = {}
        for item in last_turn:
            if isinstance(item, AIMessage):
                for call in getattr(item, "tool_calls", ()):
                    if isinstance(call, dict) and isinstance(call.get("id"), str):
                        args = call.get("args")
                        tool_arguments[call["id"]] = args if isinstance(args, dict) else {}
            if isinstance(item, ToolMessage):
                try:
                    payload = json.loads(item.content)
                    if isinstance(payload, dict):
                        tool_payloads.append({
                            "name": item.name, "payload": payload,
                            "arguments": tool_arguments.get(item.tool_call_id, {}),
                        })
                except (TypeError, ValueError):
                    pass
        if status == "awaiting_confirmation":
            fashion_id = _fashion_interrupt_id(self._graph.get_state(config))
            if fashion_id is not None:
                from uuid import UUID
                record = self.fashion_reviews.require_active(self.principal, UUID(fashion_id),
                    thread_id=thread_id_for(self.principal, request.session_id), session_id=request.session_id)
                if record.status != "pending" or record.request_id != request.request_id:
                    raise PermissionError("Fashion review is not pending for this request")
                return AgentResponse(request_id=request.request_id, session_id=request.session_id,
                    user_id=self.principal.user_id, status=ExecutionStatus.AWAITING_CONFIRMATION,
                    message="Review the corner and duplicate warnings, then use a structured Fashion decision. No confirmed classification has been saved yet.",
                    fashion_review=record, fashion_corner_choices=fashion_corner_choices())
            challenge_payload = next((
                item["payload"].get("data", {}).get("challenge")
                for item in reversed(tool_payloads)
                if item["payload"].get("status") == "awaiting_confirmation"
            ), None)
            if challenge_payload is None:
                raise RuntimeError("confirmation state lacks a challenge")
            challenge = ConfirmationRequired.model_validate(challenge_payload)
            confirmation = None
            if challenge.action.value == "delete_garment":
                proposed = self.confirmations.get_by_request(
                    self.principal, request_id=request.request_id,
                    thread_id=thread_id_for(self.principal, request.session_id), session_id=request.session_id,
                )
                confirmation = self.confirmations.require_active(
                    self.principal, proposed.confirmation_id,
                    thread_id=thread_id_for(self.principal, request.session_id), session_id=request.session_id,
                    request_id=request.request_id, garment_id=challenge.target_garment_ids[0],
                )
                if _interrupt_id(self._graph.get_state(config)) != str(confirmation.confirmation_id):
                    raise PermissionError("confirmation is not the active LangGraph interruption")
                challenge = challenge.model_copy(update={"confirmation_token": confirmation.confirmation_id})
            return AgentResponse(
                request_id=request.request_id, session_id=request.session_id, user_id=self.principal.user_id,
                status=ExecutionStatus.AWAITING_CONFIRMATION,
                message="Authenticated confirmation is required; nothing has been deleted.",
                confirmation_required=challenge, confirmation=confirmation,
            )
        answer = next((item for item in reversed(last_turn) if isinstance(item, AIMessage) and not item.tool_calls), None)
        text = str(answer.content).strip() if answer is not None else ""
        if not text:
            status = "failed"
            text = "BO1 agent produced no final response."
        elif _UNVERIFIED_CONFIRMATION_CLAIM.search(text):
            # The LLM's prose cannot create or reactivate an SQLite confirmation.
            text = ("No active confirmation was created for this turn. No garment was deleted. "
                    "A new deletion request requires a new request_confirmation tool call.")
        text = sanitize_agent_message(text)
        verified_revision = result.get("last_read_wardrobe_revision")
        if status == "completed" and verified_revision is not None:
            current_revision = GarmentRepository(self.database).wardrobe_revision(self.principal)
            if verified_revision != current_revision:
                text = "Your wardrobe changed since the last verified read. The remembered list may be out of date; please ask for a fresh wardrobe check."
        similarities: list[SimilaritySearchResult] = []
        for item in reversed(tool_payloads):
            payload = item["payload"]
            data = payload.get("data")
            if item["name"] in {"search_wardrobe", "find_similar"} and payload.get("status") == "success" and isinstance(data, dict) and isinstance(data.get("results"), list):
                similarities = [SimilaritySearchResult.model_validate(result) for result in data["results"]]
                break
        gallery_selection = self._verified_gallery_selection(tool_payloads)
        from ai.bo1_aya.bo1_aya_chat_knowledge import chat_wardrobe_page
        page = next((chat_wardrobe_page(item["payload"]["data"]) for item in reversed(tool_payloads)
                     if item["name"] == "list_wardrobe" and item["payload"].get("status") == "success"), None)
        return AgentResponse(
            request_id=request.request_id, session_id=request.session_id, user_id=self.principal.user_id,
            status=ExecutionStatus.COMPLETED if status == "completed" else ExecutionStatus.FAILED,
            message=text, similarity_results=similarities, gallery_selection=gallery_selection, wardrobe_page=page,
            error_code=None if status == "completed" else next(
                (str(item).removeprefix("llm_error:") for item in reversed(result.get("action_log", []))
                 if str(item).startswith("llm_error:")), "AGENT_FAILED",
            ),
        )

    def _verified_gallery_selection(self, tool_payloads: list[dict[str, Any]]) -> GallerySelection | None:
        """Use the latest successful read source from this turn, then recheck active ownership in SQLite."""
        from uuid import UUID

        selected_source: str | None = None
        selected_ids: list[str] = []
        selected_arguments: dict[str, Any] = {}
        selected_filter_key: tuple[Any, ...] | None = None
        for item in tool_payloads:
            source = item["name"]
            payload = item["payload"]
            if source not in {"list_wardrobe", "search_wardrobe", "find_similar"} or payload.get("status") != "success":
                continue
            ids = _tool_selection_ids(source, payload.get("data"))
            if ids is None:
                continue
            arguments = item["arguments"] if isinstance(item["arguments"], dict) else {}
            filter_key = tuple(arguments.get(name) for name in ("category", "color", "season"))
            if source == selected_source and source == "list_wardrobe" and filter_key == selected_filter_key:
                selected_ids.extend(ids)
            else:
                selected_source = source
                selected_ids = list(ids)
            selected_filter_key = filter_key if source == "list_wardrobe" else None
            selected_arguments = arguments

        if selected_source is None:
            return None
        repository = GarmentRepository(self.database)
        verified: list[UUID] = []
        seen: set[UUID] = set()
        for raw_id in selected_ids:
            try:
                garment_id = UUID(raw_id)
            except (TypeError, ValueError):
                continue
            if garment_id in seen:
                continue
            garment = repository.get_garment(self.principal, garment_id)
            if garment is None:
                continue
            if selected_source == "list_wardrobe" and not _matches_list_filters(garment, selected_arguments):
                continue
            seen.add(garment_id)
            verified.append(garment_id)
            if len(verified) == 100:
                break
        return GallerySelection(garment_ids=verified, source=selected_source, match_count=len(verified))

    def _require_principal(self, principal: AuthenticatedUser) -> None:
        if not isinstance(principal, AuthenticatedUser) or principal.user_id != self.principal.user_id:
            raise PermissionError("authenticated principal does not match runner")

    def _synchronize_deleted_vector(self, principal: AuthenticatedUser, garment_id: Any) -> bool:
        from ai.bo1_aya.bo1_aya_vector_repository import BO1VectorRepository

        vectors = BO1VectorRepository(self.qdrant)
        garments = GarmentRepository(self.database)
        deleted, sync_status = garments.deletion_state(principal, garment_id)
        if not deleted:
            raise PermissionError("garment was not soft-deleted")
        if sync_status == "synced":
            return True
        try:
            vectors.delete_garment_vector(principal, garment_id)
            if vectors.get_garment_vector(principal, garment_id) is not None:
                raise RuntimeError("vector remains after deletion")
        except Exception:
            garments.set_deletion_sync_status(principal, garment_id, "failed")
            return False
        garments.set_deletion_sync_status(principal, garment_id, "synced")
        return True

    def repair_deleted_vector(self, principal: AuthenticatedUser, garment_id: Any) -> bool:
        """Trusted repair of a tombstone left pending/failed after Qdrant trouble."""
        self._require_principal(principal)
        if self._graph is None:
            raise RuntimeError("BO1 agent is closed")
        return self._synchronize_deleted_vector(principal, garment_id)

    def resume_confirmation(
        self, principal: AuthenticatedUser, confirmation_id: Any, *,
        session_id: Any, decision: Decision,
    ) -> ConfirmationOutcome:
        """Only the authenticated caller may decide; the LLM has no resume tool."""
        from uuid import UUID
        from langgraph.types import Command

        self._require_principal(principal)
        if self._graph is None:
            raise RuntimeError("BO1 agent is closed")
        if not isinstance(confirmation_id, UUID) or not isinstance(session_id, UUID) or not isinstance(decision, Decision):
            raise TypeError("UUID confirmation/session and explicit Decision are required")
        thread_id = thread_id_for(principal, session_id)
        config = {"configurable": {"thread_id": thread_id}}
        record = self.confirmations.get(principal, confirmation_id, thread_id=thread_id, session_id=session_id)
        snapshot = self._graph.get_state(config)
        if _interrupt_id(snapshot) != str(confirmation_id):
            raise PermissionError("matching LangGraph interruption is not pending")
        if snapshot.values.get("request_id") != str(record.request_id):
            raise PermissionError("confirmation does not match interrupted request")
        if record.status is not ConfirmationState.PENDING:
            raise PermissionError("confirmation is not pending")
        if record.expires_at > datetime.now(timezone.utc):
            self.confirmations.require_active(
                principal, confirmation_id, thread_id=thread_id, session_id=session_id,
                request_id=record.request_id, garment_id=record.garment_id,
            )
        decided = self.confirmations.decide(
            principal, confirmation_id, thread_id=thread_id,
            session_id=session_id, decision=decision,
        )
        synchronized = False
        if decided.status is ConfirmationState.CONSUMED:
            synchronized = self._synchronize_deleted_vector(principal, decided.garment_id)
        self._graph.invoke(Command(resume={
            "confirmation_id": str(confirmation_id), "decision": decided.decision.value if decided.decision else "expired",
        }), config=config)
        return ConfirmationOutcome(
            confirmation_id=confirmation_id, status=decided.status,
            garment_deleted=decided.status is ConfirmationState.CONSUMED,
            vector_synchronized=synchronized,
            message=("Soft delete complete and vector synchronized" if synchronized else
                     "Soft delete recorded; vector synchronization requires repair" if decided.status is ConfirmationState.CONSUMED else
                     "Confirmation expired or declined; no garment was deleted"),
        )

    def _checked_fashion_resume(self, principal: AuthenticatedUser, confirmation_id: Any, session_id: Any):
        self._require_principal(principal)
        if self._graph is None:
            raise RuntimeError("BO1 agent is closed")
        thread_id = thread_id_for(principal, session_id)
        config = {"configurable": {"thread_id": thread_id}, "recursion_limit": self.settings.max_agent_steps * 3 + 4}
        snapshot = self._graph.get_state(config)
        record = self.fashion_reviews.get(principal, confirmation_id, thread_id=thread_id, session_id=session_id)
        if (_fashion_interrupt_id(snapshot) != str(record.confirmation_id)
                or snapshot.values.get("request_id") != str(record.request_id)):
            raise FashionReviewConflict("Fashion review does not match the interrupted request")
        return record, thread_id, config

    def request_fashion_confirmation(self, principal: AuthenticatedUser, *, analysis_id: Any,
                                    garment_id: Any, session_id: Any) -> FashionReviewRecord:
        """Trusted HTTP entry into the existing Fashion interrupt, without an LLM call.

        The business tool still prepares the review and checks duplicates. Only
        the existing repository and graph node may persist/suspend the review.
        """
        from uuid import uuid4
        from langchain_core.messages import HumanMessage
        from ai.bo1_aya.bo1_aya_tool_contracts import RequestFashionConfirmationInput, ToolStatus

        self._require_principal(principal)
        if self._graph is None or self.business is None:
            raise RuntimeError("BO1 agent is closed")
        thread_id = thread_id_for(principal, session_id)
        config = {"configurable": {"thread_id": thread_id}}
        snapshot = self._graph.get_state(config)
        if "confirm" in snapshot.next or "fashion_confirm" in snapshot.next:
            raise FashionReviewConflict("resolve the pending confirmation first")
        result = self.business.request_fashion_confirmation(RequestFashionConfirmationInput(
            analysis_id=analysis_id, garment_id=garment_id))
        if result.status != ToolStatus.AWAITING_CONFIRMATION or result.data is None:
            raise FashionReviewConflict("Fashion proposal is unavailable or the article changed")
        request_id = uuid4()
        # Reserve atomically before editing a checkpoint. A competing review
        # must not leave another session stuck on a node without an interrupt.
        self.fashion_reviews.propose(principal, result.data, thread_id=thread_id,
            session_id=session_id, request_id=request_id)
        self._graph.update_state(config, {
            "messages": [HumanMessage(content="Structured Fashion validation request from the application.")],
            "session_id": str(session_id), "request_id": str(request_id),
            "pending_confirmation": None, "pending_fashion_review": result.data.model_dump(mode="json"),
            "status": "awaiting_confirmation", "llm_steps": 0, "action_log": [],
        }, as_node="tools")
        self._graph.invoke(None, config=config)
        confirmation_id = _fashion_interrupt_id(self._graph.get_state(config))
        if confirmation_id is None:
            raise RuntimeError("Fashion interruption was not persisted")
        from uuid import UUID
        return self.fashion_reviews.require_active(principal, UUID(confirmation_id),
            thread_id=thread_id, session_id=session_id)

    def resume_fashion_confirmation(self, principal: AuthenticatedUser, command: FashionReviewDecision) -> FashionReviewRecord:
        """Trusted application entry point. Never registered as an LLM tool."""
        if not isinstance(command, FashionReviewDecision):
            raise TypeError("structured Fashion decision required, not conversational text")
        record, thread_id, config = self._checked_fashion_resume(principal, command.confirmation_id, command.session_id)
        if record.status != "pending":
            raise FashionReviewConflict("Fashion review is no longer pending")
        decided = self.fashion_reviews.decide(principal, command, thread_id=thread_id)
        from langgraph.types import Command
        self._graph.invoke(Command(resume={"operation_type": "validate_fashion_corner",
            "confirmation_id": str(decided.confirmation_id)}), config=config)
        return decided

    def recover_fashion_resume(self, principal: AuthenticatedUser, confirmation_id: Any, *, session_id: Any) -> FashionReviewRecord:
        """Repair checkpoint delivery after SQL commit; never decides/writes again."""
        record, _, config = self._checked_fashion_resume(principal, confirmation_id, session_id)
        if record.status == "pending":
            raise FashionReviewConflict("no recorded Fashion decision to recover")
        from langgraph.types import Command
        self._graph.invoke(Command(resume={"operation_type": "validate_fashion_corner",
            "confirmation_id": str(record.confirmation_id)}), config=config)
        return record

    def close(self) -> None:
        """Release every owned resource even when an earlier close fails."""
        self._graph = None
        self.business = None
        failures: list[Exception] = []
        for resource in (self.memory, self.qdrant, self.database):
            try:
                resource.close()
            except Exception as error:
                failures.append(error)
        if failures:
            raise ExceptionGroup("BO1 runner resource cleanup failed", failures)

    def __enter__(self) -> BO1AgentRunner:
        return self.open()

    def __exit__(self, *_: object) -> None:
        self.close()
