"""ASGI tests with synthetic uploads and injected tools; no Groq or network."""
import io
import json
import shutil
import socket
import uuid

import pytest
from PIL import Image
from fastapi.testclient import TestClient
from langchain_core.messages import AIMessage

from ai.agents.bo4_farah_smart_shopping.bo4_farah_api import create_app
from ai.agents.bo4_farah_smart_shopping.bo4_farah_image_service import ImageStore,MAX_UPLOAD_BYTES
from ai.agents.bo4_farah_smart_shopping.bo4_farah_groq_client import GroqConfigurationError
from ai.agents.bo4_farah_smart_shopping.data.bo4_farah_dataset_validator import BO4_ROOT


def synthetic_image(color='red',fmt='PNG'):
    stream=io.BytesIO()
    Image.new('RGB',(8,8),color).save(stream,format=fmt)
    return stream.getvalue()


def test_linked_sweater_identity_and_foreign_price(api,monkeypatch):
    from ai.agents.bo4_farah_smart_shopping import bo4_farah_link_import as links
    client,store=api
    html=b'<script type="application/ld+json">{"@type":"Product","name":"Cashmere Crewneck Sweater","image":"https://example.com/look.png","offers":{"price":"50.00","priceCurrency":"USD"}}</script>'
    monkeypatch.setattr(links,'fetch_public',lambda url,*args:(synthetic_image(),'image/png',url) if url.endswith('.png') else (html,'text/html',url))
    imported=client.post('/bo4/product-link',json={'url':'https://example.com/sweater'}).json()
    assert imported['price']=='50.00' and imported['currency']=='USD'
    token=imported['upload']['image_id']
    identified=client.post('/bo4/images/'+token+'/identify').json()
    assert identified['item_label']=='Cashmere Crewneck Sweater'
    assert identified['category']=='tops' and identified['identity_source']=='product_page'
    assert identified['detected_attributes']['values']=={}
    body={'candidate':{'image_id':token,'category':'tops'},'price':'50.00','budget':'180',
          'currency':'USD','budget_currency':'TND','product_title':imported['title'],
          'product_link':'https://example.com/sweater','product_confirmation':True,'provider':'local'}
    result=client.post('/bo4/analyze',json=body)
    assert result.status_code==200,result.text
    assert result.json()['budget']['status']=='incompatible_currency'
    assert result.json()['budget']['amount_difference'] is None
    assert result.json()['candidate_source']['title_source']=='product_page'
    body['budget_currency']='USD'
    result=client.post('/bo4/analyze',json=body)
    assert result.json()['budget']['amount_difference']=='130.00'
    assert result.json()['budget']['price_currency']=='USD'


def test_linked_attributes_use_target_and_keep_page_colour(api):
    client,store=api
    calls=[]
    class Detector:
        def detect_attributes(self,path,*,category,item_label):
            calls.append((category,item_label))
            return {'status':'estimated','values':{'color':'noir','pattern':'uni'},'calibrated':False}
    saved=store.save(synthetic_image(),'image/png',linked_product={
        'title':'Cashmere Sweater in Ivory','category':'tops','metadata_source':'product_json_ld'})
    with TestClient(create_app(store=store,encoder_factory=lambda:Detector())) as target_client:
        first=target_client.post('/bo4/images/'+saved['image_id']+'/identify')
        assert first.status_code==200
        details=first.json()['detected_attributes']
        assert details['values']=={'color':'ivoire','pattern':'uni'}
        assert details['sources']=={'color':'product_page','pattern':'automatic_visual_estimate'}
        target_client.post('/bo4/images/'+saved['image_id']+'/identify')
    assert calls==[('tops','pull')]


