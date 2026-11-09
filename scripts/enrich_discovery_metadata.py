"""Refresh article types and gender labels for indexed Ashraq products, without re-encoding.

Run with the API stopped so local Qdrant storage is owned by this process only.
"""
import json
from urllib.parse import urlencode
from urllib.request import urlopen

from qdrant_client import QdrantClient
from backend.app.services.discovery import STORE_DIR, COLLECTION


def main():
    client = QdrantClient(path=str(STORE_DIR))
    try:
        count = client.count(COLLECTION, exact=True).count
        points, _ = client.scroll(COLLECTION, limit=max(count, 1), with_vectors=False)
        remaining = {point.payload['source_id']: point.id for point in points
                     if point.payload.get('source') == 'ashraq/fashion-product-images-small'
                     and point.payload.get('source_id')}
        offset = 0
        updated = 0
        while remaining:
            params = urlencode(dict(dataset='ashraq/fashion-product-images-small', config='default',
                                    split='train', offset=offset, length=100))
            with urlopen(f'https://datasets-server.huggingface.co/rows?{params}', timeout=30) as response:
                page = json.load(response)['rows']
            if not page:
                break
            for entry in page:
                row = entry['row']
                identity = remaining.pop(str(row['id']), None)
                if identity is not None:
                    client.set_payload(COLLECTION, payload={'article_type': row['articleType'],
                                                           'gender': row.get('gender', '')}, points=[identity])
                    updated += 1
            offset += len(page)
        print(f'Updated catalogue metadata: {updated}; unavailable: {len(remaining)}', flush=True)
    finally:
        client.close()


if __name__ == '__main__':
    main()
