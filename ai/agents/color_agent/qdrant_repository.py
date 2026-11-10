"""Qdrant persistence and retrieval for BO3 color profiles."""

from typing import Any

from qdrant_client.models import Distance, PointStruct, VectorParams

from ai.agents.color_agent.image_profile_encoder import encode_image_profile
from ai.agents.color_agent.profile_encoder import encode_profile
from ai.rag.qdrant_client import qdrant_client


COLLECTION_NAME = "bo3_color_profiles"
IMAGE_VECTOR_NAME = "image_vector"
PROFILE_VECTOR_NAME = "profile_vector"
IMAGE_VECTOR_SIZE = 512
PROFILE_VECTOR_SIZE = 384


def _payload_from_row(row: dict[str, Any]) -> dict[str, Any]:
    return {
        "dataset_id": int(row["id"]),
        "gender": str(row["gender"]),
        "age_group": str(row["age_group"]),
        "skin_tone": str(row["skin_tone"]),
        "undertone": str(row["undertone"]),
        "hair_color": str(row["hair_color"]),
        "eye_color": str(row["eye_color"]),
        "style_preference": str(row["style_preference"]),
        "recommended_colors": row["recommended_colors"],
        "skin_tone_description": str(row["skin_tone_description"]),
    }


def build_color_profile_point(row: dict[str, Any]) -> PointStruct:
    image_vector = encode_image_profile(row["image_original"])
    profile_vector = encode_profile(row)
    if len(image_vector) != IMAGE_VECTOR_SIZE:
        raise ValueError(f"image_vector must have {IMAGE_VECTOR_SIZE} dimensions")
    if len(profile_vector) != PROFILE_VECTOR_SIZE:
        raise ValueError(f"profile_vector must have {PROFILE_VECTOR_SIZE} dimensions")

    return PointStruct(
        id=int(row["id"]),
        vector={
            IMAGE_VECTOR_NAME: image_vector,
            PROFILE_VECTOR_NAME: profile_vector,
        },
        payload=_payload_from_row(row),
    )


def upsert_color_profile(row: dict[str, Any]) -> None:
    """Encode and upsert one BO3 dataset row."""
    qdrant_client.upsert(
        collection_name=COLLECTION_NAME,
        points=[build_color_profile_point(row)],
    )


def upsert_color_profiles(rows: list[dict[str, Any]]) -> None:
    """Encode and upsert a batch of BO3 dataset rows."""
    if rows:
        qdrant_client.upsert(
            collection_name=COLLECTION_NAME,
            points=[build_color_profile_point(row) for row in rows],
        )


def _search(vector_name: str, vector: list[float], limit: int):
    if hasattr(qdrant_client, "query_points"):
        response = qdrant_client.query_points(
            collection_name=COLLECTION_NAME,
            query=vector,
            using=vector_name,
            limit=limit,
            with_payload=True,
        )
        return response.points

    return qdrant_client.search(
        collection_name=COLLECTION_NAME,
        query_vector=(vector_name, vector),
        limit=limit,
        with_payload=True,
    )


def search_by_profile(row: dict[str, Any], limit: int = 5):
    """Find profiles closest to a row's SentenceTransformer embedding."""
    return _search(PROFILE_VECTOR_NAME, encode_profile(row), limit)


def search_by_image(image, limit: int = 5):
    """Find profiles closest to a PIL image's CLIP embedding."""
    return _search(IMAGE_VECTOR_NAME, encode_image_profile(image), limit)


def recreate_collection() -> None:
    """Delete and recreate only the BO3 collection with named vectors."""
    existing_names = {
        collection.name for collection in qdrant_client.get_collections().collections
    }
    if COLLECTION_NAME in existing_names:
        qdrant_client.delete_collection(collection_name=COLLECTION_NAME)

    qdrant_client.create_collection(
        collection_name=COLLECTION_NAME,
        vectors_config={
            IMAGE_VECTOR_NAME: VectorParams(
                size=IMAGE_VECTOR_SIZE,
                distance=Distance.COSINE,
            ),
            PROFILE_VECTOR_NAME: VectorParams(
                size=PROFILE_VECTOR_SIZE,
                distance=Distance.COSINE,
            ),
        },
    )