@pytest.fixture
def api(monkeypatch):
    root=BO4_ROOT/('bo4_farah_test_api_'+uuid.uuid4().hex)
    root.mkdir()
    store=ImageStore(root/'bo4_farah_uploads')
    def blocked(*a,**k): raise AssertionError('Network prohibited')
    original_connect=socket.socket.connect
    def guarded_connect(sock,address):
        # Windows asyncio uses a loopback socket pair to wake its local event loop.
        if isinstance(address,tuple) and address[0] in ('127.0.0.1','::1'):
            return original_connect(sock,address)
        raise AssertionError('External network prohibited')
    monkeypatch.setattr(socket,'create_connection',blocked)
    monkeypatch.setattr(socket.socket,'connect',guarded_connect)
    monkeypatch.delenv('BO4_FARAH_ALLOW_GROQ_API',raising=False)
    app=create_app(store=store,encoder_factory=lambda:lambda path:[1.0,0.0])
    try:
        with TestClient(app) as client: yield client,store
    finally: shutil.rmtree(root)


def upload(client,color='red'):
    response=client.post('/bo4/images',content=synthetic_image(color),headers={'Content-Type':'image/png'})
    assert response.status_code==201
    return response.json()['image_id']


def test_upload_preview_delete_and_scope(api):
    client,store=api
    token=upload(client)
    response=client.get('/bo4/images/'+token)
    assert response.content==synthetic_image() and response.headers['content-type']=='image/png'
    assert client.get('/bo4/images/not-a-token').status_code==404
    assert client.get('/bo4/images/pv-invalid').status_code==404
    assert client.delete('/bo4/images/'+token).status_code==204
    assert client.get('/bo4/images/'+token).status_code==404


@pytest.mark.parametrize('fmt,mime', [('JPEG','image/jpeg'), ('PNG','image/png'), ('WEBP','image/webp')])
def test_decoded_upload_formats(api, fmt, mime):
    """Synthetic bytes only. JFIF uses the JPEG decoder, not an extension rule."""
    client,_ = api
    blob = synthetic_image(fmt=fmt)
    response = client.post('/bo4/images', content=blob, headers={'Content-Type':mime})
    assert response.status_code == 201
    assert client.get(response.json()['image_url']).content == blob


def test_exact_image_evidence_is_not_product_identity(api):
    client,_ = api
    candidate,owned = upload(client),upload(client)
    response = client.post('/bo4/analyze', json={
        'candidate':{'image_id':candidate,'category':'outerwear'},
        'wardrobe':[{'image_id':owned,'category':'outerwear'}],
        'price':'110','budget':'180'})
    assert response.status_code == 200
    data = response.json()
    assert data['image_evidence'] == {'exact_match_image_ids':[owned], 'product_identity_verified':False}
    assert 'même image' in data['shopping_summary']['wardrobe']
    assert '70 TND' in data['shopping_summary']['budget']
    assert data['decision']['recommendation'] == 'insufficient_information'
    assert any(t['name'] == 'bo4_farah_decision' for t in data['tool_calls'])


def test_candidate_bytes_cannot_leak_into_context(api):
    client,_ = api
    candidate,copy = upload(client),upload(client)
    data = client.post('/bo4/analyze', json={
        'candidate':{'image_id':candidate,'category':'outerwear'},
        'outfit_context':[{'image_id':copy,'category':'bottoms'}]}).json()
    assert data['compatibility']['status'] == 'insufficient_context'
    assert data['compatibility']['reason'] == 'candidate_image_in_context'
    assert data['compatibility']['exploratory_context_similarity'] is None


def test_identification_unavailable_keeps_upload_valid(api):
    client,_ = api
    token=upload(client)
    response=client.post(f'/bo4/images/{token}/identify')
    assert response.status_code==503
    assert response.json()['detail']=='local_category_detection_unavailable'
    assert client.get(f'/bo4/images/{token}').status_code==200


def test_identification_uses_local_image_only(api):
    _,store=api
    class SyntheticRecognizer:
        def identify(self,path):
            assert str(store.root) in path
            return {'status':'suggested','item_label':'blazer','category':'outerwear',
                    'confidence':None,'method':'synthetic_test_only'}
    with TestClient(create_app(store=store,encoder_factory=SyntheticRecognizer,
                             model_factory=lambda: (_ for _ in ()).throw(AssertionError('No Groq')))) as client:
        token=upload(client)
        response=client.post(f'/bo4/images/{token}/identify')
        assert response.status_code==200
        assert response.json()['category']=='outerwear'
        assert response.json()['confidence'] is None


