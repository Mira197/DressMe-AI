"""LangChain tools exposed by the BO3 personal color agent."""

from ai.agents.color_agent.tools.bo3_color_extraction_tool import extract_personal_colors_tool
from ai.agents.color_agent.tools.bo3_capture_quality_tool import assess_capture_quality_tool
from ai.agents.color_agent.tools.bo3_embedding_tool import (
    encode_color_profile_tool,
    encode_image_tool,
)
from ai.agents.color_agent.tools.bo3_face_detection_tool import detect_face_tool
from ai.agents.color_agent.tools.bo3_face_parsing_tool import segment_face_tool
from ai.agents.color_agent.tools.bo3_landmarks_tool import detect_landmarks_tool
from ai.agents.color_agent.tools.bo3_palette_tool import build_palette_tool
from ai.agents.color_agent.tools.bo3_qdrant_tool import retrieve_similar_color_profiles_tool
from ai.agents.color_agent.tools.bo3_hair_recommendation_tool import recommend_hair_colors_tool

BO3_TOOLS = [
    assess_capture_quality_tool,
    detect_face_tool,
    detect_landmarks_tool,
    segment_face_tool,
    extract_personal_colors_tool,
    encode_color_profile_tool,
    encode_image_tool,
    retrieve_similar_color_profiles_tool,
    build_palette_tool,
    recommend_hair_colors_tool,
]

__all__ = ["BO3_TOOLS"]
