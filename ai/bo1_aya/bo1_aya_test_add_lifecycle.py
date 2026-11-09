"""Real API + isolated SQLite/Qdrant; no CLIP or network."""
from datetime import datetime, timedelta, timezone
from uuid import UUID

from sqlalchemy import select

from ai.bo1_aya.bo1_aya_test_api import api, _png
from ai.bo1_aya.bo1_aya_models import Garment
from ai.bo1_aya.bo1_aya_test_wardrobe_storage import storage, _vector
from ai.bo1_aya.bo1_aya_contracts import GarmentMetadata
from ai.bo1_aya.bo1_aya_vector_repository import AuthenticatedUser
from uuid import uuid4
import pytest


def analyze(client):
    response = client.post('/api/bo1-aya/images/analyze', content=_png(), headers={'Content-Type': 'image/png'})
    assert response.status_code == 200
    return response.json()['analysis_id']


def test_created_existing_conflict_restored_visible(api):
    client, app = api
    def save(category='shirt'):
        return client.post(f'/api/bo1-aya/images/{analyze(client)}/confirm', json={'category': category, 'color': 'white'})
    first = save()
    assert first.status_code == 200
    assert first.json()['addition_outcome'] == 'created'
    identity = first.json()['metadata']['garment_id']
    again = save()
    assert again.status_code == 200
    assert again.json()['addition_outcome'] == 'existing'
    conflict = save('jacket')
    assert conflict.status_code == 409
    assert identity in conflict.json()['detail']
    # Simulate a completed owner deletion solely in the temporary test storage.
    database = app.state.multimodal.wardrobe.garments.database
    with database.transaction() as session:
        row = session.scalar(select(Garment).where(Garment.garment_id == UUID(identity)))
        row.deleted_at = datetime.now(timezone.utc)
    assert client.get(f'/api/bo1-aya/garments/{identity}').status_code == 404
    restored = save()
    assert restored.status_code == 200
    assert restored.json()['addition_outcome'] == 'restored'
    assert restored.json()['indexing_status'] == 'indexed'
    items = client.get('/api/bo1-aya/garments').json()['items']
    assert [item['metadata']['garment_id'] for item in items] == [identity]
    assert client.get(f'/api/bo1-aya/garments/{identity}').status_code == 200


def test_distinct_images_and_active_duplicate_do_not_block_new_item(api):
    from PIL import Image
    from io import BytesIO
    client, _ = api
    first = client.post(f'/api/bo1-aya/images/{analyze(client)}/confirm', json={'category': 'shirt'})
    assert first.status_code == 200
    duplicate = client.post(f'/api/bo1-aya/images/{analyze(client)}/confirm', json={'category': 'jacket'})
    assert duplicate.status_code == 409
    for color in ['red', 'blue']:
        data = BytesIO()
        Image.new('RGB', (12, 12), color).save(data, format='PNG')
        draft = client.post('/api/bo1-aya/images/analyze', content=data.getvalue(), headers={'Content-Type': 'image/png'})
        added = client.post(f"/api/bo1-aya/images/{draft.json()['analysis_id']}/confirm", json={'category': 'shirt'})
        assert added.status_code == 200
        assert added.json()['addition_outcome'] == 'created'
    items = client.get('/api/bo1-aya/garments').json()['items']
    assert len(items) == len({item['metadata']['garment_id'] for item in items}) == 3


def test_foreign_owner_cannot_restore_deleted_item(storage):
    database, _, garments, _, service = storage
    owner, stranger = AuthenticatedUser(uuid4()), AuthenticatedUser(uuid4())
    metadata = GarmentMetadata(user_id=owner.user_id, category='shirt')
    request = uuid4()
    service.add_analyzed(owner, request, metadata, _vector())
    with database.transaction() as session:
        session.scalar(select(Garment).where(Garment.garment_id == metadata.garment_id)).deleted_at = datetime.now(timezone.utc)
    with pytest.raises(PermissionError):
        service.add_analyzed(stranger, request, metadata, _vector())
    assert garments.get_by_request(owner, request).deleted_at is not None