def test_identification_unknown_image_rejected(api):
    client,_=api
    assert client.post('/bo4/images/'+'0'*32+'/identify').status_code==404


def test_product_link_cannot_silently_bind_an_old_upload(api):
    client,_=api
    token=upload(client)
    body={'candidate':{'image_id':token,'category':'outerwear'},
          'product_link':'https://www.kiabi.com/example-beige','price':'150','budget':'500'}
    response=client.post('/bo4/analyze',json=body)
    assert response.status_code==409
    assert response.json()['detail']=='product_link_unconfirmed'
    result=client.post('/bo4/analyze',json=body|{'product_confirmation':True}).json()
    assert result['candidate_source']['image_id']==token
    assert result['candidate_source']['source']=='manual_upload'
    assert result['candidate_source']['retailer_verified'] is False
    assert result['candidate_source']['retailer_price'] is None
    assert result['candidate_source']['price_source']=='user_entered'


@pytest.mark.parametrize('link',['javascript:alert(1)','file:///private/image.jpg','not a URL','https://name:secret@example.org/p','https://example.org:bad/p'])
def test_invalid_product_link_never_fetched(api,link):
    client,_=api
    response=client.post('/bo4/analyze',json={'candidate':{'image_id':'0'*32},
        'product_link':link,'product_confirmation':True})
    assert response.status_code==422 and response.json()['detail']=='invalid_product_link'


def test_api_rejects_inconsistent_category_vocabulary(api):
    client,_=api
    response=client.post('/bo4/analyze',json={'candidate':{'image_id':'0'*32,'category':'invented_category'}})
    assert response.status_code==422


def test_category_is_only_a_filter(api):
    client,_ = api
    candidate,owned = upload(client),upload(client,'blue')
    data = client.post('/bo4/analyze', json={
        'candidate':{'image_id':candidate,'category':'outerwear'},
        'wardrobe':[{'image_id':owned,'category':'footwear'}]}).json()
    assert data['redundancy']['status'] == 'no_comparable_items'
    assert data['redundancy']['matches'] == []
    assert data['image_evidence']['exact_match_image_ids'] == []
    assert 'C:\\' not in json.dumps(client.get('/bo4/tools').json())


@pytest.mark.parametrize('content,mime',[(b'not an image','image/png'),(synthetic_image(),'image/jpeg'),
                                        (synthetic_image(fmt='GIF'),'image/gif')])
def test_image_validation(api,content,mime):
    response=api[0].post('/bo4/images',content=content,headers={'Content-Type':mime})
    assert response.status_code==422


def test_upload_limit_and_origin(api):
    client,_=api
    assert client.post('/bo4/images',content=b'a'*(MAX_UPLOAD_BYTES+1),headers={'Content-Type':'image/png'}).status_code==413
    assert client.post('/bo4/images',content=synthetic_image(),headers={'Content-Type':'image/png','Origin':'https://untrusted.example'}).status_code==403
    response=client.options('/bo4/analyze',headers={'Origin':'http://localhost:8443','Access-Control-Request-Method':'POST','Access-Control-Request-Headers':'content-type'})
    assert response.headers['access-control-allow-origin']=='http://localhost:8443'
    with pytest.raises(ValueError): create_app(origins=['*'])


