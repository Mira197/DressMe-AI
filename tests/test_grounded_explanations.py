import json

import httpx
import pytest

from backend.app.core.config import Settings
from backend.app.planner.agents import OllamaClient, decision_schema
from backend.app.planner.explanations import allowed_explanations


@pytest.mark.parametrize('sources', [('manual',), ('open-meteo',), ('manual', 'open-meteo')])
def test_context_explanations_distinguish_real_provenance(sources):
    result = {'contexts': [{'weather': {'source': source}, 'sources': []} for source in sources]}
    texts = allowed_explanations('context', {}, result)
    assert all(text.endswith('.') and len(text) <= 200 for text in texts)
    if sources == ('manual',):
        assert all('manuellement' in text and 'prévision' not in text for text in texts)
    elif sources == ('open-meteo',):
        assert all('Open-Meteo' in text and 'manuell' not in text for text in texts)
    else:
        assert all('prévisions' in text and 'manuellement' in text for text in texts)


@pytest.mark.parametrize('status', ['infeasible', 'unknown'])
def test_no_bag_or_activity_coverage_claim_when_no_valid_solution(status):
    texts = allowed_explanations('planning', {'mode': 'packing'}, {'status': status, 'assignments': []})
    assert all('Aucune solution' in text or 'n’a pas abouti' in text for text in texts)
    assert all('valise contient' not in text and 'sont couverts' not in text for text in texts)


def test_plan_b_summary_uses_common_bag_not_baseline():
    result = {'status': 'optimal', 'packing_item_ids': list('abcdef'),
              'assignments': [{'selected_outfit_id': 'o'} for _ in range(3)],
              'plan_b': {'covered_pairs': 9, 'total_pairs': 9,
                         'baseline': {'packing_item_ids': list('abc')}}}
    texts = allowed_explanations('planning', {'mode': 'packing'}, result)
    assert all('6 pièces pour 3 activités' in text for text in texts)
    assert any('9/9' in text for text in texts)
    assert all(len(text) <= 200 for text in texts)


@pytest.mark.parametrize('reply', ['Une tenue légère est prévue.', ''])
async def test_real_client_rejects_unapproved_explanation_even_if_json_valid(monkeypatch, reply):
    real_client = httpx.AsyncClient
    def handler(request):
        payload = json.loads(request.content)
        assert payload['format']['properties']['explanation']['enum'] == ['Une activité est planifiée.']
        return httpx.Response(200, json={'message': {'content': json.dumps({'action': 'finish', 'explanation': reply})}})
    monkeypatch.setattr(httpx, 'AsyncClient', lambda **kw: real_client(transport=httpx.MockTransport(handler), **kw))
    with pytest.raises(ValueError, match='formulations factuelles'):
        await OllamaClient(Settings(_env_file=None)).action([], allowed_action='finish',
            explanations=['Une activité est planifiée.'])


def test_grounded_schema_requires_explanation():
    schema = decision_schema('finish', [], ['Une activité est planifiée.'])
    assert 'explanation' in schema['required']
    assert schema['properties']['explanation']['enum'] == ['Une activité est planifiée.']
