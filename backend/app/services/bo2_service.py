"""BO2 Conversational Stylist — Service Layer.

Handles:
  - In-memory multi-turn session management with TTL eviction
  - LangGraph agent singleton lifecycle (compiled once, reused across requests)
  - Execution of agent turns in thread pool for non-blocking FastAPI async handlers
  - Extraction and parsing of structured tool recommendations from graph state
  - Graceful error handling for Groq, Qdrant, and invalid requests
"""

import asyncio
from dataclasses import dataclass, field
import json
import logging
import threading
import time
from typing import Any, Dict, List, Optional
import uuid

from fastapi import HTTPException, status
from langchain_core.messages import (
    AIMessage,
    BaseMessage,
    HumanMessage,
    ToolMessage,
)

from ai.stylist_bo2.agent_bo2 import _PRIMARY_MODEL, build_stylist_agent_bo2
from ai.stylist_bo2.retrieval_bo2 import (
    set_active_catalog_mode_bo2,
    get_active_catalog_mode_bo2,
    PROD_COLLECTION,
    PILOT_V2_COLLECTION,
    PILOT_V3_COLLECTION,
)
from backend.app.api.bo2.schemas import (
    ChatResponse,
    HealthResponse,
    OutfitItem,
    OutfitScoreDetails,
    RecommendationData,
    SessionInfoResponse,
)

logger = logging.getLogger("bo2_service")


# ---------------------------------------------------------------------------
# Session Data Structure
# ---------------------------------------------------------------------------

@dataclass
class ChatSession:
    """In-memory representation of an active BO2 chat conversation."""
    session_id: str
    messages: List[BaseMessage] = field(default_factory=list)
    created_at: float = field(default_factory=time.time)
    last_active_at: float = field(default_factory=time.time)
    turn_count: int = 0


# ---------------------------------------------------------------------------
# In-Memory Session Store
# ---------------------------------------------------------------------------

class SessionStore:
    """Thread-safe in-memory session manager with TTL-based eviction."""

    def __init__(self, ttl_seconds: float = 86400.0, max_sessions: int = 500):
        self._sessions: Dict[str, ChatSession] = {}
        self._lock = threading.Lock()
        self._ttl_seconds = ttl_seconds
        self._max_sessions = max_sessions

    def get_or_create(self, session_id: Optional[str] = None) -> ChatSession:
        """Retrieve an existing session or initialize a new one."""
        with self._lock:
            self._evict_expired_unlocked()

            if session_id and session_id in self._sessions:
                sess = self._sessions[session_id]
                sess.last_active_at = time.time()
                return sess

            # Generate or use provided session ID
            sid = session_id.strip() if session_id and session_id.strip() else f"bo2_{uuid.uuid4().hex[:12]}"
            sess = ChatSession(session_id=sid)
            self._sessions[sid] = sess
            return sess

    def get(self, session_id: str) -> Optional[ChatSession]:
        """Retrieve a session by ID without creating a new one."""
        with self._lock:
            sess = self._sessions.get(session_id)
            if sess:
                sess.last_active_at = time.time()
            return sess

    def delete(self, session_id: str) -> bool:
        """Remove a session from memory."""
        with self._lock:
            if session_id in self._sessions:
                del self._sessions[session_id]
                return True
            return False

    def clear(self) -> None:
        """Clear all active sessions (useful for test resets)."""
        with self._lock:
            self._sessions.clear()

    def count(self) -> int:
        """Return total active session count."""
        with self._lock:
            return len(self._sessions)

    def _evict_expired_unlocked(self) -> None:
        """Remove stale sessions older than TTL or trim oldest if over limit."""
        now = time.time()
        expired = [
            sid for sid, s in self._sessions.items()
            if (now - s.last_active_at) > self._ttl_seconds
        ]
        for sid in expired:
            del self._sessions[sid]

        if len(self._sessions) > self._max_sessions:
            # Evict oldest by last_active_at
            sorted_sids = sorted(
                self._sessions.keys(),
                key=lambda k: self._sessions[k].last_active_at
            )
            to_remove = sorted_sids[: len(self._sessions) - self._max_sessions]
            for sid in to_remove:
                del self._sessions[sid]


# Global session store instance
_session_store = SessionStore()


# ---------------------------------------------------------------------------
# Agent Singleton Lifecycle
# ---------------------------------------------------------------------------

_agent_instance = None
_agent_lock = threading.Lock()


