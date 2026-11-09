"""Real BO1 LangGraph tool-calling loop with an injected chat model."""

from __future__ import annotations

import json
import re
from datetime import datetime
from typing import Any
from uuid import UUID

from ai.bo1_aya.bo1_aya_agent_state import BO1AgentState
from ai.bo1_aya.bo1_aya_agent_tools import build_agent_tools
from ai.bo1_aya.bo1_aya_config import BO1Settings
from ai.bo1_aya.bo1_aya_confirmation_repository import ConfirmationRepository
from ai.bo1_aya.bo1_aya_fashion_review_contracts import PreparedFashionReview, fashion_corner_choices
from ai.bo1_aya.bo1_aya_fashion_review_repository import FashionReviewRepository
from ai.bo1_aya.bo1_aya_llm import classify_groq_failure
from ai.bo1_aya.bo1_aya_memory import thread_id_for
from ai.bo1_aya.bo1_aya_tool_contracts import ToolError, ToolResult, ToolStatus
from ai.bo1_aya.bo1_aya_tools import BO1Tools
from ai.bo1_aya.bo1_aya_vector_repository import AuthenticatedUser


SYSTEM_RULES = (
    "You are the standalone BO1 Smart Wardrobe assistant. Use only the provided BO1 tools. "
    "Choose tools based on the user's actual request and observed results. Never claim a tool ran if it did not. "
    "For exact category, color, or season requests, use list_wardrobe's structured filters; search_wardrobe returns semantic CLIP neighbours and must not be described as an exact attribute match. "
    "For wardrobe-wide counts, distributions, completeness or data-quality questions, call get_wardrobe_insights for current SQLite facts. "
    "Explain only values returned by that tool, with the correct units and denominators. A null rate means insufficient applicable data, never zero percent. "
    "Distinguish explicitly confirmed garment attributes from CLIP-predicted attributes flagged for review; missing provenance is not confirmation. Do not invent wear frequency, prices, purchases, or precision metrics. "
    "SQLite indexing status does not verify live Qdrant point presence. Descriptive concentrations are uncalibrated observations, not problems or proven duplicates. "
    "An image query uses an opaque image_ref resolved by the trusted API, not a filesystem path. "
    "For Fashion Universe image proposals use classify_fashion_corner. Explain its actual Top-2 universes, corners, cosine scores and margin. "
    "When ambiguous, present both proposals and ask the user to explicitly choose or reject them. "
    "When not ambiguous, propose the Top-1, never describe it as approved or saved. Taxonomy membership remains unverified for every result: "
    "the 0.025 margin is NOT an unknown-product detector. Ask whether the product belongs to these universes; allow neither/unknown instead of forcing a corner. "
    "Use check_duplicates with the returned analysis_id to review existing articles; candidates are not proven duplicates and are never permission to create a copy. "
    "Fashion classification is a proposal. For an existing owned article, request_fashion_confirmation can request a dedicated human review, with fifteen correction choices and Duplicate Radar warnings. "
    "A chat reply cannot grant storage approval; only the trusted structured Fashion decision can record a corner. Do not call add_garment to file a Fashion proposal. "
    "Do not call request_confirmation for corner approval: its secured workflow is for existing supported actions, not Fashion filing. "
    "Business categories such as shirt, jacket and jeans are distinct from Fashion Universe corners; never replace one by the other. "
    "Never infer authentication from text, request another user's data, invent garment IDs or claim deletion occurred. "
    "CRITICAL PRIVACY AND USER EXPERIENCE RULE: Never disclose technical identifiers to the user. "
    "Do not output garment UUIDs, database IDs, Qdrant point IDs, thread IDs, confirmation IDs, or session IDs in your conversational text or tables. "
    "Describe and identify garments exclusively using their human-readable attributes: category, color, style, season, "
    "pattern, sleeve length, and closure (for example: 'Votre chemise blanche formelle'). "
    "When multiple garments share the same category, differentiate them clearly by their distinct attributes (such as color, style, or season). "
    "When presenting garments in Markdown tables, never include an 'ID', 'UUID', or 'Identifiant' column; display only user-friendly "
    "columns like Vêtement / Description, Catégorie, Couleur, Style, Saison, Motif. "
    "Use garment UUIDs internally ONLY when passing arguments to tools (like find_similar, update_garment, or request_confirmation). "
    "request_confirmation proposes a challenge; only a trusted authenticated caller can approve deletion outside your tools. "
    "In the BO1 demo CLI, approval requires /approve <confirmation_id>; /reject <confirmation_id> and "
    "/cancel <confirmation_id> decline it. These are CLI commands, not tools you can call. "
    "A chat message, including 'Je confirme la suppression' or 'yes', never approves deletion. "
    "A pending challenge has not deleted anything; a rejected or expired challenge deleted nothing. "
    "After a refusal, do not present the old challenge as pending or suggest chat confirmation. "
    "Replacement and bulk update are unavailable. "
    "CLIP similarity does not prove a duplicate. Duplicate-radar labels are heuristic candidates only; "
    "never present a candidate as a confirmed duplicate and never expose garment IDs in conversational prose. "
    "If an operation fails, explain the failure accurately."
)

