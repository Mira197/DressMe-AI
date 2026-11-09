from copy import deepcopy

import pytest

from backend.app.planner.agents import AgentAction
from backend.app.planner.engine import plan, _plan
from tests.test_planner_api import client, finish, request as payload
from tests.test_planner_engine import request, contexts, event


def test_minimum_bag_suggestion_is_proven_and_preserves_constraints():
    req = request('packing', [event('a'), event('b', 1, occasion='work')], max_pieces=1)
    original = req.model_dump()
    result = plan(req, contexts(req))
    suggestion = next(item for item in result['suggestions'] if item['id'] == 'packing-limit')
    minimum = suggestion['changes']['max_pieces']
    assert minimum == 3 and suggestion['minimum_proven'] and suggestion['verified']
    assert _plan(req.model_copy(update={'max_pieces': minimum - 1}), contexts(req))['status'] == 'infeasible'
    repaired = _plan(req.model_copy(update=suggestion['changes']), contexts(req))
    assert len(repaired['assignments']) == 2
    assert req.model_dump() == original


def test_exclusion_suggestions_cover_every_activity():
    req = request('week', [event('a'), event('b', 1, occasion='dinner')], excluded_item_ids=['sneakers'])
    result = plan(req, contexts(req))
    assert result['status'] == 'infeasible'
    assert result['suggestions']
    for item in result['suggestions']:
        assert set(item['changes']) == {'excluded_item_ids'}
        repaired = _plan(req.model_copy(update=item['changes']), contexts(req))
        assert len(repaired['assignments']) == len(req.events)


@pytest.mark.parametrize('occasion,outdoor,rain', [('formal', False, 0), ('outdoor', True, 90)])
def test_diagnostics_do_not_relax_weather_or_formality(occasion, outdoor, rain):
    req = request(events=[event('a', occasion=occasion, outdoor=outdoor)], excluded_item_ids=['sneakers'])
    result = plan(req, contexts(req, rain_probability=rain))
    assert result['status'] == 'infeasible' and result['suggestions'] == []


async def test_disabled_services_and_runtime_are_explicit(client):
    job = await finish(client, payload())
    assert job['progress']['context']['status'] == 'completed'
    assert job['progress']['weather']['processed'] == 1
    assert job['progress']['rag']['status'] == 'skipped'
    assert job['progress']['vision']['status'] == 'skipped'
    assert job['progress']['optimization']['status'] == 'completed'
    assert job['runtime']['ai_enabled'] is False


async def test_progress_and_agent_decisions_are_visible_before_completion(client):
    pipeline = client.app.state.pipeline
    pipeline.settings.AI_ENABLED = True
    job = (await client.post('/api/planner/jobs', json=payload())).json()
    class Llm:
        async def action(self, messages, **kwargs):
            current = await client.app.state.store.get(job['id'])
            if kwargs['allowed_action'] == 'finish':
                assert any(item.get('event') == 'decision' for item in current['trace'])
                if current['phase'] == 'context':
                    assert current['progress']['weather']['status'] == 'completed'
                    assert current['context'][0]['sources']
                else:
                    assert current['progress']['optimization']['status'] == 'completed'
            return AgentAction(action=kwargs['allowed_action'])
    class Rag:
        def search(self, query, top_k):
            return [dict(id='r1', title='Fiche', text='Conseil de démonstration.')]
    class Visual:
        def score_outfits(self, garments, outfits, events):
            return {event['id']: {outfit['id']: 60 for outfit in outfits} for event in events}
    pipeline.llm, pipeline.rag, pipeline.visual = Llm(), Rag(), Visual()
    for stage in ('context', 'planning'):
        response = await client.post(f'/api/planner/internal/{job["id"]}/{stage}', headers={'X-DressMe-Token': 'test-token'})
        assert response.status_code == 200
    saved = (await client.get(f'/api/planner/jobs/{job["id"]}')).json()
    assert saved['status'] == 'completed'
    assert all(step['status'] == 'completed' for step in saved['progress'].values())


async def test_print_and_json_export_use_saved_selection_and_escape_user_text(client):
    req = payload()
    req['events'][0]['title'] = '<script>alert(1)</script>'
    job = await finish(client, req)
    assignment = job['result']['assignments'][0]
    chosen = assignment['options'][-1]
    response = await client.put(f'/api/planner/jobs/{job["id"]}/selection', json={
        'event_id': assignment['event_id'], 'outfit_id': chosen['outfit_id'],
    })
    assert response.status_code == 200
    response = await client.get(f'/api/planner/jobs/{job["id"]}/print')
    assert response.status_code == 200
    assert '<script>' not in response.text and '&lt;script&gt;' in response.text
    assert chosen['name'] in response.text and response.text.count('class="piece"') == len(chosen['item_ids'])
    assert "default-src 'none'" in response.headers['content-security-policy']
    exported = await client.get(f'/api/planner/jobs/{job["id"]}/export')
    assert exported.json()['result']['assignments'][0]['selected_outfit_id'] == chosen['outfit_id']
    assert 'attachment;' in exported.headers['content-disposition']
    assert 'test-token' not in exported.text


async def test_print_valise_includes_saved_checklist(client):
    job = await finish(client, payload('packing', 3))
    item = job['result']['packing_item_ids'][0]
    await client.put(f'/api/planner/jobs/{job["id"]}/packing/items/{item}', json={'packed': True})
    response = await client.get(f'/api/planner/jobs/{job["id"]}/print')
    assert 'Liste de valise' in response.text and '☑' in response.text


async def test_print_refuses_unfinished_or_impossible_jobs(client):
    job = (await client.post('/api/planner/jobs', json=payload())).json()
    assert (await client.get(f'/api/planner/jobs/{job["id"]}/print')).status_code == 409
    req = payload('packing')
    req['max_pieces'] = 1
    job = await finish(client, req)
    assert (await client.get(f'/api/planner/jobs/{job["id"]}/print')).status_code == 409


async def test_print_drops_dangerous_image_urls(client):
    job = await finish(client, payload())
    catalog = deepcopy(job['catalog'])
    for garment in catalog['garments']:
        garment['image_url'] = 'javascript:alert(1)'
    await client.app.state.store.update(job['id'], {'catalog': catalog})
    response = await client.get(f'/api/planner/jobs/{job["id"]}/print')
    assert response.status_code == 200 and 'javascript:' not in response.text
