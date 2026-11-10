"""LangGraph nodes for the BO3 personal color workflow."""

from __future__ import annotations

import logging
import os
from typing import Any
from qdrant_client.http.exceptions import ResponseHandlingException, UnexpectedResponse

from ai.agents.color_agent.bo3_llm_reasoner import reason_about_palette
from ai.agents.color_agent.capture_quality import assess_capture_quality
from ai.agents.color_agent.color_classifier import (
    classify_contrast,
    classify_eye_color,
    classify_hair_color,
    classify_skin_tone,
)
from ai.agents.color_agent.color_extractor import describe_regions
from ai.agents.color_agent.face_detector import detect_face
from ai.agents.color_agent.face_landmarker import detect_landmarks
from ai.agents.color_agent.face_parser import parse_face
from ai.agents.color_agent.facial_regions import extract_facial_regions
from ai.agents.color_agent.palette_recommender import recommend_palette
from ai.agents.color_agent.profile_builder import build_profile
from ai.agents.color_agent.qdrant_repository import search_by_profile
from ai.agents.color_agent.undertone_analyzer import analyze_undertone
from backend.app.services.color_resolver import resolve_color_sync

logger = logging.getLogger(__name__)


def _warning(state: dict[str, Any], message: str) -> list[str]:
    return [*state.get("warnings", []), message]


def _warnings(state: dict[str, Any], messages: list[str]) -> list[str]:
    return [*state.get("warnings", []), *messages]


def _trace(state: dict[str, Any], name: str, status: str = "success") -> list[dict[str, str]]:
    return [*state.get("tool_trace", []), {"tool": name, "status": status}]


def _extract_profile_from_image(image: Any) -> dict[str, Any]:
    """Run the existing deterministic perception path for tool reuse."""
    detection = detect_face(image)
    landmarks = detect_landmarks(image)
    segmentation = parse_face(detection["crop"])
    regions = extract_facial_regions(detection["crop"], landmarks, parsed=segmentation)
    colors = describe_regions(regions)
    skin = colors["skin_average"]
    hair = colors["hair"]
    eyes = colors["eyes_average"]
    undertone = analyze_undertone(skin["rgb"], skin["lab"])
    profile = build_profile(
        skin_tone=classify_skin_tone(skin["lab"]),
        undertone=str(undertone["undertone"]),
        hair_color=classify_hair_color(hair["rgb"], hair["lab"]),
        eye_color=classify_eye_color(eyes["rgb"]),
        contrast=classify_contrast(skin["lab"], hair["lab"], eyes["lab"]),
        skin_hex=skin["hex"],
        hair_hex=hair["hex"],
        eye_hex=eyes["hex"],
        style_preference="general",
    )
    return {"profile": profile, "colors": colors, "face_detection": detection}


def assess_capture_quality_node(state: dict[str, Any]) -> dict[str, Any]:
    quality = assess_capture_quality(state["image"])
    status = "success" if quality["usable"] else "rejected"
    return {
        "capture_quality": quality,
        "requires_recapture": not quality["usable"],
        "warnings": _warnings(state, quality.get("warnings", [])),
        "tool_trace": [
            *state.get("tool_trace", []),
            {
                "tool": "assess_capture_quality_tool",
                "status": status,
                "quality_score": quality["quality_score"],
            },
        ],
    }


def request_recapture_node(state: dict[str, Any]) -> dict[str, Any]:
    quality = state.get("capture_quality", {})
    warnings = quality.get("warnings", ["Image quality needs improvement"])
    return {
        "recapture_response": {
            "status": "recapture_required",
            "message": (
                "The image needs better quality for reliable personal color "
                "analysis. Please move to natural light and retake the photo."
            ),
            "quality": quality,
        },
        "requires_recapture": True,
        "warnings": warnings,
    }


def detect_face_node(state: dict[str, Any]) -> dict[str, Any]:
    return {
        "face_detection": detect_face(state["image"]),
        "tool_trace": _trace(state, "detect_face_tool"),
    }


def detect_landmarks_node(state: dict[str, Any]) -> dict[str, Any]:
    try:
        result = detect_landmarks(state["image"])
        return {
            "landmarks": result,
            "tool_trace": _trace(state, "detect_landmarks_tool"),
        }
    except (ImportError, OSError, RuntimeError, ValueError, TypeError) as error:
        logger.warning("[BO3][MediaPipe] unavailable -> geometric fallback: %s", error)
        return {
            "landmarks": {"available": False, "landmarks": []},
            "warnings": _warning(state, f"landmarks unavailable: {error}"),
            "tool_trace": _trace(state, "detect_landmarks_tool", "fallback"),
        }


