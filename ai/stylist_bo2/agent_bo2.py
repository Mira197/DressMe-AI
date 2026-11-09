"""BO2 — Personalized AI Stylist Agent using LangGraph + Groq.

Architecture:
  - LangGraph StateGraph with two nodes: `llm_node` and `tools_node`
  - Groq LLM (qwen/qwen3.8-27b) with bind_tools() for real tool calling
  - ToolNode executes whichever tool the LLM decides to call
  - Conditional routing: LLM -> tools -> LLM (loop) or LLM -> END
  - Conversation state supports multi-turn follow-ups

Tools available to the agent:
  1. get_user_profile_bo2       — fetch user style preferences
  2. recommend_outfits_bo2_tool — get Top-3 outfit recommendations
  3. search_garments_bo2_tool   — search wardrobe by description

The LLM decides WHEN and WHETHER to call a tool based on user intent.
It must never invent garment names, colors, or scores.
"""

import logging
import os
from pathlib import Path
from typing import Annotated, List, Sequence

from dotenv import dotenv_values
from langchain_core.messages import (
    AIMessage,
    BaseMessage,
    HumanMessage,
    SystemMessage,
    ToolMessage,
)
from langchain_groq import ChatGroq
from langgraph.graph import END, StateGraph
from langgraph.graph.message import add_messages
from langgraph.prebuilt import ToolNode
from typing_extensions import TypedDict

from ai.stylist_bo2.tools_bo2 import BO2_TOOLS

# Load BO2-specific env vars from .env.bo2 only.
# GROQ_API_KEY is intentionally NOT in the shared .env because pydantic Settings
# (backend/app/core/config.py) uses extra="forbid" and would reject unknown keys.
_BO2_ENV_FILE = Path(__file__).parent.parent.parent / ".env.bo2"
_bo2_env = dotenv_values(_BO2_ENV_FILE) if _BO2_ENV_FILE.is_file() else {}

logger = logging.getLogger("agent_bo2")

# ---------------------------------------------------------------------------
# LLM Initialization — Groq with tool calling
# ---------------------------------------------------------------------------

# Primary model: openai/gpt-oss-120b (tool-calling capable via Groq OpenAI-compat API)
# Fallback: openai/gpt-oss-20b
_PRIMARY_MODEL = "openai/gpt-oss-120b"
_FALLBACK_MODEL = "openai/gpt-oss-20b"

# Read key from BO2 env file first, then fall back to os.environ (e.g. CI/CD)
_GROQ_API_KEY = _bo2_env.get("GROQ_API_KEY") or os.getenv("GROQ_API_KEY")
if not _GROQ_API_KEY:
    raise EnvironmentError(
        "GROQ_API_KEY is not set. Please add it to .env.bo2 in the project root:\n"
        "  GROQ_API_KEY=gsk_your_key_here\n"
        "  (Keep it out of shared .env to avoid pydantic Settings conflicts.)"
    )


def _build_llm(model_name: str) -> ChatGroq:
    """Build a ChatGroq instance with the specified model."""
    return ChatGroq(
        model=model_name,
        temperature=0.3,
        groq_api_key=_GROQ_API_KEY,
        max_tokens=2048,
    )


def _create_llm_with_tools() -> ChatGroq:
    """Try primary model, fall back to alternative if unavailable."""
    try:
        llm = _build_llm(_PRIMARY_MODEL)
        llm_with_tools = llm.bind_tools(BO2_TOOLS)
        logger.info(f"Using LLM model: {_PRIMARY_MODEL}")
        return llm_with_tools
    except Exception as e:
        logger.warning(f"Primary model {_PRIMARY_MODEL} unavailable: {e}. Falling back to {_FALLBACK_MODEL}.")
        llm = _build_llm(_FALLBACK_MODEL)
        return llm.bind_tools(BO2_TOOLS)


# ---------------------------------------------------------------------------
# Agent State
# ---------------------------------------------------------------------------

