"""Exploratory CLIP similarity between a candidate and an explicit outfit context.

This is not a compatibility model. It averages normalized image embeddings for
the selected context items and reports the candidate-to-context cosine only.
"""
from collections.abc import Callable, Sequence
import math
from pathlib import Path
import hashlib
from collections import Counter

from .bo4_farah_redundancy import cosine_similarity, validate_embedding
from ..bo4_farah_schemas import ShoppingProduct, WardrobeItem


def explore_context_similarity(
    candidate: ShoppingProduct,
    context_items: Sequence[WardrobeItem] | None,
    encoder: Callable[[str], Sequence[float]] | None,
) -> dict:
    """Return a provenance-rich exploratory result without a validated score."""
    base = {
        "product_id": candidate.product_id,
        "status": "not_evaluated",
        "score": None,
        "evaluated_compatibility_status": "not_evaluated",
        "evaluated_compatibility_score": None,
        "method": "clip_context_baseline",
        "method_version": "mean_unit_embeddings_cosine_v1",
        "exploratory_context_similarity": None,
        "context_items": [],
        "warnings": [],
        "limitations": [
            "exploratory_visual_similarity_not_compatibility",
            "no_specialized_model_calibration",
            "equal_mean_aggregation_can_bias_toward_dominant_visual_features",
        ],
    }
    if not context_items:
        base.update(status="insufficient_context", reason="outfit_context_required")
        return base
    if encoder is None:
        base.update(status="unavailable", reason="clip_encoder_unavailable")
        return base
    if len({item.product_id for item in context_items}) != len(context_items):
        base.update(status="insufficient_context", reason="duplicate_outfit_context_item")
        return base
    # An aggregate containing the candidate itself produces a misleading result.
    # Check IDs and real bytes; fake encoders may use non-existent test paths.
    def digest(path):
        if path is None or not Path(path).is_file():
            return None
        from ..data.bo4_farah_polyvore_parquet_inspector import _local
        with _local(path).open('rb') as stream:
            return hashlib.file_digest(stream, 'sha256').hexdigest()
    candidate_hash = digest(candidate.image_path)
    if any(item.product_id == candidate.product_id or
           (candidate_hash is not None and digest(item.image_path) == candidate_hash)
           for item in context_items):
        base.update(status='insufficient_context', reason='candidate_image_in_context')
        return base
    if any(item.image_path is None or item.category is None for item in context_items):
        base.update(status="insufficient_context", reason="context_images_and_categories_required")
        return base
    base['warnings'] = [f'repeated_category:{category}' for category,count in
                        Counter(item.category for item in context_items).items() if count > 1]
    try:
        candidate_vector = validate_embedding(encoder(candidate.image_path), expected_dimension=None)
        context_vectors = []
        for item in context_items:
            vector = validate_embedding(encoder(item.image_path), expected_dimension=len(candidate_vector))
            scale = max(abs(value) for value in vector)
            scaled = [value / scale for value in vector]
            norm = math.hypot(*scaled)
            context_vectors.append(tuple(value / norm for value in scaled))
        context = tuple(math.fsum(vector[index] for vector in context_vectors) / len(context_vectors)
                        for index in range(len(candidate_vector)))
        score = cosine_similarity(candidate_vector, context)
        pairwise = [cosine_similarity(candidate_vector, vector) for vector in context_vectors]
    except (OSError, RuntimeError, ValueError) as error:
        base.update(status="unavailable", reason="clip_context_encoding_failed",
                    error_type=type(error).__name__)
        return base
    base.update(
        status="completed",
        exploratory_context_similarity=score,
        context_items=[{
            "product_id": item.product_id,
            "category": item.category,
            "image_reference": item.image_reference,
        } for item in context_items],
        embedding_dimension=len(candidate_vector),
        pairwise_similarities=pairwise,
        mean_pairwise_similarity=math.fsum(pairwise) / len(pairwise),
    )
    return base
