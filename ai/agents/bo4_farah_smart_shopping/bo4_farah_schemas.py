"""Initial BO4 contracts: unknown observations remain absent, never fabricated."""

from decimal import Decimal
from typing import Annotated, Literal

from pydantic import BaseModel, BeforeValidator, ConfigDict, Field, StringConstraints


def _parse_money(value: object) -> Decimal:
    """Accept exact decimal strings or Decimal, rejecting binary floats and bools."""
    if isinstance(value, Decimal):
        return value
    if isinstance(value, str):
        try:
            return Decimal(value)
        except ArithmeticError as error:
            raise ValueError("Money must be a decimal string or Decimal") from error
    raise ValueError("Money must be a decimal string or Decimal; floats are rejected")


Money = Annotated[
    Decimal, Field(ge=0, allow_inf_nan=False), BeforeValidator(_parse_money)
]
NonEmptyText = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1)]
Currency = Annotated[str, StringConstraints(pattern=r"^[A-Z]{3}$")]
Score = Annotated[float, Field(ge=0, le=1, allow_inf_nan=False)]
Recommendation = Literal["buy", "skip", "consider", "insufficient_information"]


class BO4Contract(BaseModel):
    model_config = ConfigDict(strict=True, extra="forbid", validate_assignment=True)


class GarmentEvidence(BO4Contract):
    """Local visual estimates, deliberately distinct from verified metadata."""
    garment_type: NonEmptyText | None = None
    usage: NonEmptyText | None = None
    color: NonEmptyText | None = None
    pattern: NonEmptyText | None = None
    silhouette: NonEmptyText | None = None
    length: NonEmptyText | None = None
    source: Literal['local_visual_estimate','user_confirmed'] = 'local_visual_estimate'
    calibrated: Literal[False] = False
    confirmed_fields: list[NonEmptyText] = Field(default_factory=list)


class ShoppingProduct(BO4Contract):
    product_id: NonEmptyText
    image_path: NonEmptyText | None = None
    image_reference: NonEmptyText | None = None
    category: NonEmptyText | None = None
    color: NonEmptyText | None = None
    style: NonEmptyText | None = None
    garment_evidence: GarmentEvidence | None = None
    price: Money | None = None
    currency: Currency | None = None


class WardrobeItem(BO4Contract):
    product_id: NonEmptyText
    image_path: NonEmptyText | None = None
    image_reference: NonEmptyText | None = None
    category: NonEmptyText | None = None
    color: NonEmptyText | None = None
    style: NonEmptyText | None = None
    garment_evidence: GarmentEvidence | None = None


class BudgetContext(BO4Contract):
    """Budget is the available spending limit; currency can still be unknown."""

    budget: Money | None = None
    currency: Currency | None = None


class PurchaseAssessment(BO4Contract):
    """Explicit human evidence; never a conclusion inferred from CLIP scores."""
    source: Literal['user_confirmed'] = 'user_confirmed'
    added_value_reason: NonEmptyText | None = None
    outfit_acceptable: bool | None = None
    concerning_overlap: bool | None = None
    overlap_reason: NonEmptyText | None = None


class ShoppingRequest(BO4Contract):
    user_id: NonEmptyText
    product: ShoppingProduct
    intent: NonEmptyText | None = None
    intended_occasion: Literal['everyday','work','formal','weekend','other','casual','sport','experimental_streetwear'] | None = None
    budget: BudgetContext | None = None
    # None means unavailable; [] means a known empty wardrobe.
    wardrobe_items: list[WardrobeItem] | None = None
    # Explicit outfit context; it is never inferred from the full wardrobe.
    outfit_context: list[WardrobeItem] | None = None
    purchase_assessment: PurchaseAssessment | None = None


class ShoppingDecision(BO4Contract):
    user_id: NonEmptyText
    product_id: NonEmptyText
    compatibility_score: Score | None = None
    redundancy_score: Score | None = None
    budget_score: Score | None = None
    recommendation: Recommendation
    explanation: NonEmptyText
    confidence: Score | None = None