def get_stylist_agent():
    """Return the compiled LangGraph stylist agent singleton.

    Ensures the agent is compiled once and reused across all requests,
    preventing repeated graph compilation and redundant initialization.
    """
    global _agent_instance
    if _agent_instance is None:
        with _agent_lock:
            if _agent_instance is None:
                logger.info("Initializing BO2 LangGraph stylist agent singleton...")
                _agent_instance = build_stylist_agent_bo2()
                logger.info("BO2 LangGraph stylist agent singleton initialized.")
    return _agent_instance


# ---------------------------------------------------------------------------
# Recommendation Extraction Helper
# ---------------------------------------------------------------------------

def _extract_recommendation_data(new_messages: List[BaseMessage]) -> Optional[RecommendationData]:
    """Inspect new messages in the trajectory to extract structured tool recommendations."""
    recommendation_data: Optional[RecommendationData] = None

    for msg in new_messages:
        # Check ToolMessage return content
        is_tool_msg = isinstance(msg, ToolMessage) or getattr(msg, "type", "") == "tool"
        if not is_tool_msg:
            continue

        tool_content = getattr(msg, "content", "")
        if not isinstance(tool_content, str) or not tool_content.strip():
            continue

        try:
            parsed = json.loads(tool_content)
        except (json.JSONDecodeError, TypeError):
            continue

        if not isinstance(parsed, dict):
            continue

        # Check for recommend_outfits_bo2_tool output
        if "top_3_outfits" in parsed:
            occasion = parsed.get("occasion")
            cat_mode = parsed.get("catalog_mode")
            raw_outfits = parsed.get("top_3_outfits", [])
            outfit_items: List[OutfitItem] = []

            for ro in raw_outfits:
                try:
                    scores_raw = ro.get("scores") or {}
                    scores_obj = OutfitScoreDetails(
                        visual_harmony=scores_raw.get("visual_harmony"),
                        color_harmony=scores_raw.get("color_harmony"),
                        occasion_suitability=scores_raw.get("occasion_suitability"),
                        profile_alignment=scores_raw.get("profile_alignment"),
                        season_suitability=scores_raw.get("season_suitability"),
                        final_score=scores_raw.get("final_score"),
                    )
                    outfit_item = OutfitItem(
                        rank=ro.get("rank", len(outfit_items) + 1),
                        outfit_id=str(ro.get("outfit_id", "")),
                        title=str(ro.get("title", "")),
                        occasion=str(ro.get("occasion", occasion or "")),
                        style_match_percent=int(ro.get("style_match_percent", 0)),
                        scores=scores_obj,
                        garments=ro.get("garments", []),
                        explanation=ro.get("explanation"),
                        style_chips=ro.get("style_chips", []),
                    )
                    outfit_items.append(outfit_item)
                except Exception as parse_err:
                    logger.warning(f"Failed to parse individual outfit: {parse_err}")

            if outfit_items:
                recommendation_data = RecommendationData(
                    occasion=occasion,
                    catalog_mode=cat_mode,
                    top_3_outfits=outfit_items,
                )

        # Check for search_garments_bo2_tool output
        elif "results" in parsed and recommendation_data is None:
            recommendation_data = RecommendationData(
                catalog_mode=parsed.get("catalog_mode"),
                garments=parsed.get("results", []),
            )
        elif "garments" in parsed and recommendation_data is None:
            recommendation_data = RecommendationData(
                catalog_mode=parsed.get("catalog_mode"),
                garments=parsed.get("garments", []),
            )

    return recommendation_data


# ---------------------------------------------------------------------------
# Core Service Logic
# ---------------------------------------------------------------------------

