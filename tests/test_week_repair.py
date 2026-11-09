from copy import deepcopy
from itertools import product

from tests.test_planner_api import client, finish, request
from tests.test_planner_revisions import run_stages


async def test_repair_minimum_changes_and_original_preserved(client):
    parent = await finish(client, request('week', 3))
    original = deepcopy(parent)
    # Pick an exclusion for which a complete repair is possible.
    first = parent['result']['assignments'][0]
    chosen = next(o for o in first['options'] if o['outfit_id'] == first['selected_outfit_id'])
    item = next(i for i in chosen['item_ids'] if all(any(i not in o['item_ids'] for o in a['options']) for a in parent['result']['assignments']))
    response = await client.post(f"/api/planner/jobs/{parent['id']}/repair", json=dict(unavailable_item_ids=[item], locked_event_ids=[]))
    assert response.status_code == 202, response.text
    child = await run_stages(client, response.json()['id'])
    result = child['result']
    assert result['status'] == 'optimal', child
    baseline = {a['event_id']: a['selected_outfit_id'] for a in parent['result']['assignments']}
    minimum = min(sum(o['outfit_id'] != baseline[a['event_id']] for a, o in zip(result['assignments'], combination)) for combination in product(*(a['options'] for a in result['assignments'])))
    assert len(result['repair']['changes']) == minimum
    assert all(item not in o['item_ids'] for a in result['assignments'] for o in a['options'])
    assert result['contexts'] == parent['result']['contexts']
    assert (await client.get(f"/api/planner/jobs/{parent['id']}")).json() == original
    await client.app.state.store.initialize()
    assert (await client.get(f"/api/planner/jobs/{child['id']}")).json()['result'] == result


async def test_repair_locks_conflict_and_validation(client):
    parent = await finish(client, request('week', 2))
    first = parent['result']['assignments'][0]
    chosen = next(o for o in first['options'] if o['outfit_id'] == first['selected_outfit_id'])
    path = f"/api/planner/jobs/{parent['id']}/repair"
    assert (await client.post(path, json=dict(locked_event_ids=['unknown']))).status_code == 422
    response = await client.post(path, json=dict(locked_event_ids=[first['event_id']]))
    child = await run_stages(client, response.json()['id'])
    assignment = child['result']['assignments'][0]
    assert assignment['selected_outfit_id'] == first['selected_outfit_id']
    assert len(assignment['options']) == 1
    response = await client.post(path, json=dict(unavailable_item_ids=[chosen['item_ids'][0]], locked_event_ids=[first['event_id']]))
    conflict = await run_stages(client, response.json()['id'])
    assert conflict['result']['status'] == 'infeasible'
    assert not conflict['result']['assignments']
    assert not conflict['result'].get('suggestions')
    event = await finish(client, request())
    assert (await client.post(f"/api/planner/jobs/{event['id']}/repair", json={})).status_code == 409
