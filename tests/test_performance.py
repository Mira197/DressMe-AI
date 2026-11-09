from copy import deepcopy

import httpx
import pytest

from backend.app.planner.agents import AgentAction, BoundedAgent, OllamaClient
from backend.app.planner.performance import measure, treatment_times
from backend.app.core.config import Settings


async def test_compact_planning_retains_facts_and_sources_in_final_turn():
    calls, trace = [], []
    request = {'mode': 'packing', 'max_pieces': 7, 'excluded_item_ids': ['shoe-1'],
               'events': [{'id': 'e', 'city': 'Tunis', 'date': '2026-10-15'}]}
    sources = [{'id': 'packing', 'text': 'Conseil vérifié.'}]
    class Model:
        async def action(self, messages, **kwargs):
            calls.append(deepcopy(messages))
            return AgentAction(action='optimize_packing' if len(calls) == 1 else 'finish', citations=[])
    async def tool(query):
        return {'status': 'infeasible', 'constraints': ['limite insuffisante'], 'assignments': []}
    await BoundedAgent('planning', Model()).run(request, 'optimize_packing', tool, trace, sources)
    import json
    assert json.loads(calls[0][1]['content']) == {'mode': 'packing', 'tool': 'optimize_packing'}
    final = json.loads(calls[1][1]['content'])
    assert final['mode'] == 'packing' and final['sources'] == sources
    assert final['result']['requested_activities'] == 1
    assert final['result']['planned_activities'] == 0
    assert final['result']['packing_piece_count'] == 0
    assert final['result']['constraints'] == ['limite insuffisante']
    assert len(calls[1]) == 2
    assert len([t for t in trace if t['event'] == 'llm_attempt']) == 2


async def test_failed_llm_attempt_counted_without_double_counting_decisions():
    class Model:
        async def action(self, *args, **kwargs):
            raise httpx.ConnectError('offline')
    async def tool(query):
        return {'status': 'optimal', 'assignments': []}
    trace = []
    _, _, warnings = await BoundedAgent('planning', Model()).run({}, 'rank_outfits', tool, trace)
    assert warnings
    attempt = next(t for t in trace if t['event'] == 'llm_attempt')
    assert attempt['status'] == 'failed' and attempt['latency_seconds'] >= 0
    trace.append({'event': 'decision', 'latency_seconds': 999})
    assert treatment_times(trace)['llm'] == attempt['latency_seconds']


def test_component_failure_is_measured_and_reraised():
    trace = []
    with pytest.raises(ValueError):
        with measure(trace, 'rag'):
            raise ValueError('unavailable')
    assert trace[0]['status'] == 'failed'
    assert treatment_times(trace)['rag'] >= 0


async def test_ollama_records_only_numeric_counters(monkeypatch):
    real_client = httpx.AsyncClient
    def handler(request):
        return httpx.Response(200, json={'message': {'content': '{"action":"finish"}'},
            'eval_count': 8, 'eval_duration': 2000000000, 'load_duration': 1000000,
            'prompt_eval_count': 'invalid', 'private': 'do-not-copy'})
    monkeypatch.setattr(httpx, 'AsyncClient', lambda **kw: real_client(transport=httpx.MockTransport(handler), **kw))
    client = OllamaClient(Settings(_env_file=None))
    await client.action([], allowed_action='finish')
    assert client.last_metrics == {'eval_count': 8, 'eval_duration': 2000000000, 'load_duration': 1000000}
