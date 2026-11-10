"""Read-only BO1 wardrobe composition and data-quality observations."""

from __future__ import annotations

from ai.bo1_aya.bo1_aya_seasons import season_matches

from collections import Counter
from typing import Literal, Sequence
from uuid import UUID

from pydantic import Field

from ai.bo1_aya.bo1_aya_contracts import BO1Contract
from ai.bo1_aya.bo1_aya_wardrobe_service import WardrobeGarment


ATTRIBUTES = ("category", "color", "season", "style", "pattern", "sleeve_length", "closure")
SEASONS = ("spring", "summer", "autumn", "winter")
UNKNOWN = {"", "unknown"}
NOT_APPLICABLE = "not_applicable"


class AttributeCoverage(BO1Contract):
    known: int = Field(ge=0)
    missing_or_unknown: int = Field(ge=0)
    not_applicable: int = Field(ge=0)
    applicable: int = Field(ge=0)
    completeness_rate: float | None = Field(default=None, ge=0, le=1)


class GarmentQuality(BO1Contract):
    garment_id: UUID
    missing_or_unknown: list[str]
    predicted_to_verify: list[str]
    indexing_status: Literal["pending", "indexed", "failed"]


class ConcentrationObservation(BO1Contract):
    attribute: Literal["category", "color"]
    value: str
    count: int = Field(ge=0)
    denominator: int = Field(ge=1)
    share: float = Field(ge=0, le=1)
    calibrated: Literal[False] = False


class WardrobeDNA(BO1Contract):
    total_unique: int = Field(ge=0)
    distributions: dict[str, dict[str, int]]
    all_seasons_count: int = Field(ge=0)
    selected_season: Literal["spring", "summer", "autumn", "winter"] | None
    compatible_with_selected_season: int | None = Field(default=None, ge=0)
    coverage: dict[str, AttributeCoverage]
    overall_completeness_rate: float | None = Field(default=None, ge=0, le=1)
    most_represented: dict[str, list[str]]


class WardrobeXRay(BO1Contract):
    garment_quality: list[GarmentQuality]
    missing_attribute_garments: int = Field(ge=0)
    predicted_attribute_garments: int = Field(ge=0)
    non_indexed_garments: int = Field(ge=0)
    indexing_counts: dict[str, int]
    descriptive_concentrations: list[ConcentrationObservation]
    duplicate_candidates: None = None
    unavailable_information: list[str]


class WardrobeInsights(BO1Contract):
    schema_version: Literal[1] = 1
    dna: WardrobeDNA
    xray: WardrobeXRay


def _value(value: str | None) -> tuple[str, str | None]:
    if value is None or value.strip().casefold() in UNKNOWN:
        return "missing", None
    normalized = value.strip().casefold()
    if normalized == NOT_APPLICABLE:
        return "not_applicable", None
    return "known", normalized


def calculate_insights(
    garments: Sequence[WardrobeGarment], *, selected_season: Literal["spring", "summer", "autumn", "winter"] | None = None,
) -> WardrobeInsights:
    """Calculate exact SQLite-metadata facts; no vector search or writes."""
    total = len(garments)
    distributions: dict[str, dict[str, int]] = {}
    coverage: dict[str, AttributeCoverage] = {}
    for attribute in ATTRIBUTES:
        counts: Counter[str] = Counter()
        missing = na = 0
        for garment in garments:
            state, value = _value(getattr(garment.metadata, attribute))
            if state == "known":
                assert value is not None
                counts[value] += 1
            elif state == "not_applicable":
                na += 1
            else:
                missing += 1
        known = sum(counts.values())
        applicable = total - na
        distributions[attribute] = dict(sorted(counts.items()))
        coverage[attribute] = AttributeCoverage(
            known=known, missing_or_unknown=missing, not_applicable=na, applicable=applicable,
            completeness_rate=known / applicable if applicable else None,
        )

    applicable_total = sum(item.applicable for item in coverage.values())
    known_total = sum(item.known for item in coverage.values())
    most_represented: dict[str, list[str]] = {}
    concentrations: list[ConcentrationObservation] = []
    for attribute in ("category", "color"):
        counts = distributions[attribute]
        maximum = max(counts.values(), default=0)
        most_represented[attribute] = sorted(key for key, count in counts.items() if count == maximum)
        denominator = coverage[attribute].known
        # Descriptive flag only: at least five known values and a >=70% modal share.
        if denominator >= 5 and maximum / denominator >= 0.7:
            for value in most_represented[attribute]:
                concentrations.append(ConcentrationObservation(
                    attribute=attribute, value=value, count=maximum, denominator=denominator,
                    share=maximum / denominator,
                ))

    quality: list[GarmentQuality] = []
    indexing: Counter[str] = Counter()
    for garment in sorted(garments, key=lambda item: str(item.metadata.garment_id)):
        metadata = garment.metadata
        missing = [attribute for attribute in ATTRIBUTES if _value(getattr(metadata, attribute))[0] == "missing"]
        predicted = sorted(attribute for attribute, origin in metadata.attribute_provenance.items()
                           if origin.value == "predicted" and _value(getattr(metadata, attribute))[0] == "known")
        status = garment.indexing_status.value
        indexing[status] += 1
        if missing or predicted or status != "indexed":
            quality.append(GarmentQuality(garment_id=metadata.garment_id, missing_or_unknown=missing,
                                          predicted_to_verify=predicted, indexing_status=status))

    compatible = None
    if selected_season is not None:
        compatible = sum(season_matches(item.metadata.season, selected_season) for item in garments)
    return WardrobeInsights(
        dna=WardrobeDNA(
            total_unique=total, distributions=distributions,
            all_seasons_count=distributions["season"].get("all_seasons", 0),
            selected_season=selected_season, compatible_with_selected_season=compatible,
            coverage=coverage,
            overall_completeness_rate=known_total / applicable_total if applicable_total else None,
            most_represented=most_represented,
        ),
        xray=WardrobeXRay(
            garment_quality=quality,
            missing_attribute_garments=sum(bool(item.missing_or_unknown) for item in quality),
            predicted_attribute_garments=sum(bool(item.predicted_to_verify) for item in quality),
            non_indexed_garments=sum(count for status, count in indexing.items() if status != "indexed"),
            indexing_counts={status: indexing[status] for status in ("pending", "indexed", "failed")},
            descriptive_concentrations=concentrations,
            duplicate_candidates=None,
            unavailable_information=[
                "La présence des vecteurs dans Qdrant n'est pas vérifiée ici : cette analyse lit uniquement SQLite.",
                "Les doublons potentiels du dressing entier ne sont pas recherchés ici : une recherche vectorielle distincte et limitée serait nécessaire.",
            ],
        ),
    )
