import sys
sys.path.insert(0, 'd:/5emeesprit/PI/DressMe-AI')
from ai.rag.qdrant_client import qdrant_client

col = qdrant_client.get_collection('dressme_garments_bo2')
print('Vector size:', col.config.params.vectors.size)
print('Distance:', col.config.params.vectors.distance)
print('Points count:', col.points_count)
print('Status:', col.status)

if col.payload_schema:
    print('=== Indexed Payload Fields ===')
    for field, schema in col.payload_schema.items():
        print(f'  {field}: {schema}')

records, _ = qdrant_client.scroll(
    collection_name='dressme_garments_bo2',
    limit=5,
    with_payload=True,
    with_vectors=False
)
print('=== Sample Payload Records ===')
for r in records:
    print('ID:', r.id, '| Payload:', r.payload)

with_url = 0
without_url = 0
records_all, _ = qdrant_client.scroll(
    collection_name='dressme_garments_bo2',
    limit=200,
    with_payload=['image_url'],
    with_vectors=False
)
for r in records_all:
    if r.payload and r.payload.get('image_url'):
        with_url += 1
    else:
        without_url += 1
print('With image_url:', with_url, '| Without:', without_url)
