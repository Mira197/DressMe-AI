#ai/rag/qdrant_client.py
"""Explicit clients: importing AI modules never requires backend secrets."""

import os


def create_qdrant_client(url: str | None = None, api_key: str | None = None):
    from qdrant_client import QdrantClient

    return QdrantClient(url=url or os.getenv("QDRANT_URL", "http://localhost:6333"),
                        api_key=api_key or os.getenv("QDRANT_API_KEY") or None, timeout=20)


class _LazyClient:
    """Compatibility with the original manual scripts/test_qdrant.py."""

    def __init__(self):
        self._client = None

    def __getattr__(self, name):
        if self._client is None:
            self._client = create_qdrant_client()
        return getattr(self._client, name)


qdrant_client = _LazyClient()