def test_budget_and_comparable_personal_images(api):
    client,_=api
    candidate,owned=upload(client),upload(client,'blue')
    body={'candidate':{'image_id':candidate,'category':'tops'},'wardrobe':[{'image_id':owned,'category':'tops'}],
          'price':'180','budget':'120'}
    response=client.post('/bo4/analyze',json=body)
    assert response.status_code==200
    result=response.json()
    assert result['decision']['recommendation']=='skip' and result['budget']['overrun']=='60'
    assert result['redundancy']['matches'][0]['cosine_similarity']==1.0
    assert result['compatibility']['status']=='not_evaluated' and result['compatibility']['score'] is None
    assert result['rag']['status']=='unavailable'
    assert 'image_path' not in json.dumps(result)
    body['wardrobe'][0]['category']='bottoms'
    result=client.post('/bo4/analyze',json=body).json()
    assert result['redundancy']['status']=='no_comparable_items'


def test_unknown_inputs_and_no_merchant_fetch(api):
    client,_=api
    candidate=upload(client)
    result=client.post('/bo4/analyze',json={'candidate':{'image_id':candidate},'product_link':'https://example.org/product','product_confirmation':True}).json()
    assert result['decision']['recommendation']=='insufficient_information'
    assert result['budget']['status']=='unknown' and result['merchant_metadata'] is None
    assert result['product_link_status']=='entered_not_verified'
    assert client.post('/bo4/analyze',json={'candidate':{'image_id':'0'*32}}).status_code==404
    assert client.post('/bo4/analyze',json={'candidate':{'image_id':candidate},'price':12.0}).status_code==422


def test_groq_requires_gate_and_consent(api):
    client,_=api
    candidate=upload(client)
    response=client.post('/bo4/analyze',json={'candidate':{'image_id':candidate},'provider':'groq','cloud_consent':True})
    assert response.status_code==200 and response.json()['provider_warning']=='groq_server_disabled'


def test_enabled_server_without_consent_never_creates_client(api,monkeypatch):
    _,store=api
    monkeypatch.setenv('BO4_FARAH_ALLOW_GROQ_API','1')
    def forbidden(): pytest.fail('Client must not be created without consent')
    with TestClient(create_app(store=store,model_factory=forbidden)) as client:
        token=upload(client)
        response=client.post('/bo4/analyze',json={'candidate':{'image_id':token},'provider':'groq','cloud_consent':False})
        assert response.status_code==200 and response.json()['provider_warning']=='groq_consent_required'


@pytest.mark.parametrize('enabled',['0','1'])
def test_local_budget_110_180_and_categories_without_groq(api,monkeypatch,enabled):
    _,store=api
    monkeypatch.setenv('BO4_FARAH_ALLOW_GROQ_API',enabled)
    def forbidden(): pytest.fail('Local request must never create a Groq client')
    with TestClient(create_app(store=store,model_factory=forbidden,encoder_factory=lambda:lambda path:[1.,0.])) as client:
        candidate,owned=upload(client),upload(client,'blue')
        result=client.post('/bo4/analyze',json={'candidate':{'image_id':candidate,'category':'outerwear'},
            'wardrobe':[{'image_id':owned,'category':'outerwear'}], 'price':'110','budget':'180',
            'provider':'local','cloud_consent':False}).json()
        assert result['budget']['amount_difference']=='70'
        assert result['decision']['recommendation']=='insufficient_information'
        assert result['wardrobe']['items']==[{'image_id':owned,'category':'outerwear'}]
        assert result['compatibility']['status']=='not_evaluated' and result['compatibility']['score'] is None


def test_explicit_outfit_context_runs_exploratory_clip(api):
    client,_=api
    candidate,pants,shoes=upload(client),upload(client,'blue'),upload(client,'green')
    result=client.post('/bo4/analyze',json={
        'candidate':{'image_id':candidate,'category':'outerwear'},
        'wardrobe':[
            {'image_id':pants,'category':'bottoms'},
            {'image_id':shoes,'category':'footwear'},
        ],
        'outfit_context':[
            {'image_id':pants,'category':'bottoms'},
            {'image_id':shoes,'category':'footwear'},
        ],
        'price':'110','budget':'180',
    }).json()
    assert result['compatibility']['status']=='completed'
    assert result['compatibility']['exploratory_context_similarity']==1.0
    assert result['compatibility']['evaluated_compatibility_status']=='not_evaluated'
    assert result['compatibility']['evaluated_compatibility_score'] is None
    assert result['compatibility']['method']=='clip_context_baseline'
    assert 'Aucune prédiction' not in result['explanation_fr']
    assert 'cosinus contexte : 1.0000' in result['explanation_fr']


