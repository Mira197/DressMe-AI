from datetime import date, timedelta

import httpx
import pytest

from backend.app.core.config import Settings
from backend.app.main import create_app
from backend.app.planner.agents import AgentAction
from backend.app.planner.weather import WeatherNeedsInput


def request(mode='event', count=1):
    return dict(mode=mode, events=[dict(id=f'e{i}', title=f'Activité {i}',
        date=(date.today() + timedelta(days=i)).isoformat(), city='Tunis', occasion='university',
        manual_weather=dict(temperature_c=22, rain_probability=0, wind_kph=5)) for i in range(count)],
        preferred_styles=['casual'], excluded_item_ids=[], max_pieces=8)


@pytest.fixture
async def client(tmp_path):
    config = Settings(DATABASE_URL=f'sqlite+aiosqlite:///{tmp_path / "jobs.db"}',
                      AI_ENABLED=False, INTERNAL_API_TOKEN='test-token', PLANNER_EXECUTOR='direct')
    app = create_app(config, dispatch_enabled=False)
    async with app.router.lifespan_context(app):
        async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url='http://test') as client:
            client.app = app
            yield client


async def finish(client, payload):
    response = await client.post('/api/planner/jobs', json=payload)
    assert response.status_code == 202, response.text
    job_id = response.json()['id']
    headers = {'X-DressMe-Token': 'test-token'}
    for stage in ('context', 'planning'):
        response = await client.post(f'/api/planner/internal/{job_id}/{stage}', headers=headers)
        assert response.status_code == 200, response.text
    return (await client.get(f'/api/planner/jobs/{job_id}')).json()


@pytest.mark.parametrize('mode,count', [('event', 1), ('week', 7), ('packing', 3)])
async def test_complete_modes_and_persistence(client, mode, count):
    job = await finish(client, request(mode, count))
    assert job['status'] == 'completed', job
    assert len(job['result']['assignments']) == count
    assert job['result']['status'] in ('optimal', 'feasible')
    assert all(c['weather']['source'] == 'manual' for c in job['result']['contexts'])
    history = (await client.get('/api/planner/jobs')).json()['jobs']
    assert any(row['id'] == job['id'] for row in history)
    await client.app.state.store.initialize()
    persisted = (await client.get('/api/planner/jobs/' + job['id'])).json()
    assert persisted['result'] == job['result']


async def test_unknown_exclusion_and_schema_validation(client):
    payload = request()
    payload['excluded_item_ids'] = ['unknown']
    assert (await client.post('/api/planner/jobs', json=payload)).status_code == 422
    payload = request()
    payload['events'][0]['manual_weather']['temperature_c'] = 100
    assert (await client.post('/api/planner/jobs', json=payload)).status_code == 422
    assert (await client.get('/api/planner/jobs/missing')).status_code == 404


async def test_internal_token_required(client):
    job = (await client.post('/api/planner/jobs', json=request())).json()
    assert (await client.post(f'/api/planner/internal/{job["id"]}/context')).status_code == 401
    assert (await client.post(f'/api/planner/internal/{job["id"]}/context', headers={'X-DressMe-Token': 'wrong'})).status_code == 401


async def test_weather_failure_requests_input(client):
    class NoWeather:
        async def for_event(self, event):
            raise WeatherNeedsInput('Saisissez une météo manuelle.')
    client.app.state.pipeline.weather = NoWeather()
    payload = request()
    payload['events'][0].pop('manual_weather')
    job = await finish(client, payload)
    assert job['status'] == 'needs_input'
    assert job['needs_input'][0]['event_id'] == 'e0'
    assert job['result'] is None


async def test_manual_selection_survives_reload_and_is_not_optimal(client):
    job = await finish(client, request('week', 2))
    assignment = job['result']['assignments'][0]
    alternate = next(o for o in assignment['options'] if o['outfit_id'] != assignment['selected_outfit_id'])
    response = await client.put(f'/api/planner/jobs/{job["id"]}/selection', json={'event_id': assignment['event_id'], 'outfit_id': alternate['outfit_id']})
    assert response.status_code == 200, response.text
    saved = (await client.get(f'/api/planner/jobs/{job["id"]}')).json()
    assert saved['result']['assignments'][0]['selected_outfit_id'] == alternate['outfit_id']
    assert saved['result']['manual_selection']
    assert saved['result']['status'] == 'feasible'
    assert saved['result']['solver']['status'] == 'MANUAL_SELECTION'
    assert (await client.put(f'/api/planner/jobs/{job["id"]}/selection', json={'event_id': 'e0', 'outfit_id': 'unknown'})).status_code == 422


async def test_impossible_packing_has_no_fabricated_result(client):
    payload = request('packing', 3)
    payload['max_pieces'] = 1
    job = await finish(client, payload)
    assert job['status'] == 'completed'
    assert job['result']['status'] == 'infeasible'
    assert not job['result']['packing_item_ids']
    assert not job['result']['assignments']


async def test_restart_marks_interrupted_job_failed(client):
    job = (await client.post('/api/planner/jobs', json=request())).json()
    await client.app.state.store.initialize()
    restored = (await client.get(f'/api/planner/jobs/{job["id"]}')).json()
    assert restored['status'] == 'failed'
    assert 'redémarrage' in restored['error']


async def test_duplicate_stage_is_idempotent(client):
    job = await finish(client, request())
    response = await client.post(f'/api/planner/internal/{job["id"]}/context', headers={'X-DressMe-Token': 'test-token'})
    assert response.json()['status'] == 'completed'
    restored = (await client.get(f'/api/planner/jobs/{job["id"]}')).json()
    assert restored['trace'] == job['trace']


async def test_visual_preferences_and_workflow_trace(client):
    class Llm:
        def __init__(self):
            self.actions = iter(['collect_context', 'finish', 'rank_outfits', 'finish'])
        async def action(self, messages, **kwargs):
            return AgentAction(action=next(self.actions))
    class Rag:
        def search(self, query, top_k):
            return []
    class Visual:
        def score_outfits(self, garments, outfits, events):
            assert events[0]['preferred_styles'] == ['casual']
            return {e['id']: {o['id']: 60 for o in outfits} for e in events}
    pipeline = client.app.state.pipeline
    pipeline.settings.AI_ENABLED = True
    pipeline.llm, pipeline.rag, pipeline.visual = Llm(), Rag(), Visual()
    job = (await client.post('/api/planner/jobs', json=request())).json()
    headers = {'X-DressMe-Token': 'test-token', 'X-n8n-execution-id': '42'}
    for stage in ('context', 'planning'):
        response = await client.post(f'/api/planner/internal/{job["id"]}/{stage}', headers=headers)
        assert response.status_code == 200
    saved = (await client.get(f'/api/planner/jobs/{job["id"]}')).json()
    assert saved['status'] == 'completed'
    assert saved['result']['assignments'][0]['options'][0]['scores']['visual'] == 60
    assert any(t.get('execution_id') == '42' for t in saved['trace'])
