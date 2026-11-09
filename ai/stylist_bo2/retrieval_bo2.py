"""BO2 — Garment Retrieval & Multi-Collection Search module for Personalized AI Stylist.

Supports three configurable retrieval modes:
  - 'production' : Queries 'dressme_garments_bo2' (919 items)
  - 'pilot_v2'   : Queries 'dressme_garments_pilot_v2_bo2' (96 items)
  - 'hybrid'     : Queries both collections, merges, deduplicates, and ranks candidates

Uses thread-safe, request-isolated ContextVar (ACTIVE_CATALOG_MODE) with fallback
to function parameters, avoiding unsafe global monkey-patching.
"""

import contextvars
import logging
from typing import Any, Dict, List, Optional
import torch
from qdrant_client.http import models

from ai.rag.qdrant_client import qdrant_client
from ai.vision.clip_model import get_clip_model, get_clip_processor, get_device

logger = logging.getLogger("retrieval_bo2")

PROD_COLLECTION = "dressme_garments_bo2"
PILOT_V2_COLLECTION = "dressme_garments_pilot_v2_bo2"
PILOT_V3_COLLECTION = "dressme_garments_pilot_v3_bo2"
DEFAULT_CATALOG_MODE = "production"
VALID_CATALOG_MODES = {"production", "pilot_v2", "pilot_v3", "hybrid"}

# Retained for legacy backward compatibility
COLLECTION_NAME = PROD_COLLECTION

# ContextVar for thread-safe, async-safe, request-isolated catalog mode
ACTIVE_CATALOG_MODE: contextvars.ContextVar[str] = contextvars.ContextVar(
    "ACTIVE_CATALOG_MODE", default=DEFAULT_CATALOG_MODE
)


def set_active_catalog_mode_bo2(mode: str) -> None:
    """Set the active catalog mode for the current request / context."""
    cleaned = (mode or "").strip().lower()
    if cleaned not in VALID_CATALOG_MODES:
        raise ValueError(
            f"Invalid catalog mode '{mode}'. Expected one of: {sorted(VALID_CATALOG_MODES)}"
        )
    ACTIVE_CATALOG_MODE.set(cleaned)
    logger.debug(f"Active catalog mode set to: '{cleaned}'")


def get_active_catalog_mode_bo2() -> str:
    """Retrieve the active catalog mode from the current context."""
    return ACTIVE_CATALOG_MODE.get()


def encode_text_bo2(text: str) -> List[float]:
    """Generate a normalized 512-dimensional CLIP embedding for a text query.

    Reuses the shared CLIP model and processor from ai.vision.clip_model to ensure
    text embeddings live in the exact same latent space as garment image embeddings.
    """
    if not text or not text.strip():
        raise ValueError("Text query cannot be empty")

    processor = get_clip_processor()
    model = get_clip_model()
    device = get_device()

    inputs = processor(text=[text.strip()], return_tensors="pt", padding=True)
    inputs = {name: tensor.to(device) for name, tensor in inputs.items()}

    with torch.inference_mode():
        text_features = model.get_text_features(**inputs)
        if hasattr(text_features, "pooler_output"):
            tensor = text_features.pooler_output
        elif isinstance(text_features, torch.Tensor):
            tensor = text_features
        else:
            tensor = text_features[0]
        embedding = torch.nn.functional.normalize(tensor, p=2, dim=-1)

    return embedding[0].detach().cpu().tolist()


def _expand_season_values(season: str) -> List[str]:
    """Map a target season to compatible string values in Qdrant's indexed `season` field.

    Qdrant collections (Production, Pilot V1, V2, V3) index `season` (singular string)
    as a keyword field. Pilot catalogs store compound values such as 'Fall/Winter',
    'Spring/Summer', and 'All season', while Production stores single seasons ('Fall',
    'Winter', 'Spring', 'Summer').
    Expanding the requested season to compatible values ensures MatchAny operates on
    the indexed `season` field with zero 400 errors and full cross-catalog compatibility.
    """
    s_lower = season.lower().strip()
    if s_lower in ("all season", "all", "any", ""):
        return []

    compatible = {"All season", "All Season", "all season"}
    if "fall" in s_lower or "autumn" in s_lower:
        compatible.update(["Fall", "Autumn", "Fall/Winter"])
    if "winter" in s_lower:
        compatible.update(["Winter", "Fall/Winter"])
    if "spring" in s_lower:
        compatible.update(["Spring", "Spring/Summer"])
    if "summer" in s_lower:
        compatible.update(["Summer", "Spring/Summer"])

    return sorted(compatible)


