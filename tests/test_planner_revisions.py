from copy import deepcopy

import pytest

from tests.test_planner_api import client, finish, request
from tests.test_planner_engine import FixtureProvider, contexts, event, request as engine_request
from backend.app.planner.engine import plan
from backend.app.planner.catalog import get_outfits


def test_accessory_and_outfit_id_do_not_create_week_variety():
    original = deepcopy(get_outfits()[0])
    bag_variant = deepcopy(original)
    bag_variant.update(id='same-base-bag', item_ids=original['item_ids'] + ['bag'])
    renamed = deepcopy(original)
    renamed['id'] = 'same-base-other-id'
    alternative = deepcopy(original)
    alternative.update(id='different-bottom', item_ids=['shirt', 'trousers', 'sneakers'])
    provider = FixtureProvider(outfits=[original, bag_variant, renamed, alternative])
    req = engine_request('week', [event('a'), event('b', 1), event('c', 2)])
    result = plan(req, contexts(req), outfit_provider=provider)
    assert result['variety']['distinct_bases'] == 2
    assert result['variety']['reuses'] == 1
    assert result['solver']['objective_value'] == pytest.approx(3 * result['assignments'][0]['options'][0]['score'] - 15)
    provider = FixtureProvider(outfits=[original, bag_variant, renamed])
    result = plan(req, contexts(req), outfit_provider=provider)
    assert result['variety']['distinct_bases'] == 1
    assert result['variety']['reuses'] == 2
    assert result['solver']['objective_value'] == pytest.approx(3 * result['assignments'][0]['options'][0]['score'] - 30)


async def run_stages(client, identifier):
    for stage in ('context', 'planning'):
        response = await client.post(f'/api/planner/internal/{identifier}/{stage}', headers={'X-DressMe-Token': 'test-token'})
        assert response.status_code == 200, response.text
    return (await client.get(f'/api/planner/jobs/{identifier}')).json()


async def test_revision_preserves_original_and_snapshot_and_survives_restart(client):
    parent = await finish(client, request('week', 2))
    payload = deepcopy(parent['request'])
    payload['events'][0]['city'] = 'Paris'
    payload['preferred_styles'] = ['classic']
    response = await client.post(f'/api/planner/jobs/{parent["id"]}/revisions', json=payload)
    assert response.status_code == 202, response.text
    child = await run_stages(client, response.json()['id'])
    assert child['id'] != parent['id']
    assert child['revision'] == {'parent_id': parent['id'], 'root_id': parent['id'], 'number': 2,
                                 'baseline': {'request': parent['request'], 'result': parent['result']}}
    assert child['catalog'] == parent['catalog']
    assert child['request']['events'][0]['city'] == 'Paris'
    assert child['result']['status'] in ('optimal', 'feasible')
    assert (await client.get(f'/api/planner/jobs/{parent["id"]}')).json() == parent
    await client.app.state.store.initialize()
    assert (await client.get(f'/api/planner/jobs/{child["id"]}')).json() == child
    grandchild = await client.post(f'/api/planner/jobs/{child["id"]}/revisions', json=payload)
    assert grandchild.json()['revision']['number'] == 3
    assert grandchild.json()['revision']['root_id'] == parent['id']
    assert grandchild.json()['revision']['parent_id'] == child['id']


async def test_revision_checks_status_schema_scope_and_exclusions(client):
    queued = (await client.post('/api/planner/jobs', json=request())).json()
    url = f'/api/planner/jobs/{queued["id"]}/revisions'
    assert (await client.post(url, json=request())).status_code == 409
    parent = await finish(client, request())
    url = f'/api/planner/jobs/{parent["id"]}/revisions'
    assert (await client.post(url, json=request('week', 2))).status_code == 422
    assert (await client.post(url, json={**request(), 'catalog_id': 'products'})).status_code == 422
    assert (await client.post(url, json={**request(), 'excluded_item_ids': ['fake']})).status_code == 422
    assert (await client.post(url, json={**request(), 'max_pieces': 0})).status_code == 422
    assert (await client.post('/api/planner/jobs/missing/revisions', json=request())).status_code == 404


async def test_packing_revision_resets_checklist_and_freezes_baseline(client):
    parent = await finish(client, request('packing', 2))
    item = parent['result']['packing_item_ids'][0]
    checked = await client.put(f'/api/planner/jobs/{parent["id"]}/packing/items/{item}', json={'packed': True})
    parent = checked.json()
    child = (await client.post(f'/api/planner/jobs/{parent["id"]}/revisions', json=parent['request'])).json()
    assert child['packed_item_ids'] == []
    saved_baseline = deepcopy(child['revision']['baseline'])
    assignment = parent['result']['assignments'][0]
    alternate = assignment['options'][-1]
    await client.put(f'/api/planner/jobs/{parent["id"]}/selection', json={'event_id': assignment['event_id'], 'outfit_id': alternate['outfit_id']})
    child = await run_stages(client, child['id'])
    assert child['revision']['baseline'] == saved_baseline
    assert (await client.get(f'/api/planner/jobs/{parent["id"]}')).json()['packed_item_ids'] == [item]


async def test_manual_selection_refreshes_week_variety(client):
    job = await finish(client, request('week', 2))
    first, second = job['result']['assignments']
    choice = first['selected_outfit_id']
    response = await client.put(f'/api/planner/jobs/{job["id"]}/selection', json={'event_id': second['event_id'], 'outfit_id': choice})
    assert response.status_code == 200
    assert response.json()['result']['variety']['distinct_bases'] == 1
    assert response.json()['result']['variety']['reuses'] == 1