def test_empty_explicit_outfit_context_is_insufficient(api):
    client,_=api
    candidate=upload(client)
    response=client.post('/bo4/analyze',json={
        'candidate':{'image_id':candidate,'category':'outerwear'},
        'outfit_context':[],
    })
    assert response.status_code==200
    result=response.json()
    assert result['compatibility']['status']=='insufficient_context'
    assert result['compatibility']['exploratory_context_similarity'] is None


def test_provider_error_safe(api,monkeypatch):
    _,store=api
    monkeypatch.setenv('BO4_FARAH_ALLOW_GROQ_API','1')
    class Broken:
        def bind_tools(self,tools): return self
        def invoke(self,messages): raise TimeoutError('synthetic secret not exposed')
    with TestClient(create_app(store=store,encoder_factory=lambda:lambda path:[1.,0.],model_factory=lambda:Broken())) as client:
        candidate=upload(client)
        response=client.post('/bo4/analyze',json={'candidate':{'image_id':candidate},'provider':'groq','cloud_consent':True})
        assert response.status_code==200 and response.json()['provider_warning']=='model:TimeoutError' and 'secret' not in response.text


@pytest.mark.parametrize('code', ['missing_groq_api_key', 'missing_groq_model',
                                  'invalid_groq_configuration', 'groq_client_initialization_failed'])
def test_groq_configuration_code_is_not_masked(api,monkeypatch,code):
    _,store=api
    monkeypatch.setenv('BO4_FARAH_ALLOW_GROQ_API','1')
    def failing_factory():
        raise GroqConfigurationError(code)
    with TestClient(create_app(store=store,model_factory=failing_factory)) as client:
        candidate=upload(client)
        response=client.post('/bo4/analyze',json={'candidate':{'image_id':candidate},
            'provider':'groq','cloud_consent':True})
        assert response.status_code==200 and response.json()['provider_warning']==code


def test_readiness_is_process_local_and_does_not_call_provider(api, monkeypatch):
    _, store = api
    monkeypatch.setenv('BO4_FARAH_ALLOW_GROQ_API', '0')
    monkeypatch.setenv('GROQ_API_KEY', 'synthetic-private-key')
    monkeypatch.setenv('BO4_FARAH_GROQ_MODEL', 'openai/gpt-oss-120b')
    def forbidden():
        raise AssertionError('Readiness must not construct or call the provider')
    with TestClient(create_app(store=store, model_factory=forbidden)) as client:
        response = client.get('/bo4/readiness')
        assert response.status_code == 200
        data = response.json()
        assert data['groq']['server_enabled'] is False
        assert data['groq']['configuration_valid'] is True
        assert data['purchase_policy']['buy_enabled'] is True
        assert data['experiments']['abo'] == 'evaluation_only'
        assert 'synthetic-private-key' not in response.text


def test_groq_injected_model_uses_same_agent(api,monkeypatch):
    _,store=api
    monkeypatch.setenv('BO4_FARAH_ALLOW_GROQ_API','1')
    class Model:
        def bind_tools(self,tools): return self
        def invoke(self,messages):
            if len(messages)==2: return AIMessage(content='',tool_calls=[{'name':'bo4_farah_budget','args':{},'id':'synthetic-api-call'}])
            return AIMessage(content='Synthetic test')
    with TestClient(create_app(store=store,encoder_factory=lambda:lambda path:[1.,0.],model_factory=lambda:Model())) as client:
        candidate=upload(client)
        result=client.post('/bo4/analyze',json={'candidate':{'image_id':candidate},'price':'180','budget':'120','provider':'groq','cloud_consent':True}).json()
        assert result['mode']=='groq_tool_calling' and result['decision']['recommendation']=='skip'
        assert result['tool_calls'][0]['name']=='bo4_farah_budget'


