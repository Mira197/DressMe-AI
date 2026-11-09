"""Pure cosine ranking within exact categories; no probabilistic interpretation."""

from collections.abc import Sequence
import math
from numbers import Real
from typing import Annotated, Literal

from pydantic import ConfigDict, Field, field_validator

from ..bo4_farah_schemas import BO4Contract, NonEmptyText, ShoppingProduct, WardrobeItem


def comparable_garments(candidate, item):
    """Retrieval scope only, never evidence of resemblance or product identity.

    Preserve broad retrieval when subtype evidence is missing. When both types
    are available, exclude different types rather than equating all tops/shoes.
    """
    if not candidate.category or candidate.category != item.category:
        return False
    left = getattr(getattr(candidate, 'garment_evidence', None), 'garment_type', None)
    right = getattr(getattr(item, 'garment_evidence', None), 'garment_type', None)
    return not left or not right or left.casefold() == right.casefold()


def validate_embedding(
    embedding: Sequence[Real], *, expected_dimension: int | None = None
) -> tuple[float, ...]:
    """Return finite nonzero real coordinates, without requiring unit normalization.

    This mathematical core accepts any dimension; an encoder adapter can pass 512.
    Strings, booleans, complex values and nested arrays are not embeddings.
    """
    if expected_dimension is not None and (
        type(expected_dimension) is not int or expected_dimension <= 0
    ):
        raise ValueError("expected_dimension must be a positive integer")
    if not isinstance(embedding, Sequence) or isinstance(embedding, (str, bytes)):
        raise ValueError("Embedding must be a sequence of real numbers")
    if len(embedding) == 0:
        raise ValueError("Embedding must not be empty")
    if expected_dimension is not None and len(embedding) != expected_dimension:
        raise ValueError("Embedding dimension differs from expected_dimension")
    values: list[float] = []
    for coordinate in embedding:
        if isinstance(coordinate, bool) or not isinstance(coordinate, Real):
            raise ValueError("Embedding coordinates must be real numbers, not booleans")
        try:
            value = float(coordinate)
        except (OverflowError, ValueError) as error:
            raise ValueError("Embedding coordinate is not a finite float") from error
        if not math.isfinite(value):
            raise ValueError("Embedding coordinates must be finite")
        values.append(value)
    if not any(value != 0 for value in values):
        raise ValueError("Embedding norm must not be zero")
    return tuple(values)


def _unit_vector(values: tuple[float, ...]) -> tuple[float, ...]:
    # Scaling before norm calculation avoids overflow and underflow in x*x.
    scale = max(abs(value) for value in values)
    scaled = tuple(value / scale for value in values)
    norm = math.hypot(*scaled)
    return tuple(value / norm for value in scaled)


def cosine_similarity(left: Sequence[Real], right: Sequence[Real]) -> float:
    """Compute cos(x,y) in [-1,1]; negative values are retained."""
    first = validate_embedding(left)
    second = validate_embedding(right, expected_dimension=len(first))
    cosine = math.fsum(a * b for a, b in zip(_unit_vector(first), _unit_vector(second)))
    # Only correct floating-point excursions beyond the mathematical bounds.
    return max(-1.0, min(1.0, cosine))


class EmbeddedWardrobeItem(BO4Contract):
    item: WardrobeItem
    embedding: tuple[float, ...]

    @field_validator("embedding", mode="before")
    @classmethod
    def validate_coordinates(cls, value: Sequence[Real]) -> tuple[float, ...]:
        return validate_embedding(value)


class SimilarItem(BO4Contract):
    model_config = ConfigDict(strict=True, extra="forbid", frozen=True)

    product_id: NonEmptyText
    cosine_similarity: Annotated[float, Field(ge=-1, le=1, allow_inf_nan=False)]
    rank: Annotated[int, Field(ge=1)]


class RedundancyResult(BO4Contract):
    model_config = ConfigDict(strict=True, extra="forbid", frozen=True)

    product_id: NonEmptyText
    status: Literal["ranked", "wardrobe_unavailable", "empty_wardrobe", "no_comparable_items"]
    matches: tuple[SimilarItem, ...] = ()
    comparable_count: Annotated[int, Field(ge=0)] = 0
    excluded_count: Annotated[int, Field(ge=0)] = 0
    missing_category_count: Annotated[int, Field(ge=0)] = 0
    category_policy: Literal["exact_known_category"] = "exact_known_category"


def rank_visual_redundancy(
    candidate: ShoppingProduct,
    candidate_embedding: Sequence[Real],
    wardrobe: Sequence[EmbeddedWardrobeItem] | None,
    *,
    top_k: int | None = None,
    expected_dimension: int | None = None,
) -> RedundancyResult:
    """Rank comparable items by decreasing raw cosine, then by product ID.

    Categories must be known and exactly equal (after schema whitespace stripping).
    No inferred aliases, cross-category similarity policy or threshold is applied.
    Invalid vectors are rejected even for excluded categories, never silently hidden.
    All embeddings must come from the same encoder/version and preprocessing;
    checking their dimension cannot verify that semantic provenance.
    """
    if top_k is not None and (type(top_k) is not int or top_k <= 0):
        raise ValueError("top_k must be a positive integer")
    vector = validate_embedding(candidate_embedding, expected_dimension=expected_dimension)
    if wardrobe is None:
        return RedundancyResult(product_id=candidate.product_id, status="wardrobe_unavailable")
    if len(wardrobe) == 0:
        return RedundancyResult(product_id=candidate.product_id, status="empty_wardrobe")
    similarities: list[tuple[str, float]] = []
    seen: set[str] = set()
    excluded = missing_categories = 0
    for entry in wardrobe:
        item = entry.item
        if item.product_id in seen:
            raise ValueError("Wardrobe product IDs must be unique")
        seen.add(item.product_id)
        coordinates = validate_embedding(entry.embedding, expected_dimension=len(vector))
        if candidate.category is None or item.category is None:
            excluded += 1
            missing_categories += 1
        elif not comparable_garments(candidate, item):
            excluded += 1
        else:
            similarities.append((item.product_id, cosine_similarity(vector, coordinates)))
    similarities.sort(key=lambda pair: (-pair[1], pair[0]))
    matches = tuple(
        SimilarItem(product_id=product_id, cosine_similarity=cosine, rank=rank)
        for rank, (product_id, cosine) in enumerate(similarities[:top_k], start=1)
    )
    return RedundancyResult(
        product_id=candidate.product_id,
        status="ranked" if similarities else "no_comparable_items",
        matches=matches,
        comparable_count=len(similarities),
        excluded_count=excluded,
        missing_category_count=missing_categories,
    )
