"""Qdrant-backed RAG. Missing models/services are errors, never synthetic answers."""

import os
from pathlib import Path

from ai.rag.embeddings import E5Embedder, EMBEDDING_DIMENSION
from ai.rag.ingestion import CORPUS_ID, DEFAULT_CORPUS, chunk_cards, load_cards
from ai.rag.qdrant_client import create_qdrant_client
from ai.rag.retriever import map_search_results


class RagUnavailableError(RuntimeError):
    pass


class RagService:
    def __init__(self, qdrant_url: str | None = None,
                 collection: str = "dressme_knowledge_windows", api_key: str | None = None,
                 corpus_path: str | Path = DEFAULT_CORPUS, embedder=None, client=None):
        self.qdrant_url = qdrant_url or os.getenv("QDRANT_URL", "http://localhost:6333")
        self.collection = collection
        self.api_key = api_key
        self.corpus_path = Path(corpus_path)
        self.embedder = embedder if embedder is not None else E5Embedder()
        self._client = client

    @property
    def client(self):
        if self._client is None:
            self._client = create_qdrant_client(self.qdrant_url, self.api_key)
        return self._client

    def _collection_for(self, strategy: str) -> str:
        base = self.collection
        for suffix in ("_windows", "_paragraphs"):
            if base.endswith(suffix):
                base = base[:-len(suffix)]
                break
        return f"{base}_{strategy}"

    def index_corpus(self, strategy: str = "windows") -> dict:
        from qdrant_client import models

        if strategy not in {"windows", "paragraphs"}:
            raise ValueError("Unknown chunk strategy")
        target = self._collection_for(strategy)
        try:
            cards = load_cards(self.corpus_path)
            chunks = chunk_cards(cards, self.embedder.tokenizer, strategy)
            vectors = self.embedder.encode([chunk["text"] for chunk in chunks], kind="passage")
            if not self.client.collection_exists(target):
                self.client.create_collection(target, vectors_config=models.VectorParams(
                    size=EMBEDDING_DIMENSION, distance=models.Distance.COSINE))
            else:
                config = self.client.get_collection(target).config.params.vectors
                if getattr(config, "size", None) != EMBEDDING_DIMENSION:
                    raise ValueError("Existing collection is not a 384-dimensional E5 collection")
            self.client.delete(target, points_selector=models.FilterSelector(filter=models.Filter(must=[
                models.FieldCondition(key="corpus_id", match=models.MatchValue(value=CORPUS_ID))
            ])), wait=True)
            self.client.upsert(target, points=[models.PointStruct(id=chunk["id"], vector=vector, payload=chunk)
                for chunk, vector in zip(chunks, vectors, strict=True)], wait=True)
            self.collection = target
            return {"collection": target, "strategy": strategy, "documents": len(cards),
                    "chunks": len(chunks), "dimensions": EMBEDDING_DIMENSION,
                    "model": self.embedder.model_name, "review_status": "human_review_pending"}
        except Exception as exc:
            raise RagUnavailableError(f"Indexation RAG impossible ({type(exc).__name__}). Vérifier Qdrant et le modèle E5.") from exc

    def search(self, query: str, top_k: int = 5, categories: list[str] | None = None) -> list[dict]:
        from qdrant_client import models

        if not query.strip():
            raise ValueError("La recherche ne peut pas être vide")
        if not 1 <= top_k <= 20:
            raise ValueError("top_k doit être compris entre 1 et 20")
        try:
            if not self.client.collection_exists(self.collection):
                raise RuntimeError("Corpus absent. Exécuter python scripts/prepare_ai.py --rag-only")
            vector = self.embedder.encode([query], kind="query")[0]
            conditions = [models.FieldCondition(key="corpus_id", match=models.MatchValue(value=CORPUS_ID))]
            if categories:
                conditions.append(models.FieldCondition(key="categories", match=models.MatchAny(any=categories)))
            response = self.client.query_points(collection_name=self.collection, query=vector, limit=top_k,
                query_filter=models.Filter(must=conditions), with_payload=True, with_vectors=False)
            return map_search_results(response.points)
        except Exception as exc:
            raise RagUnavailableError(f"Recherche RAG indisponible ({type(exc).__name__}). Vérifier Qdrant, E5 et l'indexation.") from exc
