"""Actual LangGraph with injected synthetic LLM/tools; no remote inference."""
import builtins
import json
import shutil
import socket
import uuid

import pytest

from ai.agents.bo4_farah_smart_shopping.bo4_farah_agent import BO4FarahAgent
from ai.agents.bo4_farah_smart_shopping.bo4_farah_schemas import ShoppingRequest
from ai.agents.bo4_farah_smart_shopping.bo4_farah_wardrobe_tool import LocalWardrobeProvider
from ai.agents.bo4_farah_smart_shopping.bo4_farah_knowledge_tool import knowledge_tool
from ai.agents.bo4_farah_smart_shopping.data.bo4_farah_dataset_validator import BO4_ROOT


class FakeModel:
    def __init__(self, turns):
        self.turns, self.index, self.received = turns, 0, []

    def bind_tools(self, schemas):
        self.schemas = schemas
        return self

    def invoke(self, messages):
        from langchain_core.messages import AIMessage
        self.received.append(messages)
        names = self.turns[min(self.index, len(self.turns)-1)]
        self.index += 1
        return AIMessage(content='synthetic test only', tool_calls=[
            {'name': name, 'args': {}, 'id': f'call-{self.index}-{i}'} for i, name in enumerate(names)])


def request(price='20', budget='30', wardrobe=None):
    return ShoppingRequest.model_validate({'user_id': 'synthetic-user', 'product': {
        'product_id': 'synthetic-product', 'price': price, 'currency': 'TND'},
        'budget': {'budget': budget, 'currency': 'TND'}, 'wardrobe_items': wardrobe})


@pytest.fixture(autouse=True)
def block_network(monkeypatch):
    monkeypatch.setenv('LANGSMITH_TRACING', 'false')
    monkeypatch.setenv('LANGCHAIN_TRACING_V2', 'false')
    def blocked(*a, **k):
        raise AssertionError('Network prohibited during tests')
    monkeypatch.setattr(socket, 'create_connection', blocked)
    monkeypatch.setattr(socket.socket, 'connect', blocked)


def test_multiple_tools_and_unavailable_models():
    names = ['bo4_farah_wardrobe', 'bo4_farah_budget', 'bo4_farah_redundancy',
             'bo4_farah_compatibility', 'bo4_farah_knowledge']
    model = FakeModel([names, []])
    result = BO4FarahAgent(model=model).run(request())
    assert [r['tool_name'] for r in result['tool_results']] == names
    assert result['tool_results'][3]['result']['score'] is None
    assert result['tool_results'][3]['result']['status'] == 'not_evaluated'
    assert result['tool_results'][2]['result']['status'] == 'unavailable'
    assert result['tool_results'][4]['result']['status'] == 'unavailable'
    assert result['decision']['recommendation'] == 'insufficient_information'
    assert result['decision']['confidence'] is None
    assert any(m.type == 'tool' for m in model.received[1])


@pytest.mark.parametrize('price,budget,expected', [('10','20','insufficient_information'), ('30','20','skip')])
def test_one_tool_budget_and_policy(price, budget, expected):
    result = BO4FarahAgent(model=FakeModel([['bo4_farah_budget'], []])).run(request(price, budget))
    assert len(result['tool_results']) == 1
    assert result['decision']['recommendation'] == expected


def test_iteration_limit():
    result = BO4FarahAgent(model=FakeModel([['bo4_farah_budget']]), max_iterations=2).run(request())
    assert result['iterations'] == 2
    assert result['stop_reason'] == 'iteration_limit'


def test_tool_failure_and_unknown_tool():
    def fail(r, o):
        raise RuntimeError('Synthetic failure')
    result = BO4FarahAgent(model=FakeModel([['bo4_farah_budget', 'unknown'], []]),
                          tool_overrides={'bo4_farah_budget': fail}).run(request())
    assert len(result['errors']) == 2
    assert result['decision']['recommendation'] == 'insufficient_information'


def test_missing_llm_is_not_autonomy():
    result = BO4FarahAgent().run(request())
    assert result['autonomy_status'] == 'unavailable'
    assert result['tool_results'] == []
    assert result['stop_reason'] == 'llm_not_configured'


def test_local_wardrobe_read_only_and_scoped():
    folder = BO4_ROOT / ('bo4_farah_test_wardrobe_'+uuid.uuid4().hex)
    folder.mkdir()
    try:
        path = folder / 'bo4_farah_wardrobe.json'
        path.write_text(json.dumps({'synthetic-user': [{'product_id': 'synthetic-shirt', 'category': 'tops'}]}))
        original = path.read_bytes()
        provider = LocalWardrobeProvider(path)
        result = BO4FarahAgent(model=FakeModel([['bo4_farah_wardrobe'], ['bo4_farah_compatibility'], []]),
                              wardrobe_provider=provider).run(request())
        assert result['tool_results'][0]['result']['items'][0]['product_id'] == 'synthetic-shirt'
        assert path.read_bytes() == original
        assert provider.read('absent') is None
        with pytest.raises(ValueError):
            LocalWardrobeProvider(BO4_ROOT.parent/'bo4_farah_outside.json')
    finally:
        shutil.rmtree(folder)


