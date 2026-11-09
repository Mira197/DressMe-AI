import io
import json
from copy import deepcopy

import httpx
import pytest
from PIL import Image

from backend.app.planner import catalogs
from backend.app.planner.catalog import get_garments, get_outfits
from backend.app.planner.partners import validate_exports
from scripts.import_partner_catalog import import_catalog, download
from tests.test_planner_api import client, finish, request


def exports():
    garments = get_garments()
    for item in garments:
        item['image_url'] = 'https://photos.example/' + item['id'] + '.jpg'
        item['image_path'] = 'C:/private/must-not-be-used'
    return {'garments': garments}, {'outfits': get_outfits()}


def photos_client(content=None):
    if content is None:
        image = io.BytesIO()
        Image.new('RGB', (32, 32), color='white').save(image, format='JPEG')
        content = image.getvalue()
    def respond(req):
        assert 'authorization' not in req.headers
        return httpx.Response(200, content=content, headers={'content-type': 'image/jpeg'})
    return httpx.Client(transport=httpx.MockTransport(respond))


@pytest.fixture
def partner_catalog(tmp_path, monkeypatch):
    cache, output = tmp_path / 'images', tmp_path / 'partners.json'
    with photos_client() as client:
        data = import_catalog(*exports(), photo_hosts=['photos.example'], cache=cache, output=output, client=client)
    monkeypatch.setattr(catalogs, 'PARTNER_FILE', output)
    monkeypatch.setattr(catalogs, 'PARTNER_CACHE', cache)
    return data


async def test_partner_contract_catalog_photos_and_complete_plan(client, partner_catalog):
    response = await client.get('/api/planner/catalog?catalog_id=partners')
    assert response.status_code == 200
    data = response.json()
    assert data['id'] == 'partners' and data['demo'] is False
    assert not any('image_path' in item for item in data['garments'])
    assert (await client.get(data['garments'][0]['image_url'])).headers['content-type'] == 'image/jpeg'
    assert (await client.get('/api/planner/catalog/partners/images/unknown')).status_code == 404
    req = request('packing', 3)
    req['catalog_id'] = 'partners'
    job = await finish(client, req)
    assert job['status'] == 'completed' and len(job['result']['assignments']) == 3
    assert job['result']['demo'] is False


@pytest.mark.parametrize('change', ['unknown-item', 'duplicate', 'category', 'boolean', 'temperature', 'credentials'])
def test_partner_invalid_contracts_are_rejected(change):
    wardrobe, candidates = exports()
    if change == 'unknown-item':
        candidates['outfits'][0]['item_ids'].append('unknown')
    elif change == 'duplicate':
        wardrobe['garments'].append(deepcopy(wardrobe['garments'][0]))
    elif change == 'category':
        wardrobe['garments'][0]['category'] = 'unknown'
    elif change == 'boolean':
        wardrobe['garments'][0]['available'] = 'true'
    elif change == 'temperature':
        candidates['outfits'][0]['temperature_min_c'] = 59
    else:
        wardrobe['garments'][0]['image_url'] = 'https://user:secret@photos.example/image.jpg'
    with pytest.raises(ValueError):
        validate_exports(wardrobe, candidates)


@pytest.mark.parametrize('hosts,content', [(['different.example'], None), (['photos.example'], b'not-an-image')])
def test_failed_import_does_not_replace_previous_catalog(tmp_path, hosts, content):
    output = tmp_path / 'catalog.json'
    output.write_text('{"previous":true}', encoding='utf-8')
    with photos_client(content) as client, pytest.raises((ValueError, OSError)):
        import_catalog(*exports(), photo_hosts=hosts, cache=tmp_path / 'images', output=output, client=client)
    assert json.loads(output.read_text()) == {'previous': True}


def test_partner_download_limit_and_redirects():
    with httpx.Client(transport=httpx.MockTransport(lambda req: httpx.Response(200, content=b'12345'))) as client:
        with pytest.raises(ValueError, match='volumineuse'):
            download(client, 'https://api.example/export', 3)
    with httpx.Client(transport=httpx.MockTransport(lambda req: httpx.Response(302, headers={'location': 'https://other.example'}))) as client:
        with pytest.raises(httpx.HTTPError):
            download(client, 'https://api.example/export', 100)


async def test_unconfigured_partner_catalog_is_explicit(client, tmp_path, monkeypatch):
    monkeypatch.setattr(catalogs, 'PARTNER_FILE', tmp_path / 'missing.json')
    response = await client.get('/api/planner/catalog?catalog_id=partners')
    assert response.status_code == 422 and 'BO1/BO2' in response.text
