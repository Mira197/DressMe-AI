from copy import deepcopy
from itertools import product

import pytest
from pydantic import ValidationError

from backend.app.planner import engine
from backend.app.planner.agents import compact_result
from backend.app.planner.schemas import PlannerRequest
from tests.test_planner_api import client, finish, request
from tests.test_planner_engine import FixtureProvider, contexts, event, request as engine_request, TimedOutSolver


def scenarios(events, cold=8, rain=20):
    return [dict(id=identifier, label=label, weather_by_event={e['id']: dict(temperature_c=temp, rain_probability=wet, wind_kph=20) for e in events})
            for identifier, label, temp, wet in [('cold', 'Temps plus froid', cold, 0), ('rain', 'Temps pluvieux', rain, 80)]]


def payload(count=2):
    data = request('packing', count)
    for activity in data['events']:
        activity['occasion'] = 'work'
    data['packing_scenarios'] = scenarios(data['events'])
    return data


def chosen_items(assignments):
    return {item for a in assignments for o in a['options'] if o['outfit_id'] == a['selected_outfit_id'] for item in o['item_ids']}


def test_one_shared_bag_covers_every_activity_in_every_scenario():
    req = PlannerRequest.model_validate(payload())
    result = engine.plan(req, contexts(req, temperature_c=22))
    assert result['status'] == 'optimal'
    detail = result['plan_b']
    assert detail['covered_pairs'] == detail['total_pairs'] == 6
    assert detail['baseline']['status'] == 'optimal'
    assert len(detail['baseline']['packing_item_ids']) == 3
    assert len(result['packing_item_ids']) == 6
    assert detail['piece_delta'] == 3
    assert detail['additional_item_ids']
    union = set()
    for scenario in detail['scenarios']:
        assert len(scenario['assignments']) == 2
        union |= chosen_items(scenario['assignments'])
        assert all(set(o['item_ids']) <= set(result['packing_item_ids']) for a in scenario['assignments'] for o in a['options'])
    assert union == set(result['packing_item_ids'])
    assert result['assignments'] == detail['scenarios'][0]['assignments']
    assert detail['baseline']['covered_pairs'] < detail['total_pairs']
    assert detail['source'] == 'manual_simulations'


def test_robust_bag_matches_exhaustive_minimum_and_score_tiebreak():
    # Deliberately tiny, nontrivial fixture: warm and cold choices share different pieces.
    outfits = FixtureProvider().outfits
    provider = FixtureProvider(outfits=[outfits[i] for i in (0, 1, 3, 11)])
    req = PlannerRequest.model_validate(payload(1))
    result = engine.plan(req, contexts(req, temperature_c=22), wardrobe_provider=provider, outfit_provider=provider)
    garments = {g['id']: g for g in provider.get_garments()}
    candidate_sets = []
    for scenario in result['plan_b']['scenarios']:
        weather = scenario['weather_by_event'][req.events[0].id]
        candidate_sets.append([engine._score(o, req.events[0], weather, req.preferred_styles, None) for o in provider.outfits
            if not engine._blocked(o, req.events[0], weather, garments, set())
            and o['temperature_min_c'] <= weather['temperature_c'] <= o['temperature_max_c']])
    expected = max((-len({i for o in combo for i in o['item_ids']}), round(sum(o['score'] for o in combo), 2)) for combo in product(*candidate_sets))
    assert (-len(result['packing_item_ids']), result['solver']['objective_value']) == expected


def test_cap_failure_preserves_nominal_comparison_but_no_robust_assignments():
    req = PlannerRequest.model_validate({**payload(), 'max_pieces': 3})
    result = engine.plan(req, contexts(req, temperature_c=22))
    assert result['status'] == 'infeasible'
    assert result['assignments'] == result['packing_item_ids'] == []
    assert result['plan_b']['baseline']['status'] == 'optimal'
    assert all(not scenario['assignments'] for scenario in result['plan_b']['scenarios'])
    assert result['plan_b']['covered_pairs'] == 0
    assert next(s for s in result['suggestions'] if s['id'] == 'packing-limit')['changes']['max_pieces'] == 6


@pytest.mark.parametrize('change', ['outdoor_rain', 'extreme_cold', 'formal', 'excluded', 'unavailable'])
def test_impossible_scenarios_do_not_relax_constraints(change):
    data = payload(1)
    provider = FixtureProvider()
    if change == 'outdoor_rain':
        data['events'][0]['outdoor'] = True
    elif change == 'extreme_cold':
        data['packing_scenarios'][0]['weather_by_event']['e0']['temperature_c'] = -20
    elif change == 'formal':
        data['events'][0]['occasion'] = 'formal'
    elif change == 'excluded':
        data['excluded_item_ids'] = ['sneakers']
    else:
        next(g for g in provider.garments if g['id'] == 'sneakers')['available'] = False
    req = PlannerRequest.model_validate(data)
    result = engine.plan(req, contexts(req, temperature_c=22), wardrobe_provider=provider, outfit_provider=provider)
    assert result['status'] == 'infeasible'
    assert not result['packing_item_ids']
    assert any(not row['admissible_count'] for s in result['plan_b']['scenarios'] for row in s['availability'])
    if change == 'outdoor_rain':
        assert any('imperméable' in c for c in result['constraints'])
        assert not result['suggestions']