def test_purchase_v2_api_verdict_matrix(api):
    """Controlled human declarations + injected encoder, not ML validation."""
    client, _ = api
    candidate, owned = upload(client), upload(client, 'blue')
    base = {'candidate': {'image_id': candidate, 'category': 'outerwear'},
            'wardrobe': [{'image_id': owned, 'category': 'outerwear'}],
            'outfit_context': [{'image_id': owned, 'category': 'outerwear'}],
            'price': '110', 'budget': '180', 'provider': 'local'}
    confirmed = {'source': 'user_confirmed', 'added_value_reason': 'Besoin de remplacement explicitement declare pour ce test.',
                 'outfit_acceptable': True, 'concerning_overlap': False}
    cases = [
        ('justified_user_confirmed', {**base, 'purchase_assessment': confirmed}, 'BUY'),
        ('budget_overrun', {**base, 'price': '220', 'budget': '150', 'purchase_assessment': confirmed}, 'SKIP'),
        ('overlap_confirmed', {**base, 'purchase_assessment': {**confirmed, 'concerning_overlap': True,
            'overlap_reason': 'Meme usage deja couvert, confirme dans ce scenario controle.'}}, 'SKIP'),
        ('uncertain', base, 'REVIEW'),
        ('groq_disabled', {**base, 'provider': 'groq', 'cloud_consent': True}, 'REVIEW'),
    ]
    evidence = []
    for name, payload, verdict in cases:
        response = client.post('/bo4/analyze', json=payload)
        assert response.status_code == 200, response.text
        data = response.json()
        assert data['shopping_verdict'] == verdict
        assert data['decision_criteria']['ml_scores_used_as_purchase_thresholds'] is False
        assert data['decision_rules']
        assert any(t['name'] == 'bo4_farah_decision' for t in data['tool_calls'])
        evidence.append({'scenario': name, 'expected': verdict, 'http_status': response.status_code,
            'actual': {k: data[k] for k in ('shopping_verdict', 'decision_rules', 'decision_criteria',
                'decision_explanation', 'budget', 'wardrobe_comparison', 'provider_warning', 'tool_calls')}})
    output = BO4_ROOT/'evaluation'/'bo4_farah_purchase_v2_api_results.json'
    output.parent.mkdir(exist_ok=True)
    output.write_text(json.dumps({'test_kind': 'controlled_synthetic_images_injected_encoder_explicit_human_evidence',
        'scenarios': evidence}, indent=2), encoding='utf-8')


def test_groq_sequential_six_tools_can_reach_final_verdict(api, monkeypatch):
    _, store = api
    monkeypatch.setenv('BO4_FARAH_ALLOW_GROQ_API', '1')
    class Sequential:
        count = 0
        names = ['wardrobe', 'budget', 'redundancy', 'compatibility', 'knowledge', 'decision']
        def bind_tools(self, tools): return self
        def invoke(self, messages):
            if self.count < len(self.names):
                name = self.names[self.count]
                self.count += 1
                return AIMessage(content='', tool_calls=[{'name':'bo4_farah_'+name,
                    'id':'sequential-'+str(self.count),'args':{}}])
            return AIMessage(content=json.dumps({'verdict':'REVIEW',
                'reasoning_summary':'Explicit synthetic final reasoning, not a real provider call.'}))
    with TestClient(create_app(store=store, model_factory=Sequential,
            encoder_factory=lambda:lambda path:[1.,0.])) as client:
        candidate=upload(client)
        response=client.post('/bo4/analyze',json={'candidate':{'image_id':candidate},
            'provider':'groq','cloud_consent':True,'price':'110','budget':'180'})
        assert response.status_code==200
        data=response.json()
        assert data['decision_source']=='llm_agent'
        assert data['agent_execution']['iterations']==8
        assert data['provider_warning'] is None and len(data['tool_calls'])==6


