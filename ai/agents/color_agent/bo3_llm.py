"""Tool-calling LLM adapter for the BO3 agent."""

from __future__ import annotations

import json
import logging
import os
from typing import Any

from ai.agents.color_agent.bo3_llm_reasoner import LLMColorReasoning
from ai.agents.color_agent.tools import BO3_TOOLS

logger = logging.getLogger(__name__)

SYSTEM_PROMPT = """You are DressMe BO3 Personal Color Analysis Agent.
Computer vision is the source of truth for skin tone, undertone, hair color,
eye color, and contrast. Qdrant is the source of similar profiles.
Use tools when computation or retrieval is needed. Never invent visual facts.
Hair recommendations are supplied by the deterministic JSON-backed hair tool.
When producing hair-color advice, only use colors returned by
recommend_hair_colors_tool. Do not invent additional hair colors.
The BO3 personal color profile and hair recommendation tool outputs are the
source of truth. You may explain or rank returned recommendations, but must not
change the detected skin tone, undertone, hair color, eye color, or contrast.
Preserve hair recommendations exactly; never add, remove, or alter a color.
Reason only over structured tool results and return JSON with:
recommended_colors, explanation, reasoning_summary, confidence, warnings.
"""


def get_llm_with_tools():
    """Create the optional Groq model with all BO3 tools bound."""
    api_key = os.getenv("GROQ_API_KEY")
    if not api_key:
        return None
    try:
        from langchain_groq import ChatGroq

        llm = ChatGroq(
            model=os.getenv("BO3_LLM_MODEL", "llama-3.1-8b-instant"),
            temperature=0,
            api_key=api_key,
        )
        return llm.bind_tools(BO3_TOOLS)
    except (ImportError, OSError, RuntimeError, TypeError, ValueError) as error:
        logger.warning("[BO3][LLM] tool binding unavailable: %s", error)
        return None


def invoke_reasoning_agent(state: dict[str, Any]) -> Any | None:
    """Invoke the bound agent over structured perception and memory results."""
    llm = get_llm_with_tools()
    if llm is None:
        return None
    message = {
        "profile": state.get("profile", {}),
        "similar_profiles": state.get("similar_profiles", []),
        "candidate_colors": state.get("retrieved_colors", []),
        "style_preference": state.get("style_preference", "general"),
        "hair_recommendations": state.get("hair_recommendations", {}),
    }
    messages = state.get("messages", [])
    prompt_messages = [
        ("system", SYSTEM_PROMPT),
        (
            "human",
            json.dumps(message, ensure_ascii=True),
        ),
    ]
    if messages:
        prompt_messages.extend(messages)
    try:
        return llm.invoke(
            prompt_messages
        )
    except (OSError, RuntimeError, TypeError, ValueError) as error:
        logger.warning("[BO3][LLM] reasoning unavailable: %s", error)
        return None


def parse_reasoning_message(message: Any) -> dict[str, Any] | None:
    """Parse a JSON reasoning response without exposing raw model output."""
    content = getattr(message, "content", "")
    if not isinstance(content, str) or not content.strip():
        return None
    try:
        data = json.loads(content)
        return LLMColorReasoning.model_validate(data).model_dump()
    except (TypeError, ValueError, json.JSONDecodeError):
        return None
