"""BO1-only Qdrant storage. Client and collection are opened explicitly."""

from __future__ import annotations

from math import isfinite, sqrt
from typing import Sequence
from uuid import UUID, uuid5

from ai.bo1_aya.bo1_aya_config import BO1Settings
from ai.bo1_aya.bo1_aya_contracts import GarmentMetadata, SimilaritySearchResult


def validated_vector(values: Sequence[float], dimension: int = 512) -> list[float]:
    """Validate a projected CLIP vector and normalize it to unit L2 length."""
    if len(values) != dimension:
        raise ValueError(f"vector must have {dimension} dimensions")
    vector = [float(value) for value in values]
    if not all(isfinite(value) for value in vector):
        raise ValueError("vector must contain only finite values")
    norm = sqrt(sum(value * value for value in vector))
    if not isfinite(norm) or norm == 0:
        raise ValueError("vector must have a finite, nonzero norm")
    return [value / norm for value in vector]


def _point_id(user_id: UUID, garment_id: UUID) -> str:
    # A different user cannot overwrite/delete an identical garment UUID.
    return str(uuid5(user_id, str(garment_id)))


class BO1QdrantService:
    """Explicit lifecycle and fixed collection; callers cannot name a collection."""

    def __init__(self, settings: BO1Settings | None = None) -> None:
        self.settings = settings or BO1Settings()
        self._client = None

    def open(self) -> BO1QdrantService:
        if self._client is not None:
            return self
        try:
            from qdrant_client import QdrantClient, models
        except ImportError as error:
            raise RuntimeError("qdrant-client is required for BO1 vector storage") from error
        if self.settings.qdrant_mode == "local":
            self.settings.qdrant_local_path.mkdir(parents=True, exist_ok=True)
            client = QdrantClient(path=str(self.settings.qdrant_local_path))
        else:
            if not self.settings.qdrant_url:
                raise ValueError("BO1_QDRANT_URL is required in server mode")
            client = QdrantClient(
                url=self.settings.qdrant_url,
                api_key=self.settings.qdrant_api_key.get_secret_value() if self.settings.qdrant_api_key else None,
            )
        try:
            name = self.settings.collection_name
            if not client.collection_exists(name):
                client.create_collection(
                    collection_name=name,
                    vectors_config=models.VectorParams(
                        size=self.settings.embedding_dimension, distance=models.Distance.COSINE
                    ),
                )
            params = client.get_collection(name).config.params.vectors
            if isinstance(params, dict) or params.size != self.settings.embedding_dimension or params.distance != models.Distance.COSINE:
                raise ValueError("BO1 collection has incompatible vector configuration")
        except Exception:
            client.close()
            raise
        self._client = client
        return self

    @property
    def client(self):
        if self._client is None:
            raise RuntimeError("BO1 Qdrant service is closed; call open() explicitly")
        return self._client

    def close(self) -> None:
        if self._client is not None:
            self._client.close()
            self._client = None

    def __enter__(self) -> BO1QdrantService:
        return self.open()

    def __exit__(self, *_: object) -> None:
        self.close()

    def index(self, user_id: UUID, garment: GarmentMetadata, embedding: Sequence[float]) -> None:
        from qdrant_client import models

        if garment.user_id != user_id:
            raise PermissionError("garment does not belong to authenticated user")
        vector = validated_vector(embedding, self.settings.embedding_dimension)
        payload = garment.model_dump(mode="json", include={
            "garment_id", "user_id", "category", "color", "style", "season", "pattern", "sleeve_length", "closure", "attribute_provenance", "image_uri"
        })
        self.client.upsert(
            collection_name=self.settings.collection_name,
            points=[models.PointStruct(id=_point_id(user_id, garment.garment_id), vector=vector, payload=payload)],
            wait=True,
        )

    def search(self, user_id: UUID, embedding: Sequence[float], limit: int = 10) -> list[SimilaritySearchResult]:
        from qdrant_client import models

        if not 1 <= limit <= 100:
            raise ValueError("limit must be between 1 and 100")
        vector = validated_vector(embedding, self.settings.embedding_dimension)
        points = self.client.query_points(
            collection_name=self.settings.collection_name,
            query=vector,
            query_filter=models.Filter(must=[models.FieldCondition(key="user_id", match=models.MatchValue(value=str(user_id)))]),
            limit=limit,
            with_payload=True,
        ).points
        results = []
        for point in points:
            garment = GarmentMetadata.model_validate(point.payload)
            results.append(SimilaritySearchResult(
                garment_id=garment.garment_id, user_id=user_id,
                score=max(-1.0, min(1.0, point.score)), metadata=garment,
            ))
        return results

    def delete(self, user_id: UUID, garment_id: UUID) -> None:
        """Delete exactly one composite ID, with an atomic Qdrant owner filter."""
        from qdrant_client import models

        self.client.delete(
            collection_name=self.settings.collection_name,
            points_selector=models.FilterSelector(filter=models.Filter(must=[
                models.HasIdCondition(has_id=[_point_id(user_id, garment_id)]),
                models.FieldCondition(key="user_id", match=models.MatchValue(value=str(user_id))),
                models.FieldCondition(key="garment_id", match=models.MatchValue(value=str(garment_id))),
            ])),
            wait=True,
        )

    def get(self, user_id: UUID, garment_id: UUID) -> tuple[GarmentMetadata, list[float]] | None:
        """Read one composite point and verify ownership before returning it."""
        points = self.client.retrieve(
            collection_name=self.settings.collection_name,
            ids=[_point_id(user_id, garment_id)], with_payload=True, with_vectors=True,
        )
        if not points:
            return None
        garment = GarmentMetadata.model_validate(points[0].payload)
        if garment.user_id != user_id or garment.garment_id != garment_id:
            raise PermissionError("stored point ownership is inconsistent")
        return garment, validated_vector(points[0].vector, self.settings.embedding_dimension)

    def update_metadata(self, user_id: UUID, garment: GarmentMetadata) -> bool:
        """Replace only this user's point payload; never change its vector."""
        from qdrant_client import models

        if garment.user_id != user_id:
            raise PermissionError("garment does not belong to authenticated user")
        if self.get(user_id, garment.garment_id) is None:
            return False
        payload = garment.model_dump(mode="json", include={
            "garment_id", "user_id", "category", "color", "style", "season", "pattern", "sleeve_length", "closure", "attribute_provenance", "image_uri"
        })
        self.client.overwrite_payload(
            collection_name=self.settings.collection_name,
            payload=payload,
            points=models.FilterSelector(filter=models.Filter(must=[
                models.HasIdCondition(has_id=[_point_id(user_id, garment.garment_id)]),
                models.FieldCondition(key="user_id", match=models.MatchValue(value=str(user_id))),
                models.FieldCondition(key="garment_id", match=models.MatchValue(value=str(garment.garment_id))),
            ])),
            wait=True,
        )
        stored = self.get(user_id, garment.garment_id)
        return stored is not None and stored[0].model_dump(mode="json", include=payload.keys()) == payload