async def process_chat(
    message: str,
    session_id: Optional[str] = None,
    catalog_mode: Optional[str] = "production",
) -> ChatResponse:
    """Execute a single conversational turn through the BO2 LangGraph agent.

    Args:
        message: The user's input text (validated non-empty).
        session_id: Optional conversation session identifier.
        catalog_mode: Optional catalog retrieval mode ('production', 'pilot_v2', 'hybrid').

    Returns:
        ChatResponse containing the assistant's response, session ID,
        tools invoked, and structured recommendation data if available.

    Raises:
        HTTPException: With appropriate status codes for client or upstream errors.
    """
    clean_msg = message.strip()
    if not clean_msg:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Message cannot be empty."
        )

    # Set thread-safe context for downstream tool retrieval
    cat_mode = (catalog_mode or "production").strip().lower()
    set_active_catalog_mode_bo2(cat_mode)

    # Retrieve or initialize session
    session = _session_store.get_or_create(session_id)
    new_user_message = HumanMessage(content=clean_msg)
    input_history = list(session.messages) + [new_user_message]

    # Retrieve agent singleton
    try:
        agent = get_stylist_agent()
    except Exception as e:
        logger.error(f"Failed to initialize BO2 stylist agent: {e}", exc_info=True)
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Failed to initialize stylist agent on backend."
        )

    # Execute graph turn in thread pool to avoid blocking async event loop
    try:
        state = {"messages": input_history}
        result = await asyncio.to_thread(agent.invoke, state)
    except Exception as e:
        err_msg = str(e).lower()
        logger.error(f"Error during agent invocation: {e}", exc_info=True)

        if (
            "rate_limit" in err_msg
            or "429" in err_msg
            or "413" in err_msg
            or "tokens per minute" in err_msg
            or "request too large" in err_msg
            or "tpm" in err_msg
        ):
            logger.warning(f"Groq token or rate limit encountered: {e}")
            raise HTTPException(
                status_code=status.HTTP_429_TOO_MANY_REQUESTS,
                detail=(
                    "Groq token rate limit reached (7,000 input tokens/minute limit on free tier). "
                    "Please wait a few moments before sending your next request."
                )
            )
        elif "authentication" in err_msg or "api_key" in err_msg or "401" in err_msg:
            raise HTTPException(
                status_code=status.HTTP_502_BAD_GATEWAY,
                detail="AI service authentication error. Please verify backend configuration."
            )
        elif "qdrant" in err_msg or "connection" in err_msg or "timeout" in err_msg:
            raise HTTPException(
                status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
                detail="Wardrobe database connection error. Please try again shortly."
            )
        else:
            raise HTTPException(
                status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
                detail="An unexpected error occurred while generating recommendations."
            )

    # Process results from trajectory
    updated_messages: List[BaseMessage] = list(result.get("messages", []))
    new_messages = updated_messages[len(session.messages):]

    # Collect tool calls invoked during this turn
    tools_called: List[str] = []
    for msg in new_messages:
        if isinstance(msg, AIMessage) and msg.tool_calls:
            for tc in msg.tool_calls:
                t_name = tc.get("name") if isinstance(tc, dict) else getattr(tc, "name", str(tc))
                if t_name not in tools_called:
                    tools_called.append(t_name)

    # Extract structured recommendation data if tools were invoked
    recommendations = _extract_recommendation_data(new_messages)

    # Find final conversational response from stylist
    final_response_text = ""
    for msg in reversed(updated_messages):
        if isinstance(msg, AIMessage) and not msg.tool_calls:
            final_response_text = msg.content if isinstance(msg.content, str) else str(msg.content)
            break

    if not final_response_text:
        final_response_text = "Here are your personalized outfit recommendations based on your style preferences."

    # Update session state
    session.messages = updated_messages
    session.turn_count += 1
    session.last_active_at = time.time()

    return ChatResponse(
        response=final_response_text,
        session_id=session.session_id,
        catalog_mode=cat_mode,
        tools_called=tools_called,
        recommendations=recommendations,
        turn_count=session.turn_count,
    )


def get_session_info(session_id: str) -> SessionInfoResponse:
    """Retrieve metadata about an active session."""
    session = _session_store.get(session_id)
    if not session:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Session '{session_id}' not found."
        )
    return SessionInfoResponse(
        session_id=session.session_id,
        turn_count=session.turn_count,
        message_count=len(session.messages),
        created_at=session.created_at,
        last_active_at=session.last_active_at,
    )


def delete_session(session_id: str) -> Dict[str, Any]:
    """Delete an active session from memory."""
    deleted = _session_store.delete(session_id)
    if not deleted:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Session '{session_id}' not found."
        )
    return {"status": "deleted", "session_id": session_id}


def get_health_status() -> HealthResponse:
    """Check health and readiness of the BO2 service."""
    from ai.rag.qdrant_client import qdrant_client
    agent_ready = _agent_instance is not None
    collections_info = {}
    for col in [PROD_COLLECTION, PILOT_V2_COLLECTION, PILOT_V3_COLLECTION]:
        try:
            info = qdrant_client.get_collection(col)
            collections_info[col] = {
                "status": "ready",
                "points_count": info.points_count,
            }
        except Exception as e:
            collections_info[col] = {
                "status": "unavailable",
                "error": str(e),
            }

    return HealthResponse(
        status="ok",
        service="bo2_conversational_stylist",
        agent_ready=agent_ready,
        model=_PRIMARY_MODEL,
        catalog_modes=["production", "pilot_v2", "pilot_v3", "hybrid"],
        collections=collections_info,
    )