def _build_qdrant_filter(
    category: Optional[str] = None,
    gender: Optional[str] = None,
    season: Optional[str] = None,
    usage: Optional[str] = None
) -> Optional[models.Filter]:
    """Construct standard Qdrant payload filters using indexed fields.

    Uses the keyword-indexed `season` field with MatchAny over expanded compatible
    seasons (e.g. ['All season', 'Fall', 'Fall/Winter'] for Fall).
    Gender filtering matches both the specified gender, minor variants ('Woman'/'Women'),
    and 'Unisex' garments.
    """
    must_conditions = []
    if category:
        must_conditions.append(
            models.FieldCondition(
                key="category",
                match=models.MatchValue(value=category.lower())
            )
        )
    if gender:
        g_lower = gender.lower().strip()
        if g_lower in ("women", "woman"):
            gender_candidates = ["Women", "Woman", "Unisex"]
        elif g_lower in ("men", "man"):
            gender_candidates = ["Men", "Man", "Unisex"]
        else:
            gender_candidates = [gender, "Unisex"]
        must_conditions.append(
            models.FieldCondition(
                key="gender",
                match=models.MatchAny(any=gender_candidates)
            )
        )
    if season:
        comp_seasons = _expand_season_values(season)
        if comp_seasons:
            must_conditions.append(
                models.FieldCondition(
                    key="season",
                    match=models.MatchAny(any=comp_seasons)
                )
            )
    if usage:
        must_conditions.append(
            models.FieldCondition(
                key="usage",
                match=models.MatchValue(value=usage)
            )
        )
    return models.Filter(must=must_conditions) if must_conditions else None


def _search_single_collection(
    collection_name: str,
    query_vector: Optional[List[float]],
    qdrant_filter: Optional[models.Filter],
    limit: int = 5,
    score_threshold: Optional[float] = None,
    with_vectors: bool = False
) -> List[Dict[str, Any]]:
    """Execute vector query or scroll on a single Qdrant collection."""
    try:
        if query_vector is not None:
            res = qdrant_client.query_points(
                collection_name=collection_name,
                query=query_vector,
                query_filter=qdrant_filter,
                limit=limit,
                score_threshold=score_threshold,
                with_vectors=with_vectors
            )
            return [
                {
                    "garment_id": hit.id,
                    "score": round(float(hit.score), 4),
                    "vector": hit.vector if with_vectors else None,
                    "source_collection": collection_name,
                    **(hit.payload or {})
                }
                for hit in res.points
            ]
        else:
            records, _ = qdrant_client.scroll(
                collection_name=collection_name,
                scroll_filter=qdrant_filter,
                limit=limit,
                with_payload=True,
                with_vectors=with_vectors
            )
            return [
                {
                    "garment_id": rec.id,
                    "score": 1.0,
                    "vector": rec.vector if with_vectors else None,
                    "source_collection": collection_name,
                    **(rec.payload or {})
                }
                for rec in records
            ]
    except Exception as e:
        logger.warning(f"Error querying collection '{collection_name}': {e}")
        return []


def _deduplicate_and_merge_hits(
    hits_prod: List[Dict[str, Any]],
    hits_pilot: List[Dict[str, Any]],
    limit: int
) -> List[Dict[str, Any]]:
    """Merge candidates from Production and Pilot V2 with intelligent deduplication.

    Deduplication strategy:
    1. Check exact garment_id match.
    2. Check (source_dataset, original_id) match when metadata contains external IDs.
    3. If duplicate exists, prefer Pilot V2 record (which has audited, clean metadata)
       while retaining the maximum retrieval score.
    4. Sort composite candidates by score descending and return Top-limit items.
    """
    merged: Dict[str, Dict[str, Any]] = {}

    def get_dedup_key(item: Dict[str, Any]) -> str:
        gid = item.get("garment_id")
        orig_id = item.get("original_id")
        src = item.get("source_dataset")
        if orig_id and src:
            return f"ext:{src}:{orig_id}"
        return f"gid:{gid}"

    # First add Pilot V2 hits (clean metadata priority)
    for hit in hits_pilot:
        key = get_dedup_key(hit)
        merged[key] = dict(hit)

    # Merge Production hits
    for hit in hits_prod:
        key = get_dedup_key(hit)
        if key in merged:
            # Duplicate found: preserve Pilot V2 metadata, but take higher score if prod was higher
            existing = merged[key]
            if hit.get("score", 0.0) > existing.get("score", 0.0):
                existing["score"] = hit["score"]
        else:
            merged[key] = dict(hit)

    # Sort by score descending
    all_hits = list(merged.values())
    all_hits.sort(key=lambda x: x.get("score", 0.0), reverse=True)
    return all_hits[:limit]