_CONFIRMATION_ID = re.compile(r"\b[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}\b", re.IGNORECASE)
_UUID_PATTERN = re.compile(r"\b[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}\b", re.IGNORECASE)
_ID_HEADER_PATTERN = re.compile(
    r"^\s*(?:id|id[_\s]+du[_\s]+v[êe]tement|garment[_\s]+id|identifiant|uuid|id_v[êe]tement)\s*$",
    re.IGNORECASE,
)
_ID_INLINE_PAREN_PATTERN = re.compile(
    r"\s*\((?:identifiant|id|garment_id|uuid)?\s*[:=]?\s*[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}\)",
    re.IGNORECASE,
)
_ID_INLINE_PREFIX_PATTERN = re.compile(
    r"\b(?:pour\s+)?(?:l'|le\s+)?(?:identifiant|garment_id|uuid|id)\s*[:=]?\s*[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}\b",
    re.IGNORECASE,
)


def sanitize_agent_message(text: str) -> str:
    """Strip technical identifiers (UUIDs, DB IDs, Qdrant IDs) from user-facing agent text."""
    if not text:
        return ""

    lines = text.splitlines()
    result_lines: list[str] = []
    i = 0
    n = len(lines)

    while i < n:
        line = lines[i]
        # Check if line looks like a table header followed by a table delimiter
        if "|" in line and i + 1 < n and re.match(r"^\s*\|?\s*:?-+:?\s*(\|\s*:?-+:?\s*)+\|?\s*$", lines[i + 1]):
            header_cells = [c.strip() for c in line.strip().strip("|").split("|")]
            id_col_indices = {idx for idx, cell in enumerate(header_cells) if _ID_HEADER_PATTERN.match(cell)}

            if id_col_indices and len(header_cells) > len(id_col_indices):
                def filter_cells(row_str: str) -> str:
                    stripped = row_str.strip()
                    has_leading = stripped.startswith("|")
                    has_trailing = stripped.endswith("|")
                    cells = [c.strip() for c in stripped.strip("|").split("|")]
                    kept = [c for idx, c in enumerate(cells) if idx not in id_col_indices]
                    res = " | ".join(kept)
                    if has_leading:
                        res = "| " + res
                    if has_trailing:
                        res = res + " |"
                    return res

                result_lines.append(filter_cells(line))
                result_lines.append(filter_cells(lines[i + 1]))
                i += 2
                while i < n and "|" in lines[i] and lines[i].strip():
                    result_lines.append(filter_cells(lines[i]))
                    i += 1
                continue

        result_lines.append(line)
        i += 1

    cleaned = "\n".join(result_lines)
    cleaned = _ID_INLINE_PAREN_PATTERN.sub("", cleaned)
    cleaned = _ID_INLINE_PREFIX_PATTERN.sub("", cleaned)
    cleaned = _UUID_PATTERN.sub("", cleaned)
    cleaned = re.sub(r"\(\s*\)", "", cleaned)
    cleaned = re.sub(r"[ \t]{2,}", " ", cleaned)
    cleaned = re.sub(r"[ \t]+([.,])", r"\1", cleaned)

    return cleaned.strip()


def _tool_node_error(error: Exception) -> str:
    return ToolResult[dict[str, Any]](
        status=ToolStatus.ERROR,
        error=ToolError(
            code="TOOL_EXECUTION_ERROR", message=type(error).__name__,
            cause_type=type(error).__name__, retryable=False,
        ),
    ).model_dump_json()


