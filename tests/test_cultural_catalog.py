from copy import deepcopy

import pytest

from backend.app.planner import catalogs
from backend.app.planner.schemas import PlannerRequest
from backend.app.planner.engine import _blocked
from tests.test_planner_api import client, finish, request
from tests.test_catalogs import product_cache


@pytest.mark.parametrize('occasion',['eid','ramadan','wedding','henna','graduation','sport','beach'])
async def test_new_occasions_have_complete_admissible_candidates(client,product_cache,occasion):
    payload=request(); payload['catalog_id']='products'
    payload['events'][0]['occasion']=occasion
    payload['events'][0]['manual_weather']['temperature_c']=25 if occasion=='beach' else 22
    payload['preferred_styles']=['traditional'] if occasion in ('eid','ramadan','henna') else []
    job=await finish(client,payload)
    assert job['status']=='completed'
    assert job['result']['status']=='optimal'
    known={g['id']:g for g in job['catalog']['garments']}
    options=job['result']['assignments'][0]['options']
    assert options and all(set(o['item_ids']) <= known.keys() for o in options)
    if occasion in ('wedding','henna'):
        candidates={o['id']:o for o in job['catalog']['outfits']}
        assert all(candidates[o['outfit_id']]['formal_appropriate'] for o in options)
        assert not any('hf-22706' in o['item_ids'] or 'hf-9396' in o['item_ids'] for o in options)


async def test_generated_assets_are_labelled_and_served_as_png(client):
    catalog=(await client.get('/api/planner/catalog?catalog_id=products')).json()
    generated=[g for g in catalog['garments'] if g.get('image_origin')=='generated_illustration']
    assert len(generated)==4
    for garment in generated:
        assert 'illustration IA' in garment['name']
        response=await client.get(garment['image_url'])
        assert response.status_code==200
        assert response.headers['content-type']=='image/png'
        assert response.content.startswith(b'\x89PNG\r\n\x1a\n')
    assert len({g['id'] for g in catalog['garments']})==len(catalog['garments'])


def test_ceremonies_do_not_bypass_the_formal_guard():
    catalog=catalogs.get_catalog('products')
    outfit=deepcopy(next(o for o in catalog['outfits'] if o['id']=='tn-teal'))
    outfit['formal_appropriate']=False
    for occasion in ('wedding','henna'):
        payload=request(); payload['events'][0]['occasion']=occasion
        event=PlannerRequest.model_validate(payload).events[0]
        reason=_blocked(outfit,event,dict(temperature_c=22,rain_probability=0,wind_kph=5),
                        {g['id']:g for g in catalog['garments']},set())
        assert 'formelle' in reason