def test_customer_summary_separates_technical_trace_and_french_display(api):
    client, _ = api
    candidate, owned = upload(client), upload(client, 'blue')
    response=client.post('/bo4/analyze',json={'candidate':{'image_id':candidate,'category':'outerwear'},
        'wardrobe':[{'image_id':owned,'category':'outerwear'}],'price':'110','budget':'180'})
    assert response.status_code==200
    data=response.json()
    display=json.dumps(data['customer_summary'],ensure_ascii=False)
    assert 'cosine' not in display and 'CLIP' not in display and 'bo4_farah_' not in display
    assert '\u00c3' not in display and '\ufffd' not in display
    assert 'vêtements' in display
    assert data['redundancy']['matches'][0]['cosine_similarity']==1.0
    assert data['tool_calls'] and data['decision_rules']
    exceeded=client.post('/bo4/analyze',json={'candidate':{'image_id':candidate,'category':'outerwear'},
        'price':'220','budget':'150'}).json()
    assert '70 TND' in exceeded['customer_summary']['explanation']
    assert 'Price' not in exceeded['customer_summary']['explanation']
    assert 'Compatibility' not in exceeded['customer_summary']['explanation']


def test_real_cases_image_routes_and_single_case_baseline(api):
    client,_=api
    result=client.get('/bo4/polyvore/cases')
    assert result.status_code==200
    cases=result.json()
    assert len(cases)==5 and all(len(c['candidates'])==4 for c in cases)
    assert 'source_answer' not in result.text and 'image_path' not in result.text
    image=client.get(cases[0]['candidates'][0]['image_url'])
    assert image.status_code==200
    with Image.open(io.BytesIO(image.content)) as decoded: decoded.verify()
    # Synthetic encoder must match the CLIP dimensional contract of the baseline.
    with TestClient(create_app(encoder_factory=lambda:lambda path:[1.0]*512)) as other:
        rank=other.post('/bo4/polyvore/cases/0/fitb')
        assert rank.status_code==200 and len(rank.json()['ranking']['ranking'])==4
        assert other.post('/bo4/polyvore/cases/6/fitb').status_code==404

def test_wardrobe_capacity_50_separate_from_outfit_limit():
    from pydantic import ValidationError
    from ai.agents.bo4_farah_smart_shopping.bo4_farah_api_schemas import AnalyzeInput
    rows=[{'image_id':f'{n:032x}','category':'outerwear'} for n in range(1,52)]
    body={'candidate':{'image_id':'f'*32,'category':'outerwear'},'wardrobe':rows[:50]}
    assert len(AnalyzeInput.model_validate(body).wardrobe)==50
    with pytest.raises(ValidationError):AnalyzeInput.model_validate({**body,'wardrobe':rows})
    with pytest.raises(ValidationError):AnalyzeInput.model_validate({**body,'outfit_context':rows[:13]})

def test_analyze_more_than_twelve_owned_images(api):
    client,_=api
    candidate=upload(client,'red')
    rows=[{'image_id':upload(client,f'#{n:06x}'),'category':'outerwear'} for n in range(1,14)]
    response=client.post('/bo4/analyze',json={'candidate':{'image_id':candidate,'category':'outerwear'},'wardrobe':rows,'price':'110','budget':'180'})
    assert response.status_code==200,response.text
    assert len(response.json()['wardrobe']['items'])==13
    assert len(response.json()['redundancy']['matches'])==13

def test_wardrobe_limit_error_explains_current_capacity(api):
    client,_=api
    rows=[{'image_id':f'{n:032x}','category':'outerwear'} for n in range(1,52)]
    response=client.post('/bo4/analyze',json={'candidate':{'image_id':'f'*32,'category':'outerwear'},'wardrobe':rows})
    assert response.status_code==422
    issue=next(e for e in response.json()['errors'] if e['field']=='wardrobe')
    assert '50' in issue['message_fr'] and issue['message_fr']!='valeur invalide'
