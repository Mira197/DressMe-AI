"""BO2 — Synthetic User Profile module for Personalized AI Stylist.

Phase 4: Extended with Style DNA editor fields (lifestyle, body shape,
preferred fit, hair color) and atomic JSON persistence.
"""

import json
import tempfile
import os
from pathlib import Path
from typing import List, Optional
from pydantic import BaseModel, Field


# ---------------------------------------------------------------------------
# Default profile path (server-side persistence)
# ---------------------------------------------------------------------------

_DEFAULT_PROFILE_PATH = Path(__file__).parent / "synthetic_user_profile_bo2.json"


class UserProfileBO2(BaseModel):
    """Synthetic user style profile for BO2 personalized recommendations.

    Phase 4 extended fields (informational unless noted as scoring):
      - lifestyle          → maps to occasion scoring (SCORING)
      - body_shape         → stored, informational only
      - height_cm          → stored, informational only
      - preferred_fit      → stored, informational only (no garment-fit metadata)
      - hair_color         → stored, informational only
    """

    user_id: str = Field(default="usr_nour_001", description="Unique user identifier")
    name: str = Field(default="Nour", description="User display name")
    gender: str = Field(default="Women", description="Preferred demographic (Women/Men/Unisex)")
    style_dna: List[str] = Field(
        default_factory=lambda: ["Minimal", "Casual chic", "Soft neutrals"],
        description="Core style archetypes that define the user's aesthetic"
    )
    preferred_colors: List[str] = Field(
        default_factory=lambda: ["Beige", "White", "Navy Blue", "Black", "Cream", "Grey", "Blue"],
        description="Colors the user loves wearing"
    )
    disliked_colors: List[str] = Field(
        default_factory=lambda: ["Neon", "Yellow", "Orange", "Magenta"],
        description="Colors the user dislikes or avoids"
    )
    preferred_occasions: List[str] = Field(
        default_factory=lambda: ["University", "Work", "Casual", "Evening"],
        description="Occasions the user frequently dresses for"
    )
    preferred_categories: List[str] = Field(
        default_factory=lambda: ["tops", "bottoms", "footwear", "outerwear", "accessories"],
        description="Core wardrobe categories"
    )
    current_season: str = Field(default="Fall", description="Active season (Fall/Winter/Spring/Summer)")
    favorite_article_types: List[str] = Field(
        default_factory=lambda: ["Shirts", "Jeans", "Trousers", "Blazers", "Casual Shoes", "Handbags"],
        description="Preferred garment types"
    )
    notes: Optional[str] = Field(
        default="Prefers understated elegance, comfortable university fits, and balanced neutral palettes.",
        description="Free-form stylist notes"
    )

    # ── Phase 4 new fields ──────────────────────────────────────────────────

    lifestyle: Optional[str] = Field(
        default="University Student",
        description=(
            "User lifestyle context. Influences occasion-relevance scoring. "
            "One of: 'School Student', 'University Student', 'Casual Workplace', "
            "'Formal Workplace', 'Stay at Home', 'Other'."
        )
    )
    body_shape: Optional[str] = Field(
        default=None,
        description=(
            "Optional body shape archetype. Stored for future personalization. "
            "One of: 'Not Sure', 'Hourglass', 'Pear', 'Inverted Triangle', 'Rectangle', 'Apple'."
        )
    )
    height_cm: Optional[int] = Field(
        default=None,
        ge=100,
        le=220,
        description="Optional user height in centimeters (informational only, range 100-220)."
    )
    preferred_fit: Optional[str] = Field(
        default=None,
        description=(
            "Optional preferred fit silhouette. Stored for future use; "
            "only affects ranking when garment metadata supports fit data. "
            "One of: 'Fitted', 'Regular', 'Relaxed', 'Oversized'."
        )
    )
    hair_color: Optional[str] = Field(
        default=None,
        description=(
            "Optional hair color. Stored for future color-analysis personalization. "
            "One of: 'Blonde', 'Brown', 'Dark Brown / Black', 'Red / Auburn', "
            "'Grey / Silver', 'Other', 'Prefer Not to Say'."
        )
    )

    # ── Phase 6.2 new fields: Patterns & Prints ──────────────────────────────

    pattern_preference: Optional[str] = Field(
        default="No preference",
        description=(
            "Pattern preference mode. Influences recommendation scoring and prioritization. "
            "One of: 'No preference', 'I like patterns', 'I prefer no patterns'."
        )
    )
    preferred_patterns: List[str] = Field(
        default_factory=list,
        description=(
            "Optional list of preferred pattern types when pattern_preference is 'I like patterns'. "
            "Supported values from catalog taxonomy: 'Floral', 'Striped', 'Plaid', 'Graphic', 'Textured', 'Animal Print'."
        )
    )

    def to_dict(self) -> dict:
        return self.model_dump()

    def save_to_json(self, file_path: Optional[str] = None) -> None:
        """Atomically write profile to JSON using a temp-file swap."""
        path = Path(file_path) if file_path else _DEFAULT_PROFILE_PATH
        path.parent.mkdir(parents=True, exist_ok=True)

        data = self.model_dump()
        # Atomic write: write to temp file then rename
        fd, tmp_path = tempfile.mkstemp(dir=path.parent, suffix=".tmp")
        try:
            with os.fdopen(fd, "w", encoding="utf-8") as f:
                json.dump(data, f, indent=2, ensure_ascii=False)
            os.replace(tmp_path, path)
        except Exception:
            try:
                os.unlink(tmp_path)
            except OSError:
                pass
            raise


def get_default_profile_bo2() -> UserProfileBO2:
    """Return the default synthetic style profile for Nour."""
    return UserProfileBO2()


def load_profile_bo2(file_path: Optional[str] = None) -> UserProfileBO2:
    """Load user profile from JSON file or return default profile.

    If the JSON on disk is missing Phase 4 fields, defaults are applied
    transparently via Pydantic's optional field defaults.
    """
    path = Path(file_path) if file_path else _DEFAULT_PROFILE_PATH

    if path.is_file():
        try:
            with open(path, "r", encoding="utf-8") as f:
                data = json.load(f)
            return UserProfileBO2(**data)
        except (json.JSONDecodeError, Exception):
            # Corrupt file -> fall back to defaults and re-save
            pass

    profile = get_default_profile_bo2()
    profile.save_to_json(str(path))
    return profile


def save_profile_bo2(profile: UserProfileBO2, file_path: Optional[str] = None) -> None:
    """Persist a UserProfileBO2 instance atomically."""
    profile.save_to_json(file_path)


# ---------------------------------------------------------------------------
# Lifestyle -> occasion mapping (used by recommender scoring)
# ---------------------------------------------------------------------------

LIFESTYLE_OCCASION_WEIGHTS: dict = {
    "School Student": {
        "primary_occasions": ["Casual"],
        "secondary_occasions": ["University"],
        "boost_factor": 0.08,
    },
    "University Student": {
        "primary_occasions": ["University", "Casual"],
        "secondary_occasions": ["Evening"],
        "boost_factor": 0.08,
    },
    "Casual Workplace": {
        "primary_occasions": ["Work", "Casual"],
        "secondary_occasions": ["University"],
        "boost_factor": 0.08,
    },
    "Formal Workplace": {
        "primary_occasions": ["Work", "Evening"],
        "secondary_occasions": [],
        "boost_factor": 0.10,
    },
    "Stay at Home": {
        "primary_occasions": ["Casual"],
        "secondary_occasions": [],
        "boost_factor": 0.06,
    },
    "Other": {
        "primary_occasions": [],
        "secondary_occasions": [],
        "boost_factor": 0.0,
    },
}
