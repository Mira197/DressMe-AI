"""Personal Color Analysis Agent for user images."""

from typing import Any

import numpy as np
from PIL import Image

from ai.agents.color_agent.bo3_graph import BO3_GRAPH


class PersonalColorAnalysisAgent:
    """Orchestrate local image analysis and BO3 profile retrieval."""

    def analyze_image(
        self, image: Image.Image | np.ndarray, style_preference: str | None = None,
        image_bytes: bytes | None = None,
    ) -> dict[str, Any]:
        result = BO3_GRAPH.invoke(
            {
                "image": image,
                "image_bytes": image_bytes,
                "style_preference": style_preference or "general",
                "warnings": [],
                "tool_trace": [],
                "tool_rounds": 0,
            }
        )
        if result.get("requires_recapture"):
            return {
                "status": "recapture_required",
                "message": result["recapture_response"]["message"],
                "capture_quality": result["capture_quality"],
                "warnings": result.get("warnings", []),
                "tool_trace": result.get("tool_trace", []),
                "agent": result.get("agent", {"llm_used": False, "tools_used": []}),
            }
        profile = result["profile"]
        colors = result["extracted_colors"]
        detection = result["face_detection"]
        skin = colors["skin_average"]
        hair = colors["hair"]
        eyes = colors["eyes_average"]
        undertone = {
            "confidence": profile.get("undertone_confidence", 0.0),
            "undertone": profile["undertone"],
        }
        return {
            "profile": profile,
            "palette": result["palette"],
            "hair_recommendations": result.get("hair_recommendations", {}),
            "hair_tryon": result.get("hair_tryon", []),
            "similar_profiles": result.get("similar_profiles", []),
            "reasoning": result.get("llm_reasoning"),
            "warnings": result.get("warnings", []),
            "capture_quality": result.get("capture_quality", {}),
            "agent": result.get("agent", {
                "llm_used": False,
                "tools_used": [],
                "model": None,
            }),
            "tool_trace": result.get("tool_trace", []),
            "analysis": {
                "undertone_confidence": undertone["confidence"],
                "skin": skin,
                "hair": hair,
                "eyes": eyes,
                "face_bbox": detection["bbox"],
            },
        }

    def find_similar_profiles(self, row: dict[str, Any], limit: int = 5):
        from ai.agents.color_agent.qdrant_repository import search_by_profile

        return search_by_profile(row, limit=limit)

    @staticmethod
    def _serialize_result(result: Any) -> dict[str, Any]:
        payload = result.payload or {}
        return {
            "score": float(result.score),
            "dataset_id": payload.get("dataset_id"),
            "skin_tone": payload.get("skin_tone"),
            "undertone": payload.get("undertone"),
            "hair_color": payload.get("hair_color"),
            "eye_color": payload.get("eye_color"),
            "recommended_colors": payload.get("recommended_colors", []),
        }

    def analyze_dataset_profile(self, row: dict[str, Any]) -> dict[str, Any]:
        """Preserve the existing dataset-profile API."""
        from ai.agents.color_agent.image_profile_encoder import encode_image_profile
        from ai.agents.color_agent.profile_encoder import encode_profile

        return {
            "image_vector": encode_image_profile(row["image_original"]),
            "profile_vector": encode_profile(row),
            "row": row,
        }

    def recommend_palette(self, row: dict[str, Any], limit: int = 5) -> list[str]:
        """Preserve the existing simple palette API."""
        from ai.agents.color_agent.palette_recommender import recommend_palette

        results = self.find_similar_profiles(row, limit=limit)
        return recommend_palette(results)["recommended_colors"]