def test_knowledge_collection_is_fixed():
    class Reader:
        def retrieve(self, *, collection_name, query):
            assert collection_name == 'dressme_bo4_farah_shopping_knowledge'
            return []
    assert knowledge_tool(request(), Reader())['status'] == 'available'


def test_model_cannot_override_final_recommendation():
    from langchain_core.messages import AIMessage
    class IncorrectAdvice(FakeModel):
        def invoke(self, messages):
            return AIMessage(content='BUY! confidence 1.0')
    result = BO4FarahAgent(model=IncorrectAdvice([[]])).run(request('40', '10'))
    assert result['decision']['recommendation'] == 'skip'
    assert result['decision']['confidence'] is None


def test_future_engine_observation_is_separate_from_policy():
    from ai.agents.bo4_farah_smart_shopping.scoring.bo4_farah_compatibility import CompatibilityResult
    class Engine:
        def evaluate(self, context):
            return CompatibilityResult(product_id=context.candidate.product_id, status='evaluated',
                                       score=0.7, method_reference='synthetic-test-engine-not-real-ML')
    from ai.agents.bo4_farah_smart_shopping.bo4_farah_schemas import WardrobeItem
    explicit=request()
    explicit.outfit_context=[WardrobeItem(product_id='synthetic-explicit-context')]
    result = BO4FarahAgent(model=FakeModel([['bo4_farah_compatibility'], []]), compatibility_engine=Engine()).run(explicit)
    assert result['tool_results'][0]['result']['score'] == 0.7
    assert result['decision']['recommendation'] == 'insufficient_information'


def test_model_error_and_call_bound():
    class Broken(FakeModel):
        def invoke(self, messages):
            raise RuntimeError('synthetic')
    assert BO4FarahAgent(model=Broken([[]])).run(request())['stop_reason'] == 'model_error'
    assert BO4FarahAgent(model=FakeModel([['bo4_farah_budget']*7])).run(request())['stop_reason'] == 'tool_call_limit'


def test_no_clip_import(monkeypatch):
    original = builtins.__import__
    def guarded(name, *a, **k):
        if name.startswith(('ai.vision', 'transformers', 'torch', 'qdrant_client')):
            raise AssertionError('ML/network client import forbidden')
        return original(name, *a, **k)
    monkeypatch.setattr(builtins, '__import__', guarded)
    BO4FarahAgent(model=FakeModel([['bo4_farah_redundancy'], []])).run(request())


def test_injected_redundancy_uses_existing_cosine():
    image_path = str(BO4_ROOT / 'bo4_farah_synthetic_image_not_opened.jpg')
    r = request(wardrobe=[{'product_id': 'synthetic-owned', 'category': 'tops', 'image_path': image_path}])
    r.product.category = 'tops'
    r.product.image_path = image_path
    result = BO4FarahAgent(model=FakeModel([['bo4_farah_redundancy'], []]),
                          encoder=lambda _: [1.0, 0.0]).run(r)
    measured = result['tool_results'][0]['result']
    assert measured['matches'][0]['cosine_similarity'] == 1.0
    assert result['decision']['recommendation'] == 'insufficient_information'
    assert result['decision']['redundancy_score'] is None


def test_encoder_failure_is_unavailable():
    from ai.agents.bo4_farah_smart_shopping.bo4_farah_redundancy_tool import redundancy_tool
    r = request(wardrobe=[{'product_id': 'synthetic-owned', 'category': 'tops',
                          'image_path': str(BO4_ROOT/'bo4_farah_synthetic.jpg')}])
    r.product.category = 'tops'
    r.product.image_path = str(BO4_ROOT/'bo4_farah_synthetic.jpg')
    def incompatible(_):
        raise AttributeError('synthetic shared encoder incompatibility')
    result = BO4FarahAgent(model=FakeModel([['bo4_farah_redundancy'], []]), encoder=incompatible).run(r)
    assert result['tool_results'][0]['result']['status'] == 'unavailable'
    assert result['tool_results'][0]['error'] == 'AttributeError'


def test_wardrobe_refresh_invalidates_previous_scores():
    result = BO4FarahAgent(model=FakeModel([['bo4_farah_compatibility'], ['bo4_farah_wardrobe'], []])).run(
        request(wardrobe=[]))
    assert 'bo4_farah_compatibility:not_called' in result['missing_information']
