import math

import pytest

from ai.agents.bo4_farah_smart_shopping.scoring.bo4_farah_clip_context_baseline import (
    explore_context_similarity,
)
from ai.agents.bo4_farah_smart_shopping.bo4_farah_schemas import ShoppingProduct, WardrobeItem


def product():
    return ShoppingProduct(product_id="candidate", image_path="candidate.jpg", category="outerwear")


def item(identifier, category="bottoms"):
    return WardrobeItem(product_id=identifier, image_path=identifier+".jpg", category=category)


def test_explicit_context_is_scored_separately_from_redundancy():
    vectors = {"candidate.jpg": [1.0, 0.0], "pants.jpg": [1.0, 0.0], "shoes.jpg": [0.0, 1.0]}
    result = explore_context_similarity(product(), [item("pants"), item("shoes", "footwear")],
                                         lambda path: vectors[path])
    assert result["status"] == "completed"
    assert result["evaluated_compatibility_status"] == "not_evaluated"
    assert result["evaluated_compatibility_score"] is None
    assert result["method"] == "clip_context_baseline"
    assert result["exploratory_context_similarity"] == pytest.approx(math.sqrt(0.5))
    assert [row["product_id"] for row in result["context_items"]] == ["pants", "shoes"]
    assert result['pairwise_similarities'] == [1.0, 0.0]
    assert result['mean_pairwise_similarity'] == 0.5


def test_candidate_id_excluded_before_encoding():
    result = explore_context_similarity(product(), [item('candidate')],
        lambda _: (_ for _ in ()).throw(AssertionError('Must not encode self context')))
    assert result['reason'] == 'candidate_image_in_context'


def test_context_requires_explicit_images_and_categories():
    result = explore_context_similarity(product(), [item("missing", category=None)], lambda _: [1.0, 0.0])
    assert result["status"] == "insufficient_context"
    assert result["exploratory_context_similarity"] is None


def test_context_encoder_failure_is_unavailable():
    result = explore_context_similarity(product(), [item("pants")],
                                         lambda _: (_ for _ in ()).throw(RuntimeError("offline")))
    assert result["status"] == "unavailable"
    assert result["reason"] == "clip_context_encoding_failed"


def test_repeated_categories_are_a_clarification_not_a_fashion_prohibition():
    result=explore_context_similarity(product(),[item('pants'),item('skirt')],lambda _:[1.,0.])
    assert result['status']=='completed'
    assert result['warnings']==['repeated_category:bottoms']
    assert result['evaluated_compatibility_score'] is None
