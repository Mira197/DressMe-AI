"""
DressMe BO2 — Favorites Pydantic Schemas.
Phase 8: My Saved Looks (2D Outfit Favorites).

Defines request and response schemas for saving, retrieving, and deleting
outfit recommendations without requiring AI re-computation.
"""

from typing import List, Optional
from pydantic import BaseModel, Field


class FavoriteGarmentBO2(BaseModel):
    """Garment item stored within a favorite outfit."""
    name: str = Field(..., description="Garment display name")
    category: str = Field(..., description="Garment category (e.g. tops, bottoms, footwear, outerwear, accessories)")
    article_type: Optional[str] = Field(None, description="Specific article type (e.g. Shirts, Jeans, Blazers)")
    color: Optional[str] = Field(None, description="Dominant color")
    season: Optional[str] = Field(None, description="Season suitability")
    pattern: Optional[str] = Field(None, description="Pattern type if any")
    image_url: Optional[str] = Field(None, description="Cloudinary HTTPS image URL")


class FavoriteScoreDetailsBO2(BaseModel):
    """Style match sub-scores for transparency."""
    visual_harmony: Optional[float] = None
    color_harmony: Optional[float] = None
    occasion_suitability: Optional[float] = None
    profile_alignment: Optional[float] = None
    season_suitability: Optional[float] = None
    final_score: Optional[float] = None


class FavoriteOutfitBO2(BaseModel):
    """Complete representation of a saved favorite outfit."""
    id: str = Field(..., description="Unique favorite identifier (e.g. fav_... or outfit_id)")
    outfit_id: str = Field(..., description="Original recommendation outfit_id")
    title: str = Field(..., description="Outfit display title")
    occasion: str = Field(..., description="Target occasion (e.g. Work, Casual, University, Evening, Formal)")
    style_match_percent: int = Field(..., description="Overall style match percentage (0-100)")
    garments: List[FavoriteGarmentBO2] = Field(..., description="Ordered list of garments in the outfit")
    scores: Optional[FavoriteScoreDetailsBO2] = Field(None, description="Sub-score details")
    explanation: Optional[str] = Field(None, description="Stylist rationale")
    style_chips: List[str] = Field(default_factory=list, description="Style tags/chips")
    created_at: str = Field(..., description="ISO 8601 creation timestamp")


class FavoriteCreateRequestBO2(BaseModel):
    """Payload to save an outfit to favorites."""
    outfit_id: str = Field(..., description="Original recommendation outfit_id")
    title: str = Field(..., description="Outfit display title")
    occasion: str = Field(..., description="Target occasion")
    style_match_percent: int = Field(..., description="Overall style match percentage")
    garments: List[FavoriteGarmentBO2] = Field(..., min_length=1, description="List of garments")
    scores: Optional[FavoriteScoreDetailsBO2] = Field(None, description="Sub-score details")
    explanation: Optional[str] = Field(None, description="Stylist rationale")
    style_chips: List[str] = Field(default_factory=list, description="Style tags")


class FavoriteListResponseBO2(BaseModel):
    """Response containing list of favorite outfits."""
    count: int = Field(..., description="Total number of saved favorites")
    favorites: List[FavoriteOutfitBO2] = Field(..., description="List of saved outfits")


class FavoriteDeleteResponseBO2(BaseModel):
    """Response for a delete operation."""
    success: bool = Field(..., description="Whether deletion was successful")
    deleted_id: str = Field(..., description="ID of deleted favorite")

