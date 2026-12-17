"""Pydantic schemas for the BO2 Conversational Stylist API."""

from typing import Any, Dict, List, Optional
from pydantic import BaseModel, ConfigDict, Field, field_validator


class ChatRequest(BaseModel):
    """Incoming user chat request to the BO2 stylist."""
    message: str = Field(
        ...,
        min_length=1,
        max_length=2000,
        description="Natural language message or styling request from the user.",
        examples=["What should I wear for a business meeting tomorrow?"]
    )
    session_id: Optional[str] = Field(
        default=None,
        max_length=128,
        description="Optional session ID for multi-turn conversation context. Generated if omitted.",
        examples=["bo2_sess_abc123"]
    )
    catalog_mode: Optional[str] = Field(
        default="pilot_v3",
        description="Catalog retrieval mode: 'pilot_v3' (default for AI Stylist), 'production', 'pilot_v2', or 'hybrid'",
        examples=["pilot_v3", "production", "pilot_v2", "hybrid"]
    )

    @field_validator("message")
    @classmethod
    def validate_message_not_blank(cls, v: str) -> str:
        cleaned = v.strip()
        if not cleaned:
            raise ValueError("Message cannot be empty or contain only whitespace.")
        return cleaned


class GarmentItem(BaseModel):
    """Details of a single garment within an outfit recommendation."""
    model_config = ConfigDict(extra="ignore")

    category: str
    article_type: Optional[str] = None
    name: str
    color: Optional[str] = None
    season: Optional[str] = None
    image_url: Optional[str] = None  # Cloudinary HTTPS URL for garment thumbnail


class OutfitScoreDetails(BaseModel):
    """Heuristic sub-score breakdown for an outfit recommendation."""
    model_config = ConfigDict(extra="ignore")

    visual_harmony: Optional[float] = None
    color_harmony: Optional[float] = None
    occasion_suitability: Optional[float] = None
    profile_alignment: Optional[float] = None
    season_suitability: Optional[float] = None
    final_score: Optional[float] = None


class OutfitItem(BaseModel):
    """A single complete outfit recommendation ranked by the BO2 engine."""
    model_config = ConfigDict(extra="ignore")

    rank: int
    outfit_id: str
    title: str
    occasion: str
    style_match_percent: int
    scores: Optional[OutfitScoreDetails] = None
    garments: List[GarmentItem] = []
    explanation: Optional[str] = None
    style_chips: List[str] = []


class RecommendationData(BaseModel):
    """Structured recommendation payload returned when styling tools are invoked."""
    model_config = ConfigDict(extra="ignore")

    occasion: Optional[str] = None
    catalog_mode: Optional[str] = None
    top_3_outfits: Optional[List[OutfitItem]] = None
    garments: Optional[List[Dict[str, Any]]] = None


class ChatResponse(BaseModel):
    """Agent response payload for POST /api/bo2/chat."""
    model_config = ConfigDict(extra="ignore")

    response: str = Field(
        ...,
        description="Natural language stylist advice and outfit explanations from the agent."
    )
    session_id: str = Field(
        ...,
        description="Session identifier to use for continuing this conversation."
    )
    catalog_mode: Optional[str] = Field(
        default="pilot_v3",
        description="Catalog retrieval mode utilized for this interaction turn."
    )
    tools_called: List[str] = Field(
        default_factory=list,
        description="List of BO2 engine tools invoked by the agent during this turn."
    )
    recommendations: Optional[RecommendationData] = Field(
        default=None,
        description="Structured outfit or garment data if styling tools were invoked, else null."
    )
    turn_count: int = Field(
        default=1,
        description="Number of conversation turns completed in this session."
    )


class SessionInfoResponse(BaseModel):
    """Metadata response for an active BO2 chat session."""
    session_id: str
    turn_count: int
    message_count: int
    created_at: float
    last_active_at: float


class HealthResponse(BaseModel):
    """Health status response for the BO2 stylist service."""
    status: str = "ok"
    service: str = "bo2_conversational_stylist"
    agent_ready: bool
    model: str
    catalog_modes: List[str] = Field(
        default_factory=lambda: ["production", "pilot_v2", "pilot_v3", "hybrid"],
        description="Supported catalog modes for garment retrieval."
    )
    collections: Dict[str, Any] = Field(
        default_factory=dict,
        description="Availability status and point counts for Qdrant collections."
    )


