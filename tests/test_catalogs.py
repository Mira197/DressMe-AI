import hashlib
import json
from pathlib import Path

import pytest

from backend.app.planner import catalogs
from tests.test_planner_api import client, finish, request


@pytest.fixture
def product_cache(tmp_path, monkeypatch):
    data = json.loads(catalogs.PRODUCT_FILE.read_text(encoding='utf-8'))
    cache = tmp_path/'images'
    cache.mkdir()
    for garment in data['garments']:
        garment.pop('image_origin', None)  # This fixture deliberately uses fake JPEGs.
        content = ('test-photo-'+garment['source_id']).encode()
        (cache/(garment['source_id']+'.jpg')).write_bytes(content)
        garment['image_sha256'] = hashlib.sha256(content).hexdigest()
        garment['image_url'] = '/api/planner/catalog/images/'+garment['id']+'?sha256='+garment['image_sha256']
    path = tmp_path/'products.json'
    path.write_text(json.dumps(data),encoding='utf-8')
    monkeypatch.setattr(catalogs,'CACHE',cache)
    monkeypatch.setattr(catalogs,'PRODUCT_FILE',path)
    return data


async def test_catalog_choice_and_asset_allowlist(client, product_cache):
    catalog = (await client.get('/api/planner/catalog?catalog_id=products')).json()
    assert len(catalog['garments'])==34 and len(catalog['outfits'])==53
    assert all(c['available'] for c in catalog['choices'])
    garment = catalog['garments'][0]
    response = await client.get(garment['image_url'])
    assert response.status_code==200 and response.headers['content-type']=='image/jpeg'
    assert (await client.get('/api/planner/catalog/images/not-a-garment')).status_code==404
    assert (await client.get('/api/planner/catalog/images/'+garment['id']+'?sha256='+'0'*64)).status_code==404
    assert (await client.get('/api/planner/catalog?catalog_id=private-path')).status_code==422
    assert not any('image_path' in g for g in catalog['garments'])


@pytest.mark.parametrize('mode,count',[('event',1),('week',3),('packing',3)])
async def test_products_cover_all_modes(client, product_cache, mode, count):
    payload=request(mode,count)
    payload.update(catalog_id='products',max_pieces=3)
    job=await finish(client,payload)
    assert job['status']=='completed' and job['result']['status']=='optimal'
    assert len(job['result']['assignments'])==count
    known={g['id'] for g in job['catalog']['garments']}
    for assignment in job['result']['assignments']:
        assert all(set(o['item_ids']) <= known for o in assignment['options'])
    if mode=='packing':
        assert len(job['result']['packing_item_ids'])<=3


async def test_exclusions_are_scoped_to_selected_catalog(client, product_cache):
    payload=request()
    payload.update(catalog_id='products',excluded_item_ids=['sneakers'])
    assert (await client.post('/api/planner/jobs',json=payload)).status_code==422
    payload['excluded_item_ids']=[g['id'] for g in product_cache['garments'] if g['category']=='shoes']
    job=await finish(client,payload)
    assert job['result']['status']=='infeasible'
    payload=request()
    payload['catalog_id']='unknown'
    assert (await client.post('/api/planner/jobs',json=payload)).status_code==422


async def test_job_snapshot_survives_catalog_edits(client, product_cache):
    payload=request()
    payload['catalog_id']='products'
    job=(await client.post('/api/planner/jobs',json=payload)).json()
    product_cache['garments'][0]['name']='Changed later'
    product_cache['outfits']=[]
    catalogs.PRODUCT_FILE.write_text(json.dumps(product_cache),encoding='utf-8')
    headers={'X-DressMe-Token':'test-token'}
    for stage in ('context','planning'):
        await client.post(f'/api/planner/internal/{job["id"]}/{stage}',headers=headers)
    saved=(await client.get('/api/planner/jobs/'+job['id'])).json()
    assert saved['status']=='completed'
    assert saved['catalog']['garments'][0]['name']!='Changed later'
    assert len(saved['catalog']['outfits'])==53
    assert saved['result']['assignments']


async def test_missing_or_changed_photos_are_explicit(client, product_cache):
    garment=product_cache['garments'][0]
    (catalogs.CACHE/(garment['source_id']+'.jpg')).write_bytes(b'changed')
    response=await client.get('/api/planner/catalog')
    products=next(c for c in response.json()['choices'] if c['id']=='products')
    assert not products['available'] and products['reason']
    assert (await client.get(garment['image_url'])).status_code==404
    payload=request()
    payload['catalog_id']='products'
    assert (await client.post('/api/planner/jobs',json=payload)).status_code==422


async def test_legacy_job_still_uses_original_demo(client):
    legacy=await client.app.state.store.create(request())
    restored=(await client.get('/api/planner/jobs/'+legacy['id'])).json()
    assert restored['catalog']['id']=='demo'
    assert len(restored['catalog']['outfits'])==12