def segment_face_node(state: dict[str, Any]) -> dict[str, Any]:
    segmentation = parse_face(state["face_detection"]["crop"])
    if segmentation is None:
        return {
            "segmentation": None,
            "warnings": _warning(state, "BiSeNet unavailable -> geometric fallback"),
            "tool_trace": _trace(state, "segment_face_tool", "fallback"),
        }
    return {
        "segmentation": segmentation,
        "tool_trace": _trace(state, "segment_face_tool"),
    }


def extract_colors_node(state: dict[str, Any]) -> dict[str, Any]:
    regions = extract_facial_regions(
        state["face_detection"]["crop"],
        state.get("landmarks"),
        parsed=state.get("segmentation"),
    )
    return {
        "extracted_colors": describe_regions(regions),
        "tool_trace": _trace(state, "extract_personal_colors_tool"),
    }


def build_profile_node(state: dict[str, Any]) -> dict[str, Any]:
    colors = state["extracted_colors"]
    skin = colors["skin_average"]
    hair = colors["hair"]
    eyes = colors["eyes_average"]
    undertone = analyze_undertone(skin["rgb"], skin["lab"])
    profile = build_profile(
        skin_tone=classify_skin_tone(skin["lab"]),
        undertone=str(undertone["undertone"]),
        hair_color=classify_hair_color(hair["rgb"], hair["lab"]),
        eye_color=classify_eye_color(eyes["rgb"]),
        contrast=classify_contrast(skin["lab"], hair["lab"], eyes["lab"]),
        skin_hex=skin["hex"],
        hair_hex=hair["hex"],
        eye_hex=eyes["hex"],
        style_preference=state.get("style_preference"),
    )
    profile["undertone_confidence"] = undertone["confidence"]
    return {
        "profile": profile,
        "tool_trace": _trace(state, "encode_color_profile_tool"),
    }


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


def retrieve_qdrant_node(state: dict[str, Any]) -> dict[str, Any]:
    try:
        results = search_by_profile(state["profile"], limit=5)
    except (OSError, RuntimeError, ValueError, ResponseHandlingException, UnexpectedResponse) as error:
        logger.warning("[BO3][Qdrant] retrieval failed -> deterministic fallback: %s", error)
        return {
            "similar_profiles": [],
            "retrieved_colors": [],
            "warnings": _warning(state, f"Qdrant retrieval failed: {error}"),
            "tool_trace": _trace(state, "retrieve_similar_color_profiles_tool", "fallback"),
        }
    similar_profiles = [_serialize_result(result) for result in results]
    colors: list[str] = []
    seen: set[str] = set()
    for profile in similar_profiles:
        for color in profile["recommended_colors"]:
            normalized = str(color).strip()
            if normalized and normalized.lower() not in seen:
                seen.add(normalized.lower())
                colors.append(normalized)
    return {
        "similar_profiles": similar_profiles,
        "retrieved_colors": colors,
        "tool_trace": _trace(state, "retrieve_similar_color_profiles_tool"),
    }


def recommend_hair_colors_node(state: dict[str, Any]) -> dict[str, Any]:
    from ai.agents.color_agent.tools.bo3_hair_recommendation_tool import (
        recommend_hair_colors_tool,
    )

    recommendations = recommend_hair_colors_tool.invoke({"profile": state["profile"]})
    confidence = float(recommendations.get("confidence", 0.0))
    return {
        "hair_recommendations": recommendations,
        "warnings": _warnings(state, recommendations.get("warnings", [])),
        "tool_trace": [
            *state.get("tool_trace", []),
            {
                "tool": "recommend_hair_colors_tool",
                "status": "success" if confidence > 0 else "fallback",
                "confidence": confidence,
            },
        ],
    }


