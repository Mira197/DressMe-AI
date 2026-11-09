"""Real service/graph/ranker, synthetic images/session/ACL; no external calls."""
import json
from types import SimpleNamespace
import pytest
from fastapi import FastAPI,HTTPException
from fastapi.testclient import TestClient
from ai.agents.bo4_farah_smart_shopping.bo4_farah_application_adapter import BO4ApplicationAdapter
from ai.agents.bo4_farah_smart_shopping.bo4_farah_application_service import BO4ApplicationService
from ai.agents.bo4_farah_smart_shopping.bo4_farah_application_lifecycle import BO4ApplicationLifecycle
from ai.agents.bo4_farah_smart_shopping.tests.bo4_farah_test_application_service import TestAccess
from ai.agents.bo4_farah_smart_shopping.tests.bo4_farah_test_agent_visual_workflow import scenario


@pytest.fixture
def adapter(scenario):
    request,_,index,provider,_,engine=scenario
    access=TestAccess(request.product)
    tokens={f'{i:032x}':item for i,item in enumerate([request.product]+provider.items,start=1)}
    class Images:
        def candidate(self,principal,image_id):
            if principal.subject!=request.user_id or image_id!=f'{1:032x}':raise PermissionError()
            return request.product
        def owned(self,principal,image_id):
            if principal.subject!=request.user_id or image_id not in tokens or image_id==f'{1:032x}':raise PermissionError()
            return tokens[image_id]
        def public_image_id(self,principal,product_id):
            if principal.subject!=request.user_id:raise PermissionError()
            return next(token for token,item in tokens.items() if item.product_id==product_id)
    service=BO4ApplicationService(access=access,wardrobe=provider,visual_index=index,encoder=index.encoder,compatibility_engine=engine)
    body={'candidate':{'image_id':f'{1:032x}','category':'outerwear'},'price':'110','budget':'180','currency':'TND',
          'outfit_context':[{'image_id':f'{i:032x}','category':category} for i,category in zip((3,4,5),('tops','bottoms','footwear'))]}
    yield BO4ApplicationAdapter(service,images=Images()),access,body
    service.close()


def test_existing_wire_mapping_and_private_data_projection(adapter):
    handler,session,body=adapter
    result=handler.handle(session,body)
    assert result['decision']['recommendation']=='insufficient_information'
    assert result['budget']['amount_difference']=='70'
    assert result['candidate_source']['image_id']==body['candidate']['image_id']
    assert result['redundancy']['matches'][0]['product_id']==f'{2:032x}'
    assert result['compatibility']['relative_ranking']
    assert all('image_id' in r for r in result['compatibility']['relative_ranking'])
    text=json.dumps(result)
    for forbidden in ('image_path','owner_id','user_id','authorized-test-owner','owned-1','C:\\'):
        assert forbidden not in text
    assert result['rag']['status']=='unavailable' and isinstance(result['tool_calls'],list)


@pytest.mark.parametrize('change,status,code',[
    ({'owner_id':'someone'},422,'validation_error'),
    ({'candidate':{'image_id':'not-valid'}},422,'validation_error'),
    ({'candidate':{'image_id':'f'*32}},403,'bo4_access_denied'),
    ({'outfit_context':[{'image_id':'f'*32,'category':'tops'}]},403,'bo4_access_denied'),
    ({'product_link':'javascript:alert(1)'},422,'invalid_product_link'),
    ({'product_link':'https://example.test/item'},409,'product_link_unconfirmed'),
    ({'provider':'groq','cloud_consent':True},403,'groq_server_disabled'),
])
def test_errors_no_secret_details(adapter,monkeypatch,change,status,code):
    handler,session,body=adapter
    monkeypatch.delenv('BO4_FARAH_ALLOW_GROQ_API',raising=False)
    with pytest.raises(HTTPException) as exc:handler.handle(session,{**body,**change})
    assert exc.value.status_code==status and exc.value.detail==code


def test_unauthenticated_and_missing_fields(adapter):
    handler,session,body=adapter
    with pytest.raises(HTTPException) as exc:handler.handle('owner-from-browser',body)
    assert exc.value.status_code==401
    body.update(price=None,budget=None,outfit_context=None)
    result=handler.handle(session,body)
    assert result['budget']['status']=='unknown'
    assert result['compatibility']['status']=='not_evaluated'
    assert result['shopping_summary']['missing_fields']


def test_internal_failure_expunged(adapter,monkeypatch):
    handler,session,body=adapter
    def failed(*args,**kwargs):raise RuntimeError('C:\\private\\token_DO_NOT_EXPOSE')
    monkeypatch.setattr(handler.service,'analyze',failed)
    with pytest.raises(HTTPException) as exc:handler.handle(session,body)
    assert exc.value.status_code==503 and exc.value.detail=='bo4_service_unavailable'


def test_http_contract_and_missing_image(adapter,monkeypatch):
    handler,session,body=adapter
    app=FastAPI()
    app.state.verified_session=session
    @app.post('/bo4/analyze')
    def analyze(payload:dict):return handler.handle(app.state.verified_session,payload)
    with TestClient(app) as client:
        response=client.post('/bo4/analyze',json=body)
        assert response.status_code==200
        data=response.json()
        assert data['budget']['amount_difference']=='70' and isinstance(data['explanation'],str)
        assert data['decision']['recommendation'] in ('skip','insufficient_information')
        app.state.verified_session=None
        assert client.post('/bo4/analyze',json=body).status_code==401
        app.state.verified_session=session
        def missing(*args):raise FileNotFoundError('private-path')
        monkeypatch.setattr(handler.images,'candidate',missing)
        response=client.post('/bo4/analyze',json=body)
        assert response.status_code==404 and response.json()['detail']=='unknown_or_expired_image'


def test_declared_attributes_are_not_model_predictions(adapter):
    handler,session,body=adapter
    body['candidate']['confirmed_attributes']={'color':'beige'}
    response=handler.handle(session,body)
    evidence=response['purchase_assessment']['attributes'][0]
    assert evidence['candidate_value']=='beige' and evidence['source']=='user_confirmed'


def test_price_budget_and_timeout_mapping(adapter,monkeypatch):
    handler,session,body=adapter
    output=handler.handle(session,{**body,'price':'220','budget':'150'})
    assert output['decision']['recommendation']=='skip' and output['budget']['overrun']=='70'
    monkeypatch.setattr(handler.service,'analyze',lambda *a,**k:{'stop_reason':'model_error','errors':['model:provider_timeout']})
    with pytest.raises(HTTPException) as exc:handler.handle(session,body)
    assert exc.value.status_code==504 and exc.value.detail=='model:provider_timeout'


def test_lifecycle_single_start_shutdown_even_on_error():
    events=[]
    def factory():events.append('start');return SimpleNamespace(close=lambda:events.append('close'))
    lifecycle=BO4ApplicationLifecycle(factory)
    assert lifecycle.startup() is lifecycle.startup()
    lifecycle.shutdown();lifecycle.shutdown()
    assert events==['start','close']
    with pytest.raises(ValueError):BO4ApplicationLifecycle(factory,workers=2)
    app=FastAPI(lifespan=lifecycle.lifespan)
    @app.get('/test')
    def state():return {'ready':app.state.bo4_service is not None}
    with TestClient(app) as client:assert client.get('/test').json()=={'ready':True}
    assert app.state.bo4_service is None and events==['start','close','start','close']
