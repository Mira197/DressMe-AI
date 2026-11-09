"""BO2 Conversational Stylist — API Router.

Exposes REST endpoints for the BO2 agent:
  - POST   /api/bo2/chat                  — Conversational styling turn
  - GET    /api/bo2/health                — Service health and agent status
  - GET    /api/bo2/sessions/{session_id} — Active session metadata
  - DELETE /api/bo2/sessions/{session_id} — Clear/reset conversation session
  - GET    /api/bo2/profile               — Retrieve active style profile
  - PUT    /api/bo2/profile               — Update and persist style profile (Phase 4)
  - GET    /api/bo2/recommendations       — Direct Top-3 outfit fetch
"""

import logging
from typing import Any, Dict

from fastapi import APIRouter, HTTPException, status

from backend.app.api.bo2.schemas import (
    ChatRequest,
    ChatResponse,
    HealthResponse,
    SessionInfoResponse,
)
from backend.app.api.bo2.schemas_phase4_bo2 import ProfileUpdateRequest
from backend.app.services.bo2_service import (
    delete_session,
    get_health_status,
    get_session_info,
    process_chat,
)

logger = logging.getLogger("bo2_router")

router = APIRouter(
    prefix="/api/bo2",
    tags=["BO2 Stylist"],
)


@router.post(
    "/chat",
    response_model=ChatResponse,
    status_code=status.HTTP_200_OK,
    summary="Chat with BO2 AI Stylist",
    description=(
        "Send a natural-language styling request to the BO2 AI stylist. "
        "Supports multi-turn conversations via session_id. When styling requests "
        "are made, invokes the BO2 recommendation engine and returns both conversational "
        "advice and structured recommendation data."
    ),
)
async def chat_endpoint(request: ChatRequest) -> ChatResponse:
    """Process a user chat message through the BO2 stylist agent."""
    logger.info(
        f"Received BO2 chat request (session_id={request.session_id}, mode={request.catalog_mode})"
    )
    return await process_chat(
        message=request.message,
        session_id=request.session_id,
        catalog_mode=request.catalog_mode,
    )


@router.get(
    "/health",
    response_model=HealthResponse,
    status_code=status.HTTP_200_OK,
    summary="BO2 Service Health",
    description="Check the operational health and readiness of the BO2 stylist service.",
)
async def health_endpoint() -> HealthResponse:
    """Return health status of the BO2 service."""
    return get_health_status()


@router.get(
    "/sessions/{session_id}",
    response_model=SessionInfoResponse,
    status_code=status.HTTP_200_OK,
    summary="Get Session Information",
    description="Retrieve turn count and timestamp metadata for an active session.",
)
async def session_info_endpoint(session_id: str) -> SessionInfoResponse:
    """Retrieve session metadata."""
    return get_session_info(session_id)


@router.delete(
    "/sessions/{session_id}",
    status_code=status.HTTP_200_OK,
    summary="Delete / Reset Session",
    description="Clear an active conversation session from memory to start fresh.",
)
async def delete_session_endpoint(session_id: str) -> Dict[str, Any]:
    """Delete a conversation session."""
    return delete_session(session_id)


@router.get(
    "/profile",
    summary="Get User Style Profile",
    description="Retrieve the active user's style profile and styling preferences.",
)
async def profile_endpoint() -> Dict[str, Any]:
    """Retrieve Nour's active style profile."""
    from ai.stylist_bo2.profile_bo2 import load_profile_bo2
    prof = load_profile_bo2()
    return prof.to_dict()


@router.put(
    "/profile",
    summary="Update User Style Profile",
    description=(
        "Update and persist the user's Style DNA preferences. "
        "Only fields included in the request body are updated; omitted fields retain their current values. "
        "Returns the full updated profile after save. "
        "Phase 4: Lifestyle affects occasion scoring. Body shape, height, fit, and hair color are stored only."
    ),
)
async def update_profile_endpoint(update: ProfileUpdateRequest) -> Dict[str, Any]:
    """Update the style profile with new preferences and persist atomically."""
    from ai.stylist_bo2.profile_bo2 import load_profile_bo2, save_profile_bo2

    # Load current profile (may include new Phase 4 fields or default to None)
    current = load_profile_bo2()
    current_data = current.to_dict()

    # Validate no conflict between preferred_colors and disliked_colors
    update_data = update.model_dump(exclude_none=True)

    final_preferred = update_data.get("preferred_colors", current_data["preferred_colors"])
    final_disliked = update_data.get("disliked_colors", current_data["disliked_colors"])

    preferred_set = {c.strip().lower() for c in final_preferred}
    disliked_set = {c.strip().lower() for c in final_disliked}
    conflicts = preferred_set & disliked_set
    if conflicts:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail=f"Colors cannot appear in both preferred and disliked lists: {sorted(conflicts)}",
        )

    # Merge update into current profile
    merged = {**current_data, **update_data}

    from ai.stylist_bo2.profile_bo2 import UserProfileBO2
    try:
        updated_profile = UserProfileBO2(**merged)
    except Exception as e:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail=f"Invalid profile data: {e}",
        )

    # Atomic persist
    try:
        save_profile_bo2(updated_profile)
    except Exception as e:
        logger.error(f"Failed to persist profile: {e}", exc_info=True)
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Failed to save profile to disk.",
        )

    logger.info("Style DNA profile updated and persisted successfully.")
    return updated_profile.to_dict()


@router.get(
    "/recommendations",
    summary="Get Direct Outfit Recommendations",
    description="Fetch Top-3 outfit recommendations directly for an occasion without LLM token cost.",
)
async def recommendations_endpoint(
    occasion: str = "University",
    season: str = "Fall",
    include_outerwear: bool = True,
    include_accessory: bool = True,
    catalog_mode: str = "production",
) -> Dict[str, Any]:
    """Direct recommendation retrieval without LLM synthesis."""
    import asyncio
    from ai.stylist_bo2.profile_bo2 import load_profile_bo2
    from ai.stylist_bo2.recommender_bo2 import OutfitRequestBO2, recommend_outfits_bo2

    profile = load_profile_bo2()
    request = OutfitRequestBO2(
        occasion=occasion,
        season=season,
        include_outerwear=include_outerwear,
        include_accessory=include_accessory,
        top_k=3,
        catalog_mode=catalog_mode,
    )
    outfits = await asyncio.to_thread(recommend_outfits_bo2, request, profile)
    outfit_items = []
    for i, o in enumerate(outfits, 1):
        sc = o.scores
        outfit_items.append({
            "rank": i,
            "outfit_id": o.outfit_id,
            "title": o.title,
            "occasion": o.occasion,
            "style_match_percent": sc.match_percentage,
            "scores": {
                "visual_harmony": round(sc.visual_harmony, 2),
                "color_harmony": round(sc.color_harmony, 2),
                "occasion_suitability": round(sc.occasion_suitability, 2),
                "profile_alignment": round(sc.profile_alignment, 2),
                "season_suitability": round(sc.season_suitability, 2),
                "final_score": round(sc.final_score, 2),
            },
            "garments": [
                {
                    "category": it.category,
                    "article_type": it.article_type,
                    "name": it.name,
                    "color": it.color,
                    "season": it.season,
                    "pattern": it.pattern,
                    "image_url": it.image_url,
                }
                for it in o.items
            ],
            "explanation": o.explanation,
            "style_chips": o.chips,
        })
    return {"occasion": occasion, "catalog_mode": catalog_mode, "top_3_outfits": outfit_items}