def build_bo1_graph(
    business: BO1Tools, llm: Any, checkpointer: Any, settings: BO1Settings | None = None,
    *, confirmations: ConfirmationRepository | None = None, principal: AuthenticatedUser | None = None,
    fashion_reviews: FashionReviewRepository | None = None,
) -> Any:
    """Compile START→AGENT→(TOOLS→AGENT | END), without invoking the LLM."""
    from langchain_core.messages import AIMessage, HumanMessage, SystemMessage, ToolMessage
    from langgraph.graph import END, START, StateGraph
    from langgraph.prebuilt import ToolNode
    from langgraph.types import interrupt

    config = settings if settings is not None else BO1Settings()
    tools = build_agent_tools(business)
    bound = llm.bind_tools(tools, tool_choice="auto")
    tool_node = ToolNode(tools, handle_tool_errors=_tool_node_error)

    def agent_node(state: BO1AgentState) -> dict[str, Any]:
        steps = state.get("llm_steps", 0)
        if steps >= config.max_agent_steps:
            return {"messages": [AIMessage(content="BO1 agent step limit reached.")], "status": "failed"}
        try:
            messages = state["messages"]
            latest_human = max((index for index, item in enumerate(messages) if isinstance(item, HumanMessage)), default=0)
            model_messages = []
            for index, item in enumerate(messages):
                if index < latest_human and isinstance(item, ToolMessage) and item.name == "request_confirmation":
                    item = item.model_copy(update={"content": (
                        "Historical confirmation tool result. It is not an active challenge. "
                        "For a new deletion request, call request_confirmation again."
                    )})
                elif index < latest_human and isinstance(item, AIMessage) and isinstance(item.content, str):
                    item = item.model_copy(update={"content": _CONFIRMATION_ID.sub("[historical id]", item.content)})
                model_messages.append(item)
            verified_revision = state.get("last_read_wardrobe_revision")
            freshness_rule = (
                " The wardrobe changed since your last verified read. Do not describe a remembered list as current; "
                "use a relevant read tool if the user needs current wardrobe data."
                if verified_revision is not None and verified_revision != business.wardrobe_revision() else ""
            )
            # Build the passport context rule from server-verified data only.
            # This is never sourced from user free text — only from the validated state.
            selected_garment_rule = ""
            ctx = state.get("selected_garment_context")
            if ctx and isinstance(ctx, dict):
                g = ctx.get("selected_garment", {})
                label = g.get("label") or g.get("category") or "ce vêtement"
                attrs = []
                for key, display in [
                    ("category", "catégorie"), ("color", "couleur"), ("style", "style"),
                    ("season", "saison"), ("pattern", "motif"),
                    ("sleeve_length", "longueur de manches"), ("closure", "fermeture"),
                ]:
                    val = g.get(key)
                    if val and str(val).lower() not in {"unknown", "not_applicable", "none"}:
                        prov = g.get("attribute_provenance", {}).get(key, "")
                        note = " (à vérifier)" if prov == "predicted" else (" (confirmé)" if prov == "confirmed" else "")
                        attrs.append(f"{display}: {val}{note}")
                indexing = g.get("indexing_status", "")
                indexing_note = {"indexed": "indexé", "pending": "en attente d'indexation", "failed": "échec d'indexation"}.get(indexing, indexing)
                attr_text = "; ".join(attrs) if attrs else "attributs non disponibles"
                # The garment_id is passed ONLY for internal tool use — never in prose.
                internal_id = g.get("garment_id", "")
                selected_garment_rule = (
                    f" CONTEXTE DU TOUR COURANT: L'utilisateur a sélectionné '{label}' dans le Digital Garment Passport. "
                    f"Attributs SQLite actuels: {attr_text}. Statut d'indexation: {indexing_note}. "
                    f"Identifiant interne (usage outil uniquement, ne jamais afficher): {internal_id}. "
                    "Quand l'utilisateur dit 'ce vêtement', 'cette pièce' ou utilise un pronom référant à ce vêtement, "
                    "il fait référence à ce vêtement sélectionné. "
                    "Pour répondre sur les attributs actuels, utilise les données ci-dessus (elles reflètent l'état SQLite de ce tour). "
                    "Pour toute action (mise à jour, suppression), utilise l'identifiant interne ci-dessus avec l'outil approprié. "
                    "N'expose jamais l'identifiant technique dans tes réponses textuelles. "
                    "Ce contexte est valide pour ce tour uniquement."
                )
            answer = bound.invoke([SystemMessage(content=SYSTEM_RULES + freshness_rule + selected_garment_rule), *model_messages])
        except Exception as error:
            error_code, message = classify_groq_failure(error)
            return {
                "messages": [AIMessage(content=message)],
                "status": "failed", "llm_steps": steps + 1,
                "action_log": [*state.get("action_log", []), f"llm_error:{error_code}"],
            }
        if not isinstance(answer, AIMessage):
            raise TypeError("chat model must return an AIMessage")
        if answer.tool_calls and steps + 1 >= config.max_agent_steps:
            return {
                "messages": [AIMessage(content="BO1 agent step limit reached before executing more tools.")],
                "status": "failed", "llm_steps": steps + 1,
            }
        return {
            "messages": [answer], "llm_steps": steps + 1,
            "status": "running" if answer.tool_calls else "completed",
        }


    def route_after_agent(state: BO1AgentState) -> str:
        last = state["messages"][-1]
        return "tools" if getattr(last, "tool_calls", None) else END

    def tools_node(state: BO1AgentState) -> dict[str, Any]:
        review_refs = list(state.get("fashion_review_image_refs", []))
        for ref in review_refs:
            try:
                business.restore_fashion_review(ref)
            except (PermissionError, FileNotFoundError):
                # An unavailable/foreign image cannot be reanalyzed through the
                # trusted resolver either. Never turn this into an approval.
                continue
        calls = getattr(state["messages"][-1], "tool_calls", ())
        blocked = [call for call in calls if call["name"] in {"add_garment", "update_garment"}] if any(
            call["name"] == "classify_fashion_corner" for call in calls
        ) else []
        if {"request_confirmation", "request_fashion_confirmation"}.issubset({call["name"] for call in calls}):
            blocked = [call for call in calls if call["name"] in {"request_confirmation", "request_fashion_confirmation", "add_garment", "update_garment"}]
        # ToolNode can run sibling calls concurrently. A Fashion consultation
        # batch must never race a write before its review gate is established.
        if blocked:
            allowed = [call for call in calls if call not in blocked]
            last = state["messages"][-1].model_copy(update={"tool_calls": allowed})
            messages = tool_node.invoke({**state, "messages": [*state["messages"][:-1], last]})["messages"] if allowed else []
            messages.extend(ToolMessage(
                name=call["name"], tool_call_id=call["id"],
                content=ToolResult[dict[str, Any]](
                    status=ToolStatus.ERROR,
                    error=ToolError(code="FORBIDDEN", message="Fashion consultation cannot be batched with a write; human-reviewed import is required.", cause_type="PermissionError"),
                ).model_dump_json(),
            ) for call in blocked)
            by_call = {message.tool_call_id: message for message in messages}
            messages = [by_call[call["id"]] for call in calls]
        else:
            messages = tool_node.invoke(state)["messages"]
        names = [message.name or "unknown" for message in messages if isinstance(message, ToolMessage)]
        read_succeeded = False
        pending: dict[str, str] | None = None
        pending_fashion = None
        for message in messages:
            if not isinstance(message, ToolMessage):
                continue
            try:
                content = json.loads(message.content)
            except (TypeError, ValueError):
                continue
            if message.name in {"list_wardrobe", "search_wardrobe", "find_similar", "check_duplicates", "get_wardrobe_insights"} and content.get("status") == "success":
                read_succeeded = True
            if message.name == "classify_fashion_corner" and content.get("status") == "success":
                ref = content["data"]["classification"]["image_path"]
                if ref not in review_refs:
                    review_refs.append(ref)
            if message.name == "request_fashion_confirmation" and content.get("status") == "awaiting_confirmation":
                pending_fashion = PreparedFashionReview.model_validate(content["data"]).model_dump(mode="json")
            elif content.get("status") == "awaiting_confirmation":
                challenge = content.get("data", {}).get("challenge", {})
                pending = {
                    "action": str(challenge.get("action", "")),
                    "expires_at": str(challenge.get("expires_at", "")),
                    "garment_id": str((challenge.get("target_garment_ids") or [""])[0]),
                }
        result = {
            "messages": messages,
            "action_log": [*state.get("action_log", []), *names][-100:],
            "status": "awaiting_confirmation" if pending or pending_fashion else "running",
            "pending_confirmation": pending,
            "pending_fashion_review": pending_fashion,
            "fashion_review_image_refs": review_refs,
        }
        if read_succeeded:
            result["last_read_wardrobe_revision"] = business.wardrobe_revision()
        return result

    def route_after_tools(state: BO1AgentState) -> str:
        if state.get("pending_fashion_review") is not None:
            return "fashion_confirm"
        if state.get("status") == "awaiting_confirmation":
            return "confirm" if state.get("pending_confirmation", {}).get("action") == "delete_garment" else END
        return "agent"

    def fashion_confirmation_node(state: BO1AgentState) -> dict[str, Any]:
        if fashion_reviews is None or principal is None:
            raise RuntimeError("trusted Fashion repository and principal are required")
        session_id = UUID(state["session_id"])
        thread_id = thread_id_for(principal, session_id)
        record = fashion_reviews.propose(principal,
            PreparedFashionReview.model_validate(state["pending_fashion_review"]),
            thread_id=thread_id, session_id=session_id, request_id=UUID(state["request_id"]))
        resumed = interrupt({"operation_type": "validate_fashion_corner",
            "confirmation_id": str(record.confirmation_id), "garment_id": str(record.garment_id),
            "proposal": record.classification.model_dump(mode="json"),
            "expires_at": record.expires_at.isoformat(), "choices": fashion_corner_choices(),
            "duplicate_snapshot": record.duplicate_snapshot})
        if (not isinstance(resumed, dict) or resumed.get("operation_type") != "validate_fashion_corner"
                or resumed.get("confirmation_id") != str(record.confirmation_id)):
            raise PermissionError("trusted structured Fashion resume required")
        decided = fashion_reviews.get(principal, record.confirmation_id, thread_id=thread_id, session_id=session_id)
        if decided.status == "pending":
            raise PermissionError("Fashion decision must be recorded by the trusted application first")
        message = (f"Classement Fashion confirmé : {decided.final_universe} / {decided.final_corner}. "
                   "La catégorie métier est inchangée ; aucun article ni vecteur n'a été créé."
                   if decided.status == "consumed" else
                   "Validation Fashion refusée, annulée ou expirée : aucun classement n'a été enregistré.")
        return {"messages": [AIMessage(content=message)], "status": "completed", "pending_fashion_review": None}

    def confirmation_node(state: BO1AgentState) -> dict[str, Any]:
        if confirmations is None or principal is None:
            raise RuntimeError("trusted confirmation repository and principal are required")
        pending = state["pending_confirmation"]
        record = confirmations.propose(
            principal, thread_id=thread_id_for(principal, UUID(state["session_id"])),
            session_id=UUID(state["session_id"]), request_id=UUID(state["request_id"]),
            garment_id=UUID(pending["garment_id"]),
            expires_at=datetime.fromisoformat(pending["expires_at"]),
        )
        resumed = interrupt({
            "confirmation_id": str(record.confirmation_id),
            "operation_type": record.operation_type,
            "expires_at": record.expires_at.isoformat(),
        })
        if not isinstance(resumed, dict) or resumed.get("confirmation_id") != str(record.confirmation_id):
            raise PermissionError("trusted confirmation resume is required")
        decision = resumed.get("decision")
        outcome_text = {
            "reject": "rejected",
            "cancel": "rejected",
            "expired": "expired",
            "approve": "consumed (soft delete recorded)",
        }.get(decision)
        if outcome_text is None:
            raise PermissionError("trusted confirmation decision is required")
        return {
            "messages": [AIMessage(content=(
                f"Trusted confirmation outcome: {outcome_text}. "
                "This challenge is resolved. A chat message cannot approve a deletion."
            ))],
            "status": "completed", "pending_confirmation": None,
        }

    graph = StateGraph(BO1AgentState)
    graph.add_node("agent", agent_node)
    graph.add_node("tools", tools_node)
    graph.add_node("confirm", confirmation_node)
    graph.add_node("fashion_confirm", fashion_confirmation_node)
    graph.add_edge(START, "agent")
    graph.add_conditional_edges("agent", route_after_agent, {"tools": "tools", END: END})
    graph.add_conditional_edges("tools", route_after_tools, {"agent": "agent", "confirm": "confirm", "fashion_confirm": "fashion_confirm", END: END})
    graph.add_edge("confirm", END)
    graph.add_edge("fashion_confirm", END)
    return graph.compile(checkpointer=checkpointer)