class StylistStateBO2(TypedDict):
    """Conversation state for the BO2 stylist agent."""
    messages: Annotated[Sequence[BaseMessage], add_messages]


# ---------------------------------------------------------------------------
# System Prompt
# ---------------------------------------------------------------------------

SYSTEM_PROMPT = SystemMessage(content="""You are DressMe's AI Stylist — Nour's personal fashion stylist and trusted style advisor.

CRITICAL INSTRUCTIONS:
- Deliver concise, warm, natural, and fashion-focused styling advice (keep total response under 110 words).
- NEVER output markdown tables, pipe characters (|), ASCII table borders, or markdown header tags (#, ##, ###).
- Do NOT repeat full garment lists, garment tables, ranking breakdowns, or internal scoring metrics (no visual_harmony, profile_alignment, occasion_suitability, or percentage scores). All 3 outfits and style-match scores are already displayed interactively in the "AI Stylist Picks" tab on the left.
- Garment Grounding: When highlighting your favorite look, refer to its actual recommended pieces from the tool (always mention the actual top/sweater/blouse, paired with the bottom and footwear). Never invent, omit, or substitute garments.
- Use clean prose paragraphs and checkmark bullets (✓).

Response Structure for Outfit Recommendations:
1. Introduction: Briefly introduce the Top-3 looks and mention they are ready to explore in the "AI Stylist Picks" tab.
   Example: "I've curated three evening dinner looks for you! You can explore all three in the \"AI Stylist Picks\" tab."
2. Favorite Pick: Highlight your top recommendation by its actual title, noting how its specific top, bottom, and footwear coordinate together.
3. Why it works for you: Provide 2 to 3 concise checkmark points (using ✓) connecting the look to Nour's palette, occasion, and Style DNA.
   Example:
   Why it works for you:
   ✓ The colors align with your soft-neutral palette.
   ✓ The overall look is polished and comfortable for an evening dinner.
   ✓ It matches your chic, minimal, and polished aesthetic.
4. Styling tip: Provide one practical, customer-friendly styling or accessory tip.
   Example: "Styling tip: Add a delicate necklace or a small clutch to complete the look."
5. Follow-up: Ask one relevant question to invite refinement or explore alternative aesthetics.
   Example: "Would you like a more glamorous vibe or another color option?"

General Questions:
- For general fashion advice, wardrobe questions, or greetings, respond warmly and conversationally without invoking recommendation tools.

Wardrobe Catalog:
- All recommendations draw exclusively from the curated Pilot V3 collection (1,000 items).

Tone: Warm, chic, personal, knowledgeable, and concise.""")


# ---------------------------------------------------------------------------
# Message History Optimization (Token-Preserving Context Management)
# ---------------------------------------------------------------------------

def prepare_messages_for_llm(raw_messages: Sequence[BaseMessage]) -> List[BaseMessage]:
    """Optimize message sequence sent to Groq without losing conversational context.

    1. Identifies completed prior turns vs the active turn.
    2. For ToolMessages from COMPLETED prior turns (messages appearing before the latest
       HumanMessage), replaces large JSON payloads with concise stubs.
       This satisfies Groq's requirement for matching tool_call_id pairs while eliminating
       redundant tokens from earlier turns. The assistant's corresponding response already
       retains the natural-language memory of what was recommended.
    3. For ToolMessages in the ACTIVE turn (after the latest HumanMessage), retains 100%
       full fidelity so the LLM has all outfit details, garments, and scores.
    4. Applies a generous sliding window (last 12 dialogue turns) to ensure conversations
       never exceed Groq's 7,000 input tokens per minute limit.
    """
    if not raw_messages:
        return []

    # Find the index of the last HumanMessage (marks start of active turn)
    last_human_idx = -1
    for i, msg in enumerate(raw_messages):
        if isinstance(msg, HumanMessage):
            last_human_idx = i

    prepared: List[BaseMessage] = []
    for i, msg in enumerate(raw_messages):
        is_tool = isinstance(msg, ToolMessage) or getattr(msg, "type", "") == "tool"
        if is_tool and (last_human_idx > 0 and i < last_human_idx):
            tool_name = getattr(msg, "name", "") or "tool"
            compact_stub = f'{{"status":"completed","tool":"{tool_name}"}}'
            compact_msg = ToolMessage(
                tool_call_id=getattr(msg, "tool_call_id", ""),
                name=tool_name,
                content=compact_stub,
            )
            prepared.append(compact_msg)
        else:
            prepared.append(msg)

    # Safety window: if history exceeds 16 messages, trim oldest turns at HumanMessage boundary
    if len(prepared) > 16:
        cutoff = len(prepared) - 12
        for k in range(cutoff, len(prepared)):
            if isinstance(prepared[k], HumanMessage):
                prepared = list(prepared[:2]) + list(prepared[k:])
                break

    return prepared


