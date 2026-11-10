"""Typed state passed through the BO3 LangGraph workflow."""

from typing import Annotated, Any, TypedDict

from langgraph.graph.message import add_messages

from PIL import Image


class ColorAnalysisState(TypedDict, total=False):
    messages: Annotated[list[Any], add_messages]
    image: Image.Image
    image_bytes: bytes | None
    image_path: str
    capture_quality: dict[str, Any]
    requires_recapture: bool
    recapture_response: dict[str, Any]
    style_preference: str
    face_detection: dict[str, Any]
    landmarks: dict[str, Any]
    segmentation: dict[str, Any] | None
    extracted_colors: dict[str, Any]
    profile: dict[str, Any]
    profile_embedding: list[float]
    image_embedding: list[float]
    similar_profiles: list[dict[str, Any]]
    retrieved_colors: list[str]
    llm_reasoning: dict[str, Any]
    llm_colors: list[dict[str, Any]]
    palette: dict[str, Any]
    hair_recommendations: dict[str, Any]
    hair_tryon: list[dict[str, Any]]
    warnings: list[str]
    error: str | None
    errors: list[str]
    tool_trace: list[dict[str, Any]]
    tool_rounds: int
    agent: dict[str, Any]
