"""Compiled LangGraph workflow for BO3."""

from langgraph.graph import END, START, StateGraph
from langgraph.prebuilt import ToolNode

from ai.agents.color_agent.bo3_nodes import (
    build_final_palette_node,
    build_profile_node,
    assess_capture_quality_node,
    detect_face_node,
    detect_landmarks_node,
    extract_colors_node,
    llm_reasoning_node,
    recommend_hair_colors_node,
    hair_tryon_node,
    retrieve_qdrant_node,
    segment_face_node,
    request_recapture_node,
)
from ai.agents.color_agent.bo3_state import ColorAnalysisState
from ai.agents.color_agent.tools import BO3_TOOLS


def _reasoning_route(state: ColorAnalysisState) -> str:
    messages = state.get("messages", [])
    last_message = messages[-1] if messages else None
    if (
        getattr(last_message, "tool_calls", None)
        and state.get("tool_rounds", 0) < 2
    ):
        return "tools"
    return "finalize"


def _quality_route(state: ColorAnalysisState) -> str:
    return "request_recapture" if state.get("requires_recapture") else "perception"


def _build_graph():
    graph = StateGraph(ColorAnalysisState)
    graph.add_node("assess_capture_quality", assess_capture_quality_node)
    graph.add_node("request_recapture", request_recapture_node)
    graph.add_node("detect_face", detect_face_node)
    graph.add_node("detect_landmarks", detect_landmarks_node)
    graph.add_node("segment_face", segment_face_node)
    graph.add_node("extract_colors", extract_colors_node)
    graph.add_node("build_profile", build_profile_node)
    graph.add_node("retrieve_qdrant", retrieve_qdrant_node)
    graph.add_node("recommend_hair_colors", recommend_hair_colors_node)
    graph.add_node("hair_tryon", hair_tryon_node)
    graph.add_node("llm_reasoning", llm_reasoning_node)
    graph.add_node("tools", ToolNode(BO3_TOOLS))
    graph.add_node("build_final_palette", build_final_palette_node)
    graph.add_edge(START, "assess_capture_quality")
    graph.add_conditional_edges(
        "assess_capture_quality",
        _quality_route,
        {"perception": "detect_face", "request_recapture": "request_recapture"},
    )
    graph.add_edge("request_recapture", END)
    graph.add_edge("detect_face", "detect_landmarks")
    graph.add_edge("detect_landmarks", "segment_face")
    graph.add_edge("segment_face", "extract_colors")
    graph.add_edge("extract_colors", "build_profile")
    graph.add_edge("build_profile", "retrieve_qdrant")
    graph.add_edge("retrieve_qdrant", "recommend_hair_colors")
    graph.add_edge("recommend_hair_colors", "hair_tryon")
    graph.add_edge("hair_tryon", "llm_reasoning")
    graph.add_conditional_edges(
        "llm_reasoning",
        _reasoning_route,
        {"tools": "tools", "finalize": "build_final_palette"},
    )
    graph.add_edge("tools", "llm_reasoning")
    graph.add_edge("build_final_palette", END)
    return graph.compile()


BO3_GRAPH = _build_graph()
