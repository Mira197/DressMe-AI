#ai/rag/qdrant_client.py
from qdrant_client import QdrantClient

from backend.app.core.config import settings


qdrant_client = QdrantClient(
    url=settings.QDRANT_URL,
    api_key=settings.QDRANT_API_KEY
)