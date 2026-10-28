"""Recreate only the BO3 Qdrant collection with its two named vectors."""

from ai.agents.color_agent.qdrant_repository import (
    COLLECTION_NAME,
    recreate_collection,
)
from ai.rag.qdrant_client import qdrant_client


if __name__ == "__main__":
    existing_names = {
        collection.name for collection in qdrant_client.get_collections().collections
    }
    if COLLECTION_NAME in existing_names:
        print(
            f"WARNING: La collection '{COLLECTION_NAME}' sera supprimee puis recreee. "
            "Aucune autre collection ne sera modifiée."
        )
    else:
        print(
            f"INFO: La collection '{COLLECTION_NAME}' n'existe pas. "
            "Elle sera créée avec deux vecteurs nommés."
        )

    recreate_collection()
    print(
        f"SUCCESS: Collection '{COLLECTION_NAME}' recreee avec "
        "image_vector=512D et profile_vector=384D (COSINE)."
    )
