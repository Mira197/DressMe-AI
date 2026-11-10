"""Qdrant retrieval LangChain tool for BO3."""

from langchain_core.tools import tool
from qdrant_client.http.exceptions import ResponseHandlingException, UnexpectedResponse

from ai.agents.color_agent.qdrant_repository import search_by_profile


@tool
def retrieve_similar_color_profiles_tool(profile: dict, top_k: int = 5) -> dict:
    """Retrieve similar profiles from the dedicated BO3 Qdrant collection."""
    try:
        results = search_by_profile(profile, limit=top_k)
        profiles = []
        for result in results:
            payload = result.payload or {}
            profiles.append({
                "score": float(result.score),
                "skin_tone": payload.get("skin_tone"),
                "undertone": payload.get("undertone"),
                "hair_color": payload.get("hair_color"),
                "eye_color": payload.get("eye_color"),
                "recommended_colors": payload.get("recommended_colors", []),
            })
        return {"count": len(profiles), "profiles": profiles}
    except (OSError, RuntimeError, ValueError, ResponseHandlingException, UnexpectedResponse) as error:
        return {"count": 0, "profiles": [], "warning": str(error)}
