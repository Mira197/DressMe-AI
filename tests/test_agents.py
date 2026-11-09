import httpx
import pytest

from backend.app.planner.agents import AgentAction, BoundedAgent, decision_schema, compact_result


class Model:
    def __init__(self, actions):
        self.actions = iter(actions)
        self.calls = 0
    async def action(self, messages, **kwargs):
        self.calls += 1
        action = next(self.actions)
        if isinstance(action, Exception):
            raise action
        return AgentAction(**action)


async def test_agent_calls_tool_once_then_finishes():
    model = Model([{'action': 'rank_outfits'}, {'action': 'finish', 'explanation': 'Résultat vérifié.'}])
    calls, trace = [], []
    async def tool(query):
        calls.append(query)
        return {'status': 'optimal', 'assignments': []}
    result, explanation, warnings = await BoundedAgent('planning', model).run({}, 'rank_outfits', tool, trace)
    assert len(calls) == 1 and model.calls == 2
    assert explanation == 'Résultat vérifié.' and not warnings
    assert any(row['event'] == 'tool' for row in trace)


async def test_unauthorized_tool_gets_one_correction():
    model = Model([{'action': 'optimize_packing'}, {'action': 'rank_outfits'}, {'action': 'finish'}])
    calls, trace = [], []
    async def tool(query):
        calls.append(query)
        return {'status': 'optimal', 'assignments': []}
    await BoundedAgent('planning', model).run({}, 'rank_outfits', tool, trace)
    assert len(calls) == 1 and model.calls == 3
    assert len([row for row in trace if row['event'] == 'invalid_response']) == 1


async def test_invalid_repeated_decision_falls_back_explicitly():
    model = Model([{'action': 'finish'}, {'action': 'finish'}])
    trace = []
    async def tool(query):
        return {'status': 'optimal', 'assignments': []}
    result, explanation, warnings = await BoundedAgent('planning', model).run({}, 'rank_outfits', tool, trace)
    assert warnings and not explanation
    assert result['status'] == 'optimal'
    assert model.calls == 2


async def test_unknown_citation_does_not_survive():
    model = Model([{'action': 'rank_outfits'}, {'action': 'finish', 'citations': ['invented']}, {'action': 'finish'}])
    async def tool(query):
        return {'status': 'optimal', 'assignments': []}
    _, _, warnings = await BoundedAgent('planning', model).run({}, 'rank_outfits', tool, [])
    assert not warnings


async def test_unavailable_model_has_visible_warning():
    model = Model([httpx.ConnectError('offline')])
    async def tool(query):
        return {'contexts': [], 'needs_input': [], 'warnings': []}
    _, explanation, warnings = await BoundedAgent('context', model).run({}, 'collect_context', tool, [])
    assert warnings and not explanation


def test_generation_schema_limits_actions_and_grounded_citations():
    initial = decision_schema('collect_context')['properties']
    final = decision_schema('finish', ['weather-rain'])['properties']
    assert initial['action']['enum'] == ['collect_context']
    assert initial['citations']['maxItems'] == 0
    assert final['action']['enum'] == ['finish']
    assert final['query']['enum'] == ['']
    assert final['citations']['items']['enum'] == ['weather-rain']
    assert decision_schema('finish', [])['properties']['citations']['maxItems'] == 0


def test_context_prompt_deduplicates_passages_and_preserves_weather():
    source = dict(id='weather-rain', text='Conseil météo. ' * 100)
    value = compact_result({'contexts': [dict(event_id=str(i), weather={'temperature_c': 20},
                           sources=[source]) for i in range(14)]})
    assert len(value['contexts']) == 14
    assert len(value['sources']) == 1
    assert len(value['sources'][0]['text']) == 240
