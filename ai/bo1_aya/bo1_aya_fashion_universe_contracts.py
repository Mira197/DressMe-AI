"""Prediction-only Fashion Universe contracts; no persistence or approval API."""

from __future__ import annotations

from math import isclose
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, model_validator


CORNERS = {
    "Wardrobe Studio": (
        "Knit & Tops", "Denim & Bottoms", "Dress Avenue", "Outerwear Lab",
        "Sneaker Station", "Shoe Gallery", "Sport Corner",
    ),
    "Vanity Lounge": (
        "Perfume Bar", "Makeup Artist Studio", "Skincare Spa", "Bag Boutique",
        "Jewelry Box", "Watch & Shades", "Nail Bar", "Hair Accessories",
    ),
}


class FashionCornerPrediction(BaseModel):
    """A cosine match, not a probability or a confirmed product identity."""

    model_config = ConfigDict(extra="forbid", frozen=True)
    universe: Literal["Wardrobe Studio", "Vanity Lounge"]
    corner: str
    score: float = Field(ge=-1, le=1, allow_inf_nan=False)

    @model_validator(mode="after")
    def valid_corner(self) -> FashionCornerPrediction:
        if self.corner not in CORNERS[self.universe]:
            raise ValueError("corner does not belong to this universe")
        return self


class FashionUniverseResult(BaseModel):
    """Best proposal plus runner-up. Even clear results are never approved here."""

    model_config = ConfigDict(extra="forbid", frozen=True)
    image_path: str
    prediction: FashionCornerPrediction
    second_prediction: FashionCornerPrediction
    score_margin: float = Field(ge=0, le=2, allow_inf_nan=False)
    review_margin: float = Field(ge=0, le=2, allow_inf_nan=False)
    ambiguous: bool
    requires_human_validation: bool
    verification_status: Literal["review_required", "predicted_unverified"]
    provenance: Literal["predicted"] = "predicted"
    config_version: str = Field(pattern=r"^sha256:[0-9a-f]{64}$")
    model_id: Literal["openai/clip-vit-base-patch32"] = "openai/clip-vit-base-patch32"
    score_semantics: Literal["mean_cosine_similarity"] = "mean_cosine_similarity"

    @model_validator(mode="after")
    def coherent_prediction(self) -> FashionUniverseResult:
        if self.prediction.corner == self.second_prediction.corner:
            raise ValueError("Top-2 must contain distinct corners")
        margin = self.prediction.score - self.second_prediction.score
        if margin < 0 or not isclose(margin, self.score_margin, abs_tol=1e-9):
            raise ValueError("score_margin must match the ordered Top-2")
        ambiguous = margin < self.review_margin
        status = "review_required" if ambiguous else "predicted_unverified"
        if (self.ambiguous != ambiguous or self.requires_human_validation != ambiguous
                or self.verification_status != status):
            raise ValueError("review decision must follow the exported margin")
        return self
