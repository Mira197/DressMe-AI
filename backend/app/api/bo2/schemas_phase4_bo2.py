"""Phase 4 additions to schemas — appended to schemas.py."""

from typing import Any, Dict, List, Optional
from pydantic import BaseModel, ConfigDict, Field, field_validator


# ---------------------------------------------------------------------------
# Phase 4: Profile update schema (appended to existing schemas.py)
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

