"""Future compatibility boundary; the current implementation explicitly abstains."""

from typing import Literal, Protocol

from pydantic import ConfigDict, Field, JsonValue, model_validator

from ..bo4_farah_schemas import (
    BO4Contract, NonEmptyText, Score, ShoppingProduct, WardrobeItem,
)


class CompatibilityInput(BO4Contract):
    candidate: ShoppingProduct
    wardrobe_items: list[WardrobeItem] | None = None
    # Additional observed metadata only; never inferred or fabricated here.
    metadata: dict[str, JsonValue] = Field(default_factory=dict)


class CompatibilityFactor(BO4Contract):
    name: NonEmptyText
    explanation: NonEmptyText
    source: NonEmptyText


class CompatibilityResult(BO4Contract):
    model_config = ConfigDict(strict=True, extra="forbid", frozen=True)

    product_id: NonEmptyText
    status: Literal["evaluated", "not_evaluated", "unavailable", "ranked"]
    score: Score | None = None
    factors: tuple[CompatibilityFactor, ...] = ()
    reasons: tuple[NonEmptyText, ...] = ()
    # Identifies the evaluated method and its evaluation record, when available.
    method_reference: NonEmptyText | None = None

    @model_validator(mode="after")
    def check_availability(self) -> "CompatibilityResult":
        if self.status == "evaluated":
            if self.score is None or self.method_reference is None:
                raise ValueError("An evaluated result requires a score and method reference")
        elif self.status == "ranked":
            pass
        elif self.score is not None or self.factors:
            raise ValueError("An unevaluated result must not contain a score or factors")
        elif not self.reasons:
            raise ValueError("An unevaluated result requires reasons")
        return self


class CompatibilityEngine(Protocol):
    """A future evaluated engine must preserve provenance and missing-data reasons."""

    def evaluate(self, context: CompatibilityInput) -> CompatibilityResult: ...


def evaluate_compatibility(context: CompatibilityInput) -> CompatibilityResult:
    """Abstain until a method has been evaluated on compatible/incompatible outfits.

    A suitable labeled dataset is required for training, calibration or evaluation.
    Visual resemblance is not a substitute for outfit compatibility.
    """
    reasons = ["no_evaluated_compatibility_method"]
    if context.wardrobe_items is None:
        reasons.append("wardrobe_unavailable")
    elif not context.wardrobe_items:
        reasons.append("empty_wardrobe")
    return CompatibilityResult(
        product_id=context.candidate.product_id, status="not_evaluated", reasons=tuple(reasons)
    )
