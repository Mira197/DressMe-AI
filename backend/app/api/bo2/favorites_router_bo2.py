"""
DressMe BO2 — Favorites API Router.
Phase 8: My Saved Looks (2D Outfit Favorites).

Provides lightweight, isolated FastAPI endpoints for saving, retrieving,
and deleting outfit favorites without invoking LLMs, vector searches,
or re-computing recommendations.
"""

import logging
from fastapi import APIRouter, HTTPException, status

from backend.app.api.bo2.schemas_favorites_bo2 import (
    FavoriteCreateRequestBO2,
    FavoriteDeleteResponseBO2,
    FavoriteListResponseBO2,
    FavoriteOutfitBO2,
)
from backend.app.services.favorites_service_bo2 import favorites_service_bo2

logger = logging.getLogger("favorites_router_bo2")

router = APIRouter(
    prefix="/api/bo2/favorites",
    tags=["BO2 Favorites"],
)


@router.get(
    "",
    response_model=FavoriteListResponseBO2,
    status_code=status.HTTP_200_OK,
    summary="List Saved Looks",
    description="Retrieve all saved favorite outfits from local JSON persistence (newest first).",
)
async def list_favorites_endpoint() -> FavoriteListResponseBO2:
    """Retrieve all saved favorite looks."""
    items = favorites_service_bo2.list_favorites()
    return FavoriteListResponseBO2(count=len(items), favorites=items)


@router.post(
    "",
    response_model=FavoriteOutfitBO2,
    status_code=status.HTTP_201_CREATED,
    summary="Save Outfit to Favorites",
    description="Persist an AI Stylist recommended outfit to favorites. Deduplicates identical outfits.",
)
async def save_favorite_endpoint(request: FavoriteCreateRequestBO2) -> FavoriteOutfitBO2:
    """Save an outfit recommendation to favorites."""
    if not request.garments:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail="Cannot save an outfit with zero garments.",
        )
    try:
        saved_item = favorites_service_bo2.save_favorite(request)
        return saved_item
    except Exception as e:
        logger.error(f"Failed to save favorite outfit: {e}", exc_info=True)
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Failed to persist favorite outfit: {str(e)}",
        )


@router.delete(
    "/{favorite_id}",
    response_model=FavoriteDeleteResponseBO2,
    status_code=status.HTTP_200_OK,
    summary="Remove Outfit from Favorites",
    description="Delete a saved outfit by its favorite ID or original outfit_id.",
)
async def delete_favorite_endpoint(favorite_id: str) -> FavoriteDeleteResponseBO2:
    """Remove a favorite outfit from persistence."""
    success = favorites_service_bo2.delete_favorite(favorite_id)
    if not success:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Favorite with identifier '{favorite_id}' not found.",
        )
    return FavoriteDeleteResponseBO2(success=True, deleted_id=favorite_id)


@router.get(
    "/check/{outfit_id}",
    summary="Check Favorite Status",
    description="Quickly check whether an outfit_id or favorite ID is currently saved.",
)
async def check_favorite_endpoint(outfit_id: str):
    """Check if outfit is saved."""
    is_saved = favorites_service_bo2.is_favorite(outfit_id)
    return {"outfit_id": outfit_id, "is_favorite": is_saved}