def search_garments_bo2(
    query_text: Optional[str] = None,
    query_vector: Optional[List[float]] = None,
    category: Optional[str] = None,
    gender: Optional[str] = None,
    season: Optional[str] = None,
    usage: Optional[str] = None,
    limit: int = 5,
    score_threshold: Optional[float] = None,
    with_vectors: bool = False,
    catalog_mode: Optional[str] = None
) -> List[Dict[str, Any]]:
    """Search garments in Qdrant collections by vector similarity and metadata filters.

    Supports three catalog modes:
      - 'production' : Searches PROD_COLLECTION ('dressme_garments_bo2')
      - 'pilot_v2'   : Searches PILOT_V2_COLLECTION ('dressme_garments_pilot_v2_bo2')
      - 'hybrid'     : Searches both collections, merges and deduplicates results
    """
    mode = (catalog_mode or ACTIVE_CATALOG_MODE.get() or DEFAULT_CATALOG_MODE).strip().lower()
    if mode not in VALID_CATALOG_MODES:
        logger.warning(f"Unknown catalog mode '{mode}', falling back to '{DEFAULT_CATALOG_MODE}'")
        mode = DEFAULT_CATALOG_MODE

    if query_vector is None and query_text and query_text.strip():
        query_vector = encode_text_bo2(query_text.strip())

    qdrant_filter = _build_qdrant_filter(
        category=category,
        gender=gender,
        season=season,
        usage=usage
    )

    if mode == "production":
        return _search_single_collection(
            collection_name=PROD_COLLECTION,
            query_vector=query_vector,
            qdrant_filter=qdrant_filter,
            limit=limit,
            score_threshold=score_threshold,
            with_vectors=with_vectors
        )
    elif mode == "pilot_v2":
        return _search_single_collection(
            collection_name=PILOT_V2_COLLECTION,
            query_vector=query_vector,
            qdrant_filter=qdrant_filter,
            limit=limit,
            score_threshold=score_threshold,
            with_vectors=with_vectors
        )
    elif mode == "pilot_v3":
        return _search_single_collection(
            collection_name=PILOT_V3_COLLECTION,
            query_vector=query_vector,
            qdrant_filter=qdrant_filter,
            limit=limit,
            score_threshold=score_threshold,
            with_vectors=with_vectors
        )
    elif mode == "hybrid":
        # In hybrid mode, retrieve candidates from both collections
        hits_prod = _search_single_collection(
            collection_name=PROD_COLLECTION,
            query_vector=query_vector,
            qdrant_filter=qdrant_filter,
            limit=limit,
            score_threshold=score_threshold,
            with_vectors=with_vectors
        )
        hits_pilot = _search_single_collection(
            collection_name=PILOT_V2_COLLECTION,
            query_vector=query_vector,
            qdrant_filter=qdrant_filter,
            limit=limit,
            score_threshold=score_threshold,
            with_vectors=with_vectors
        )

        # Merge and deduplicate
        merged = _deduplicate_and_merge_hits(hits_prod, hits_pilot, limit=limit)
        return merged

    return []


def get_garment_by_id_bo2(
    garment_id: int,
    catalog_mode: Optional[str] = None
) -> Optional[Dict[str, Any]]:
    """Retrieve a single garment record by its ID, checking relevant collections."""
    mode = (catalog_mode or ACTIVE_CATALOG_MODE.get() or DEFAULT_CATALOG_MODE).strip().lower()

    collections_to_search = []
    if mode == "pilot_v3":
        collections_to_search = [PILOT_V3_COLLECTION, PILOT_V2_COLLECTION, PROD_COLLECTION]
    elif mode == "pilot_v2":
        collections_to_search = [PILOT_V2_COLLECTION, PILOT_V3_COLLECTION, PROD_COLLECTION]
    elif mode == "hybrid":
        collections_to_search = [PILOT_V3_COLLECTION, PILOT_V2_COLLECTION, PROD_COLLECTION]
    else:
        collections_to_search = [PROD_COLLECTION, PILOT_V3_COLLECTION, PILOT_V2_COLLECTION]

    for col in collections_to_search:
        try:
            points = qdrant_client.retrieve(
                collection_name=col,
                ids=[garment_id],
                with_payload=True,
                with_vectors=True
            )
            if points:
                pt = points[0]
                return {
                    "garment_id": pt.id,
                    "vector": pt.vector,
                    "source_collection": col,
                    **(pt.payload or {})
                }
        except Exception as e:
            logger.debug(f"Could not retrieve garment {garment_id} from '{col}': {e}")

    return None
