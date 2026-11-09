from copy import deepcopy

from tests.test_planner_api import client, finish, request


async def test_name_persists_without_rewriting_calculated_facts(client):
    job = await finish(client, request())
    baseline = deepcopy(job)
    name = '<script>alert(1)</script> — Présentation'
    renamed = await client.put(f'/api/planner/jobs/{job["id"]}/name', json={'name': ' '+name+' '})
    assert renamed.status_code == 200
    saved = renamed.json()
    assert saved['display_name'] == name
    for key in ('request', 'result', 'catalog', 'trace', 'packed_item_ids', 'created_at'):
        assert saved[key] == baseline[key]
    await client.app.state.store.initialize()
    restored = (await client.get(f'/api/planner/jobs/{job["id"]}')).json()
    assert restored['display_name'] == name
    printed = await client.get(f'/api/planner/jobs/{job["id"]}/print')
    assert '<script>' not in printed.text and '&lt;script&gt;' in printed.text
    assert (await client.get(f'/api/planner/jobs/{job["id"]}/export')).json()['display_name'] == name


async def test_name_validation_and_unknown_plan(client):
    job = (await client.post('/api/planner/jobs', json=request())).json()
    for value in ({'name': ''}, {'name': '  '}, {'name': 'x'*101}, {'name': 'ok', 'request': {}}):
        assert (await client.put(f'/api/planner/jobs/{job["id"]}/name',json=value)).status_code == 422
    assert (await client.put('/api/planner/jobs/unknown/name',json={'name':'Cours'})).status_code == 404
