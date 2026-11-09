"""Offline unit tests for BO1 duplicate candidate classification."""

from uuid import UUID

import pytest

from ai.bo1_aya.bo1_aya_contracts import AttributeProvenance, GarmentMetadata, SimilaritySearchResult
from ai.bo1_aya.bo1_aya_duplicate_radar import BO1DuplicateRadar


USER = UUID("8e6887b0-a09c-4daf-8f20-c0df18154c7e")


def _hit(score: float, *, category="jacket", color="black", garment_id=None, confirmed=True):
    provenance = ({"category": AttributeProvenance.CONFIRMED, "color": AttributeProvenance.CONFIRMED}
                  if confirmed else {})
    metadata = GarmentMetadata(
        garment_id=garment_id or UUID(int=int(score * 10000) + 1), user_id=USER,
        category=category, color=color, attribute_provenance=provenance,
    )
    return SimilaritySearchResult(garment_id=metadata.garment_id, user_id=USER, score=score, metadata=metadata)


def test_same_item_is_only_a_probable_candidate_with_confirmed_matching_attributes():
    candidate = _hit(0.98)
    result = BO1DuplicateRadar().classify(
        {"category": "jacket", "color": "black"}, {"category", "color"}, candidate,
    )
    assert result.relation == "probable_duplicate"
    assert result.duplicate_confirmed is False
    assert result.uncertain is False
    assert result.compared_attributes["color"].matches is True
    assert "not proof" in result.reason


def test_similar_item_and_distinct_item_are_separated_by_provisional_heuristic():
    radar = BO1DuplicateRadar(probable_duplicate_at=0.97, very_similar_at=0.80)
    similar = radar.classify({"category": "jacket"}, set(), _hit(0.90, confirmed=False))
    distinct = radar.classify({"category": "jacket"}, set(), _hit(0.40, confirmed=False))
    assert similar.relation == "very_similar"
    assert distinct.relation == "distinct"
    assert "provisional" in " ".join(similar.reasons)


@pytest.mark.parametrize("incoming, candidate", [
    ({"category": "shirt", "color": "white"}, _hit(0.99)),
    ({"category": "jacket", "color": "white"}, _hit(0.99)),
])
def test_confirmed_category_or_color_contradictions_abstain(incoming, candidate):
    result = BO1DuplicateRadar().classify(incoming, {"category", "color"}, candidate)
    assert result.relation == "uncertain"
    assert result.uncertain is True
    assert any("conflicts" in reason for reason in result.reasons)


def test_missing_or_unconfirmed_metadata_does_not_overstate_duplicate():
    result = BO1DuplicateRadar().classify({"category": "jacket"}, set(), _hit(0.99, color=None, confirmed=False))
    assert result.relation == "uncertain"
    assert result.uncertain is True
    assert result.compared_attributes["category"].reliable is False


def test_no_candidates_and_tie_order_are_deterministic_and_deduplicated():
    radar = BO1DuplicateRadar()
    assert radar.rank({}, set(), []) == []
    a = _hit(0.90, garment_id=UUID(int=2), confirmed=False)
    b = _hit(0.90, garment_id=UUID(int=1), confirmed=False)
    ranked = radar.rank({}, set(), [a, b, a])
    assert [item.garment.garment_id for item in ranked] == [UUID(int=1), UUID(int=2)]


def test_invalid_threshold_order_is_rejected():
    with pytest.raises(ValueError):
        BO1DuplicateRadar(probable_duplicate_at=0.8, very_similar_at=0.9)