@pytest.mark.parametrize('invalid', ['wrong_mode', 'one_scenario', 'duplicate', 'reserved', 'missing_event', 'unknown_event', 'invalid_weather', 'extra_field'])
def test_scenario_contract_is_strict(invalid):
    data = payload(1)
    if invalid == 'wrong_mode':
        data['mode'] = 'event'
    elif invalid == 'one_scenario':
        data['packing_scenarios'].pop()
    elif invalid == 'duplicate':
        data['packing_scenarios'][1]['id'] = 'cold'
    elif invalid == 'reserved':
        data['packing_scenarios'][0]['id'] = 'primary'
    elif invalid == 'missing_event':
        data['packing_scenarios'][0]['weather_by_event'] = {}
    elif invalid == 'unknown_event':
        data['packing_scenarios'][0]['weather_by_event']['wrong'] = dict(temperature_c=15, rain_probability=0, wind_kph=10)
    elif invalid == 'invalid_weather':
        data['packing_scenarios'][0]['weather_by_event']['e0']['temperature_c'] = float('nan')
    else:
        data['packing_scenarios'][0]['probability'] = 0.8
    with pytest.raises(ValidationError):
        PlannerRequest.model_validate(data)


def test_timeout_does_not_claim_impossibility(monkeypatch):
    monkeypatch.setattr(engine, '_solver', lambda seconds: TimedOutSolver())
    req = PlannerRequest.model_validate(payload())
    result = engine.plan(req, contexts(req, temperature_c=22))
    assert result['status'] == 'unknown'
    assert result['plan_b']['baseline']['status'] == 'unknown'
    assert result['plan_b']['covered_pairs'] == 0


def test_llm_receives_simulation_and_coverage_facts():
    req = PlannerRequest.model_validate(payload())
    result = compact_result(engine.plan(req, contexts(req, temperature_c=22)))
    assert result['plan_b']['coverage_scope'] == 'listed_scenarios_only'
    assert len(result['plan_b']['scenarios']) == 3
    assert result['plan_b']['covered_pairs'] == 6


async def test_api_selection_checklist_export_revision_and_persistence(client):
    job = await finish(client, payload())
    assert job['status'] == 'completed'
    result = job['result']
    assert result['plan_b']['covered_pairs'] == 6
    assert any(t.get('event') == 'robust_packing' for t in job['trace'])
    assert any(t.get('agent') == 'planning' and t.get('prompt_version') == 'v6' for t in job['trace'])
    item = result['packing_item_ids'][0]
    await client.put(f'/api/planner/jobs/{job["id"]}/packing/items/{item}', json={'packed': True})
    scenario = result['plan_b']['scenarios'][2]
    assignment = scenario['assignments'][0]
    option = next(o for o in assignment['options'] if o['outfit_id'] != assignment['selected_outfit_id'])
    body = {'event_id': assignment['event_id'], 'outfit_id': option['outfit_id'], 'scenario_id': scenario['id']}
    response = await client.put(f'/api/planner/jobs/{job["id"]}/selection', json=body)
    assert response.status_code == 200, response.text
    saved = response.json()
    assert saved['result']['status'] == 'feasible'
    assert saved['packed_item_ids'] == [item]
    assert saved['result']['plan_b']['scenarios'][2]['assignments'][0]['selected_outfit_id'] == option['outfit_id']
    assert saved['result']['plan_b']['baseline'] == result['plan_b']['baseline']
    assert (await client.put(f'/api/planner/jobs/{job["id"]}/selection', json={**body, 'scenario_id': 'fake'})).status_code == 422
    assert (await client.put(f'/api/planner/jobs/{job["id"]}/selection', json={**body, 'outfit_id': 'fake'})).status_code == 422
    primary = saved['result']['assignments'][0]
    saved = (await client.put(f'/api/planner/jobs/{job["id"]}/selection', json={'event_id': primary['event_id'], 'outfit_id': primary['options'][-1]['outfit_id']})).json()
    assert saved['result']['assignments'] == saved['result']['plan_b']['scenarios'][0]['assignments']
    exported = await client.get(f'/api/planner/jobs/{job["id"]}/export')
    assert exported.json() == saved
    printed = await client.get(f'/api/planner/jobs/{job["id"]}/print')
    assert 'Valise Plan B' in printed.text and 'Temps plus froid' in printed.text and 'Temps pluvieux' in printed.text
    await client.app.state.store.initialize()
    assert (await client.get(f'/api/planner/jobs/{job["id"]}')).json() == saved
    revision = await client.post(f'/api/planner/jobs/{job["id"]}/revisions', json=saved['request'])
    assert revision.status_code == 202
    assert revision.json()['request']['packing_scenarios'] == saved['request']['packing_scenarios']
    assert not revision.json()['packed_item_ids']


async def test_scenario_text_is_escaped_in_print(client):
    data = payload(1)
    data['packing_scenarios'][0]['label'] = '<script>alert(1)</script>'
    job = await finish(client, data)
    printed = await client.get(f'/api/planner/jobs/{job["id"]}/print')
    assert '<script>' not in printed.text
    assert '&lt;script&gt;' in printed.text


async def test_nominal_comparison_cannot_be_used_as_shared_bag(client):
    job = await finish(client, {**payload(1), 'max_pieces': 3})
    assert job['result']['status'] == 'infeasible'
    baseline = job['result']['plan_b']['baseline']
    assert baseline['status'] == 'optimal'
    assert (await client.get(f'/api/planner/jobs/{job["id"]}/print')).status_code == 409
    assert (await client.put(f'/api/planner/jobs/{job["id"]}/packing/items/{baseline["packing_item_ids"][0]}', json={'packed': True})).status_code == 409
    assignment = baseline['assignments'][0]
    assert (await client.put(f'/api/planner/jobs/{job["id"]}/selection', json={'event_id': assignment['event_id'], 'outfit_id': assignment['selected_outfit_id']})).status_code == 422
