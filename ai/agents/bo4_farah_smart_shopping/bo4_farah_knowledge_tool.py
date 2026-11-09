"""Lazy read-only RAG boundary, fixed collection; no network at import."""
from typing import Protocol
from .bo4_farah_config import BO4_COLLECTION_NAME


class KnowledgeReader(Protocol):
    """Implementer can only retrieve; no collection administration API is exposed."""
    def retrieve(self, *, collection_name: str, query: str) -> list[dict]: ...


def knowledge_tool(request, reader: KnowledgeReader | None = None):
    if reader is None:
        return {'status': 'unavailable', 'reason': 'bo4_rag_reader_not_configured',
                'collection': BO4_COLLECTION_NAME, 'documents': []}
    return {'status': 'available', 'collection': BO4_COLLECTION_NAME,
            'documents': reader.retrieve(collection_name=BO4_COLLECTION_NAME,
                                         query=request.intent or request.product.product_id)}
