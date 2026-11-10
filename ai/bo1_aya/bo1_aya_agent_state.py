"""Minimal, serializable BO1 LangGraph conversation state."""

from __future__ import annotations

from typing import Annotated, Any, NotRequired, TypedDict

from langchain_core.messages import AnyMessage
from langgraph.graph.message import add_messages


class BO1AgentState(TypedDict):
    messages: Annotated[list[AnyMessage], add_messages]
    session_id: str
    request_id: str
    status: str
    image_ref: NotRequired[str | None]
    garment_id: NotRequired[str | None]
    pending_confirmation: NotRequired[dict[str, str] | None]
    action_log: NotRequired[list[str]]
    llm_steps: NotRequired[int]
    requested_wardrobe_page: NotRequired[dict[str, Any] | None]
    last_read_wardrobe_revision: NotRequired[str | None]
    # Opaque refs awaiting reviewed import, never approval tokens or categories.
    fashion_review_image_refs: NotRequired[list[str]]
    pending_fashion_review: NotRequired[dict[str, Any] | None]
    # Validated server-side garment context for the current turn.
    # None when no garment is selected or when validation failed.
    # The garment_id inside is the verified SQLite primary key — not user input.
    selected_garment_context: NotRequired[dict[str, Any] | None]