# ---------------------------------------------------------------------------
# Graph Nodes
# ---------------------------------------------------------------------------

def llm_node(state: StylistStateBO2, llm_with_tools) -> dict:
    """LLM node: process messages and optionally decide to call tools."""
    prepared = prepare_messages_for_llm(state["messages"])
    messages = [SYSTEM_PROMPT] + prepared
    response = llm_with_tools.invoke(messages)
    return {"messages": [response]}


def should_continue(state: StylistStateBO2) -> str:
    """Conditional routing: if the last AI message has tool calls, go to tools; otherwise END."""
    last_message = state["messages"][-1]
    if isinstance(last_message, AIMessage) and last_message.tool_calls:
        return "tools"
    return END



# ---------------------------------------------------------------------------
# Build LangGraph Agent
# ---------------------------------------------------------------------------

def build_stylist_agent_bo2():
    """Build and compile the BO2 LangGraph stylist agent.

    Returns:
        Compiled LangGraph application ready for .invoke() or .stream() calls.
    """
    llm_with_tools = _create_llm_with_tools()
    tool_node = ToolNode(BO2_TOOLS)

    graph = StateGraph(StylistStateBO2)

    # Add nodes
    graph.add_node("llm_node", lambda state: llm_node(state, llm_with_tools))
    graph.add_node("tools_node", tool_node)

    # Entry point
    graph.set_entry_point("llm_node")

    # Conditional routing from LLM: call tools or end
    graph.add_conditional_edges(
        "llm_node",
        should_continue,
        {
            "tools": "tools_node",
            END: END,
        },
    )

    # After tools always return to LLM for synthesis
    graph.add_edge("tools_node", "llm_node")

    return graph.compile()


# ---------------------------------------------------------------------------
# Public interface: single-turn and streaming helpers
# ---------------------------------------------------------------------------

def chat_bo2(agent, conversation_history: list, user_message: str) -> tuple[str, list, list]:
    """Send a user message to the agent and return the response.

    Args:
        agent: Compiled LangGraph agent from build_stylist_agent_bo2().
        conversation_history: List of BaseMessage objects (conversation so far).
        user_message: The user's latest message string.

    Returns:
        Tuple of (response_text, updated_history, tools_called)
        where tools_called is a list of tool names that were invoked.
    """
    new_message = HumanMessage(content=user_message)
    state = {"messages": conversation_history + [new_message]}

    result = agent.invoke(state)

    updated_history = list(result["messages"])
    tools_called = []

    # Collect tool names from intermediate AI messages that had tool_calls
    for msg in updated_history:
        if isinstance(msg, AIMessage) and msg.tool_calls:
            for tc in msg.tool_calls:
                tool_name = tc.get("name") if isinstance(tc, dict) else getattr(tc, "name", str(tc))
                tools_called.append(tool_name)

    # Final response is last AIMessage without tool_calls
    final_response = ""
    for msg in reversed(updated_history):
        if isinstance(msg, AIMessage) and not msg.tool_calls:
            final_response = msg.content
            break

    return final_response, updated_history, tools_called
