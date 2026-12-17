import sys
import os
sys.path.insert(0, os.path.abspath("."))

from ai.rag.qdrant_client import qdrant_client

res, _ = qdrant_client.scroll(
    collection_name="dressme_garments_bo2",
    limit=500,
    with_payload=True,
    with_vectors=False
)

for p in res:
    name = p.payload.get("name", "")
    if "Benetton" in name or "Dunk" in name:
        print(f"ID={p.id}: {name} [{p.payload.get('category')}, {p.payload.get('color')}]")
