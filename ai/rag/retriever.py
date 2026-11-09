"""Result adapter, also usable with a fake Qdrant client in tests."""


def map_search_results(points) -> list[dict]:
    result = []
    for point in points:
        payload = point.payload or {}
        result.append({"id": payload.get("source_id", str(point.id)), "chunk_id": str(point.id),
                       "title": payload.get("title", ""), "text": payload.get("text", ""),
                       "score": float(point.score), "source": payload.get("source", ""),
                       "categories": payload.get("categories", []),
                       "review_status": payload.get("review_status", "human_review_pending")})
    return result