# ---------------------------------------------------------------------------
# Phase 4: Profile update schema
# ---------------------------------------------------------------------------

class ProfileUpdateRequest(BaseModel):
    """Request schema for PUT /api/bo2/profile — update the style profile."""
    model_config = ConfigDict(extra="ignore")

    name: Optional[str] = Field(default=None, max_length=80)
    gender: Optional[str] = Field(default=None)
    style_dna: Optional[List[str]] = Field(default=None)
    preferred_colors: Optional[List[str]] = Field(default=None)
    disliked_colors: Optional[List[str]] = Field(default=None)
    preferred_occasions: Optional[List[str]] = Field(default=None)
    current_season: Optional[str] = Field(default=None)
    favorite_article_types: Optional[List[str]] = Field(default=None)
    notes: Optional[str] = Field(default=None, max_length=500)
    lifestyle: Optional[str] = Field(default=None)
    body_shape: Optional[str] = Field(default=None)
    height_cm: Optional[int] = Field(default=None, ge=100, le=220)
    preferred_fit: Optional[str] = Field(default=None)
    hair_color: Optional[str] = Field(default=None)
    pattern_preference: Optional[str] = Field(default=None)
    preferred_patterns: Optional[List[str]] = Field(default=None)

    @field_validator("style_dna", "preferred_colors", "disliked_colors", "preferred_occasions", "favorite_article_types", mode="before")
    @classmethod
    def validate_list_not_empty(cls, v):
        if v is not None and not isinstance(v, list):
            raise ValueError("Must be a list.")
        return v

    @field_validator("preferred_colors", "disliked_colors", mode="after")
    @classmethod
    def validate_no_conflict(cls, v):
        # Individual field validation — cross-field check done in router
        return v

    @field_validator("gender")
    @classmethod
    def validate_gender(cls, v):
        if v is not None and v not in {"Women", "Men", "Unisex"}:
            raise ValueError("Gender must be 'Women', 'Men', or 'Unisex'.")
        return v

    @field_validator("current_season")
    @classmethod
    def validate_season(cls, v):
        valid = {"Fall", "Winter", "Spring", "Summer"}
        if v is not None and v not in valid:
            raise ValueError(f"Season must be one of: {sorted(valid)}.")
        return v

    @field_validator("lifestyle")
    @classmethod
    def validate_lifestyle(cls, v):
        valid = {"School Student", "University Student", "Casual Workplace", "Formal Workplace", "Stay at Home", "Other"}
        if v is not None and v not in valid:
            raise ValueError(f"Lifestyle must be one of: {sorted(valid)}.")
        return v

    @field_validator("body_shape")
    @classmethod
    def validate_body_shape(cls, v):
        valid = {"Not Sure", "Hourglass", "Pear", "Inverted Triangle", "Rectangle", "Apple"}
        if v is not None and v not in valid:
            raise ValueError(f"Body shape must be one of: {sorted(valid)}.")
        return v

    @field_validator("preferred_fit")
    @classmethod
    def validate_preferred_fit(cls, v):
        valid = {"Fitted", "Regular", "Relaxed", "Oversized"}
        if v is not None and v not in valid:
            raise ValueError(f"Preferred fit must be one of: {sorted(valid)}.")
        return v

    @field_validator("hair_color")
    @classmethod
    def validate_hair_color(cls, v):
        valid = {"Blonde", "Brown", "Dark Brown / Black", "Red / Auburn", "Grey / Silver", "Other", "Prefer Not to Say"}
        if v is not None and v not in valid:
            raise ValueError(f"Hair color must be one of: {sorted(valid)}.")
        return v

    @field_validator("pattern_preference")
    @classmethod
    def validate_pattern_preference(cls, v):
        valid = {"No preference", "I like patterns", "I prefer no patterns"}
        if v is not None and v not in valid:
            raise ValueError(f"Pattern preference must be one of: {sorted(valid)}.")
        return v

    @field_validator("preferred_patterns")
    @classmethod
    def validate_preferred_patterns(cls, v):
        if v is not None and not isinstance(v, list):
            raise ValueError("Preferred patterns must be a list of strings.")
        return v

