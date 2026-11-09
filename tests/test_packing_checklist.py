import asyncio

import pytest

from tests.test_planner_api import client, finish, request


def endpoint(job, item):
    return f'/api/planner/jobs/{job["id"]}/packing/items/{item}'


async def test_checklist_persists_without_changing_solver_or_plan(client):
    job = await finish(client, request('packing', 3))
    item = job['result']['packing_item_ids'][0]
    assert job['packed_item_ids'] == []
    response = await client.put(endpoint(job, item), json={'packed': True})
    assert response.status_code == 200, response.text
    assert response.json()['packed_item_ids'] == [item]
    assert response.json()['result'] == job['result']
    # Setting a state twice is idempotent; no duplicate IDs can be stored.
    assert (await client.put(endpoint(job, item), json={'packed': True})).json()['packed_item_ids'] == [item]
    await client.app.state.store.initialize()
    saved = (await client.get(f'/api/planner/jobs/{job["id"]}')).json()
    assert saved['packed_item_ids'] == [item]
    assert saved['result'] == job['result']
    history = (await client.get('/api/planner/jobs')).json()['jobs']
    assert next(row for row in history if row['id'] == job['id'])['packed_item_ids'] == [item]
    assert (await client.put(endpoint(job, item), json={'packed': False})).json()['packed_item_ids'] == []


async def test_concurrent_distinct_items_merge_and_selection_preserves_checklist(client):
    job = await finish(client, request('packing', 3))
    items = job['result']['packing_item_ids'][:2]
    assert len(items) == 2
    responses = await asyncio.gather(*(client.put(endpoint(job, item), json={'packed': True}) for item in items))
    assert all(response.status_code == 200 for response in responses)
    assignment = job['result']['assignments'][0]
    response = await client.put(f'/api/planner/jobs/{job["id"]}/selection', json={
        'event_id': assignment['event_id'], 'outfit_id': assignment['selected_outfit_id'],
    })
    assert response.status_code == 200
    assert set(response.json()['packed_item_ids']) == set(items)


@pytest.mark.parametrize('mode,status', [('event', 'completed'), ('week', 'completed'), ('packing', 'queued')])
async def test_reject_checklist_when_no_completed_packing(client, mode, status):
    payload = request(mode)
    job = await finish(client, payload) if status == 'completed' else (await client.post('/api/planner/jobs', json=payload)).json()
    response = await client.put(endpoint(job, 'tshirt-white'), json={'packed': True})
    assert response.status_code == 409


async def test_impossible_valise_cannot_be_checked(client):
    payload = request('packing', 3)
    payload['max_pieces'] = 1
    job = await finish(client, payload)
    assert job['result']['status'] == 'infeasible'
    assert (await client.put(endpoint(job, 'tshirt-white'), json={'packed': True})).status_code == 409


async def test_only_computed_packing_items_are_accepted(client):
    job = await finish(client, request('packing', 3))
    assert (await client.put(endpoint(job, 'unknown'), json={'packed': True})).status_code == 422
    saved = (await client.get(f'/api/planner/jobs/{job["id"]}')).json()
    assert saved['packed_item_ids'] == []
    assert saved['result'] == job['result']
    assert (await client.put('/api/planner/jobs/missing/packing/items/unknown', json={'packed': True})).status_code == 404


@pytest.mark.parametrize('state', [{'packed': 'false'}, {'packed': 1}, {}, {'packed': True, 'other': 'value'}])
async def test_strict_checklist_input(client, state):
    job = await finish(client, request('packing'))
    item = job['result']['packing_item_ids'][0]
    assert (await client.put(endpoint(job, item), json=state)).status_code == 422


async def test_legacy_jobs_default_to_an_empty_checklist(client):
    job = await finish(client, request('packing'))
    async with client.app.state.store.sessions.begin() as session:
        from backend.app.planner.store import PlannerJob
        row = await session.get(PlannerJob, job['id'])
        payload = dict(row.payload)
        payload.pop('packed_item_ids')
        row.payload = payload
    restored = (await client.get(f'/api/planner/jobs/{job["id"]}')).json()
    assert restored['packed_item_ids'] == []
    item = restored['result']['packing_item_ids'][0]
    assert (await client.put(endpoint(restored, item), json={'packed': True})).json()['packed_item_ids'] == [item]