def hair_tryon_node(state: dict[str, Any]) -> dict[str, Any]:
    """Generate optional remote previews from the original uploaded image."""
    from ai.agents.color_agent.tools.bo3_hairclip_client import generate_hair_color_preview

    previews = []
    debug_log = logging.getLogger("uvicorn.error")
    debug_log.info("[BO3][HairTryOn] node started")
    try:
        image_bytes = state.get("image_bytes")
        recommendations = state.get("hair_recommendations", {}).get("recommended_hair_colors", [])
        debug_log.info("[BO3][HairTryOn] recommendations count: %s", len(recommendations))
        debug_log.info("[BO3][HairTryOn] recommendations: %s", [color.get("name", "") for color in recommendations])
        debug_log.info("[BO3][HairTryOn] image available: %s", isinstance(image_bytes, bytes) and bool(image_bytes))
        debug_log.info("[BO3][HairTryOn] api url configured: %s", bool(os.getenv("BO3_HAIRCLIP_API_URL", "").strip()))
        if not image_bytes:
            debug_log.warning("[BO3][HairTryOn] original image unavailable")
            return {"hair_tryon": previews}
        for color in recommendations[:4]:
            name = color.get("name", "")
            result = generate_hair_color_preview(image_bytes, name)
            if result.get("success"):
                debug_log.info("[BO3][HairTryOn] preview success: %s", name)
                previews.append({"name": name, "hex": color.get("hex", ""), "image_base64": result["image_base64"], "provider": "HairCLIP"})
            else:
                debug_log.warning("[BO3][HairTryOn] preview failure: %s (%s)", name, result.get("error", "unknown error"))
                if "service is not configured" in result.get("error", "") or "HairCLIP unavailable" in result.get("error", ""):
                    logger.warning("[BO3][HairCLIP] unavailable - virtual try-on skipped")
                    break
    except Exception as error:
        logger.warning("[BO3][HairCLIP] preview failed (%s); continuing analysis", type(error).__name__)
    finally:
        debug_log.info("[BO3][HairTryOn] final previews count: %s", len(previews))
    return {"hair_tryon": previews}


def _llm_fallback(state: dict[str, Any]) -> dict[str, Any]:
    warning = "LLM unavailable - deterministic fallback used"
    return {
        "llm_reasoning": {"source": "deterministic-fallback", "warnings": [warning]},
        "llm_colors": [],
        "warnings": _warning(state, warning),
        "agent": {"llm_used": False, "tools_used": [], "model": None},
    }


def llm_reasoning_node(state: dict[str, Any]) -> dict[str, Any]:
    try:
        return _llm_reasoning_node(state)
    except Exception as error:
        logger.warning("[BO3][LLM] reasoning failed (%s); deterministic fallback", type(error).__name__)
        return _llm_fallback(state)


def _llm_reasoning_node(state: dict[str, Any]) -> dict[str, Any]:
    from ai.agents.color_agent.bo3_llm import (
        invoke_reasoning_agent,
        parse_reasoning_message,
    )

    agent_message = invoke_reasoning_agent(state)
    if agent_message is None:
        return _llm_fallback(state)
    if agent_message is not None and getattr(agent_message, "tool_calls", None):
        return {
            "messages": [agent_message],
            "tool_trace": [
                *state.get("tool_trace", []),
                {"tool": "llm_bound_tools", "status": "tool_calls"},
            ],
            "tool_rounds": state.get("tool_rounds", 0) + 1,
        }
    reasoning = reason_about_palette(
        state["profile"],
        state.get("similar_profiles", []),
        state.get("retrieved_colors", []),
    )
    if reasoning is None:
        return _llm_fallback(state)
    parsed_agent = parse_reasoning_message(agent_message) if agent_message else None
    if parsed_agent:
        reasoning.update({
            "reasoning_summary": parsed_agent.get("reasoning_summary", reasoning.get("reasoning_summary", "")),
            "warnings": parsed_agent.get("warnings", reasoning.get("warnings", [])),
        })
    return {
        "llm_reasoning": reasoning,
        "llm_colors": reasoning["recommended_colors"],
        "hair_recommendations": state.get("hair_recommendations", {}),
        "agent": {
            "llm_used": True,
            "tools_used": ["BO3_TOOLS"],
            "model": reasoning.get("model"),
        },
    }


def build_final_palette_node(state: dict[str, Any]) -> dict[str, Any]:
    if state.get("llm_colors"):
        reasoning = state["llm_reasoning"]
        return {
            "palette": {
                "recommended_colors": state["llm_colors"],
                "resolved_colors": state["llm_colors"],
                "explanation": reasoning["explanation"],
                "confidence": reasoning["confidence"],
                "source": "qdrant+llm",
            },
            "agent": state.get("agent", {}),
            "tool_trace": _trace(state, "build_palette_tool"),
        }

    deterministic = recommend_palette(
        [_ResultView(profile) for profile in state.get("similar_profiles", [])]
    )
    resolved_colors = [
        resolve_color_sync(color)
        for color in deterministic["recommended_colors"]
    ]
    return {
        "palette": {
            **deterministic,
            "recommended_colors": resolved_colors,
            "resolved_colors": resolved_colors,
            "source": "qdrant+deterministic",
        },
        "agent": {
            "llm_used": False,
            "tools_used": [],
            "model": None,
        },
        "tool_trace": _trace(state, "build_palette_tool"),
    }


class _ResultView:
    def __init__(self, profile: dict[str, Any]):
        self.score = profile["score"]
        self.payload = profile
