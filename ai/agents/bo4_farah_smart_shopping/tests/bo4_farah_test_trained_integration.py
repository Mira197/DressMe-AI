"""Artifact/API regression tests; real CLIP integration is a separate opt-in."""
import hashlib,json,os
from pathlib import Path
import pytest
from fastapi.testclient import TestClient
from ai.agents.bo4_farah_smart_shopping.bo4_farah_api import create_app
from ai.agents.bo4_farah_smart_shopping.vision.bo4_farah_trained_compatibility import TrainedCompatibilityEngine
from ai.agents.bo4_farah_smart_shopping.scoring.bo4_farah_compatibility_ranker import TypeAwareRanker,CATEGORIES,SOURCE_CATEGORY_MAP
from ai.agents.bo4_farah_smart_shopping.data.bo4_farah_dataset_validator import BO4_ROOT
from ai.agents.bo4_farah_smart_shopping.tests.bo4_farah_test_api import api,upload
ARTIFACT=BO4_ROOT/'bo4_farah_models/bo4_farah_compatibility_model_v1'

def test_actual_artifact_cpu_schema_tensors_and_integrity():
    import torch
    from safetensors.torch import load_file
    m=json.loads((ARTIFACT/'bo4_farah_ranker_metadata.json').read_text())
    assert m['artifact_schema']=='bo4_ranker_v1' and m['architecture']=={'dimension':512,'hidden':64,'type_dimension':16}
    assert m['category_vocabulary']==CATEGORIES and m['source_category_map']==SOURCE_CATEGORY_MAP
    assert m['metrics']['n']==m['independent_test_count']==15118
    weights=ARTIFACT/'bo4_farah_ranker.safetensors'
    assert hashlib.sha256(weights.read_bytes()).hexdigest()==m['weights_sha256']
    state=load_file(str(weights),device='cpu');model=TypeAwareRanker(**m['architecture'])
    model.load_state_dict(state,strict=True)
    assert all(torch.isfinite(t).all() for t in state.values())
    engine=TrainedCompatibilityEngine(ARTIFACT,lambda p:[1.0]+[0.0]*511,
         encoder_revision=m['encoder_revision'],preprocessing_sha256=m['preprocessing_sha256'])
    engine._load()
    assert next(engine.model.parameters()).device.type=='cpu'
    wrong=TrainedCompatibilityEngine(ARTIFACT,lambda p:[1.0]*512,encoder_revision='wrong',preprocessing_sha256=m['preprocessing_sha256'])
    with pytest.raises(ValueError,match='mismatch'):wrong._load()

def test_missing_artifact_explicit_fallback_keeps_local_budget(api):
    _,store=api
    missing=store.root.parent/'bo4_farah_missing_model'
    with TestClient(create_app(store=store,encoder_factory=lambda:lambda p:[1.0,0.0],load_trained_compatibility=True,artifact_directory=missing)) as client:
        status=client.get('/bo4/tools').json()
        assert status['trained_compatibility']['status']=='unavailable'
        assert status['trained_compatibility']['reason']=='trained_artifacts_missing'
        response=client.post('/bo4/polyvore/cases/0/fitb?method=trained')
        assert response.status_code==503
        image=upload(client)
        response=client.post('/bo4/analyze',json={'candidate':{'image_id':image,'category':'outerwear'},'price':'220','budget':'150','currency':'TND'})
        assert response.status_code==200
        assert response.json()['decision']['recommendation']=='skip'

def test_invalid_artifact_no_silent_trained_predictions(api):
    _,store=api;bad=store.root.parent/'bo4_farah_invalid_model';bad.mkdir()
    (bad/'bo4_farah_ranker_metadata.json').write_text('{}')
    (bad/'bo4_farah_ranker.safetensors').write_bytes(b'explicit synthetic corruption')
    with TestClient(create_app(store=store,encoder_factory=lambda:lambda p:[1,0],load_trained_compatibility=True,artifact_directory=bad)) as client:
        assert client.get('/bo4/tools').json()['trained_compatibility']['status']=='unavailable'
        assert client.post('/bo4/polyvore/cases/0/fitb?method=trained').status_code==503

def test_trained_reference_api_keeps_answer_out_of_engine_input(api):
    from ai.agents.bo4_farah_smart_shopping.scoring.bo4_farah_compatibility import CompatibilityResult
    _,store=api;calls=[]
    class Engine:
        evaluation_scope='held_out_polyvore_fitb'
        supports_reference_outfit=True
        def evaluate(self,context):
            calls.append(context)
            assert 'answer' not in context.metadata and 'target_index' not in context.metadata
            return CompatibilityResult(product_id=context.candidate.product_id,status='evaluated',score=0.4,method_reference='SYNTHETIC_ONLY')
    with TestClient(create_app(store=store,compatibility_engine=Engine())) as client:
        data=client.post('/bo4/polyvore/cases/0/fitb?method=trained').json()
        assert len(calls)==4 and len(data['ranking'])==4
        assert data['output_semantics']=='ranking_utility_not_probability'
        assert data['source_answer_tie_count']==4 and data['source_answer_rank']==2.5

def test_studio_uses_shared_candidate_ranking_not_single_candidate_tool(api):
    _, store = api
    calls = []
    class Engine:
        metadata = {'model_version': 'contract_ranker'}
        evaluation_scope = 'held_out_polyvore_fitb'
        output_semantics = 'ranking_utility_not_probability'
        def rank_items(self, candidates, context):
            calls.append((candidates, context))
            return {'ranking': [{'candidate_index': i, 'score': float(i)-3} for i in range(4)],
                    'method_reference': 'contract_ranker', 'evaluation_scope': self.evaluation_scope,
                    'output_semantics': 'raw_ranking_logit_not_probability'}
        def evaluate(self, context):
            raise AssertionError('Studio must rank all alternatives together')
    with TestClient(create_app(store=store, compatibility_engine=Engine())) as client:
        reference = upload(client, 'black')
        candidates = [upload(client, color) for color in ('red', 'blue', 'green', 'white')]
        response = client.post('/bo4/studio/type-aware', json={
            'context': [{'image_id': reference, 'category': 'outerwear'}],
            'candidates': [{'image_id': i, 'category': 'tops'} for i in candidates]})
        assert response.status_code == 200, response.text
        assert len(calls) == 1 and len(calls[0][0]) == 4
        assert [row['score'] for row in response.json()['ranking']] == [0, -1, -2, -3]
        assert response.json()['output_semantics'] == 'raw_ranking_logit_not_probability'


def test_user_image_studio_ranks_four_candidates_with_one_context(api):
    from ai.agents.bo4_farah_smart_shopping.scoring.bo4_farah_compatibility import CompatibilityResult
    _,store=api; calls=[]
    class Engine:
        evaluation_scope='held_out_polyvore_fitb'
        output_semantics='ranking_utility_not_probability'
        supports_reference_outfit=True
        metadata={'model_version':'synthetic_type_aware_for_contract'}
        def evaluate(self,context):
            calls.append(context)
            return CompatibilityResult(product_id=context.candidate.product_id,status='evaluated',
                                       score=int(context.candidate.product_id[-1], 16) / 20,
                                       method_reference='synthetic_type_aware_for_contract')
    with TestClient(create_app(store=store,compatibility_engine=Engine())) as client:
        context=upload(client,'black')
        candidates=[upload(client,color) for color in ('red','blue','green','white')]
        body={'context':[{'image_id':context,'category':'outerwear'}],
              'candidates':[{'image_id':image,'category':'tops'} for image in candidates]}
        response=client.post('/bo4/studio/type-aware',json=body)
        assert response.status_code==200,response.text
        data=response.json()
        assert data['method']=='trained_type_aware_ranker'
        assert data['model_status']=='ready'
        assert len(calls)==4 and [row['rank'] for row in data['ranking']]==[1,2,3,4]
        assert data['calibrated'] is False
        assert data['output_semantics']=='ranking_utility_not_probability'
        duplicate=client.post('/bo4/studio/type-aware',json={
            'context':[{'image_id':context,'category':'outerwear'}],
            'candidates':[{'image_id':context,'category':'tops'}]+
                        [{'image_id':image,'category':'tops'} for image in candidates[:3]]})
        assert duplicate.status_code==422

@pytest.mark.skipif(os.environ.get('BO4_FARAH_RUN_TRAINED_INTEGRATION')!='1',reason='Explicit real local CPU CLIP integration only')
def test_real_trained_five_polyvore_cases_offline(monkeypatch):
    import socket,torch
    # Block every external connection; allow Windows TestClient loopback wakeups.
    original=socket.socket.connect
    def guarded(sock,address):
        if isinstance(address,tuple) and address[0] in ('127.0.0.1','::1'):return original(sock,address)
        raise AssertionError('External network forbidden')
    monkeypatch.setattr(socket.socket,'connect',guarded)
    monkeypatch.setenv('HF_HUB_OFFLINE','1');monkeypatch.setenv('TRANSFORMERS_OFFLINE','1')
    torch.set_num_threads(4)
    before={p.name:hashlib.sha256(p.read_bytes()).hexdigest() for p in ARTIFACT.iterdir() if p.is_file()}
    results=[]
    with TestClient(create_app(load_trained_compatibility=True)) as client:
        status=client.get('/bo4/tools').json()
        assert status['trained_compatibility']['status']=='ready'
        assert status['trained_compatibility']['weights_sha256']==before['bo4_farah_ranker.safetensors']
        for n in range(5):
            response=client.post(f'/bo4/polyvore/cases/{n}/fitb?method=trained')
            assert response.status_code==200,response.text
            data=response.json();rows=data['ranking']
            assert {r['letter'] for r in rows}==set('ABCD') and [r['rank'] for r in rows]==[1,2,3,4]
            assert [r['ranking_utility'] for r in rows]==sorted((r['ranking_utility'] for r in rows),reverse=True)
            assert all(0<=r['ranking_utility']<=1 for r in rows)
            assert all(before['bo4_farah_ranker.safetensors'] in r['method_reference'] for r in rows)
            results.append(data)
            print(json.dumps(data))
        invalid=client.post('/bo4/polyvore/cases/0/fitb?method=invalid')
        assert invalid.status_code==422
        assert client.post('/bo4/polyvore/cases/99/fitb?method=trained').status_code==404
    assert before=={p.name:hashlib.sha256(p.read_bytes()).hexdigest() for p in ARTIFACT.iterdir() if p.is_file()}
    (BO4_ROOT/'evaluation/bo4_farah_trained_integration_results.json').write_text(json.dumps({'tools':status,'cases':results,'artifacts_unchanged':True,'network':'blocked_external','evaluation_scope':'five_demonstrations_not_new_benchmark'},indent=2),encoding='utf-8')

def test_learned_observation_does_not_override_purchase_policy(api):
    from ai.agents.bo4_farah_smart_shopping.scoring.bo4_farah_compatibility import CompatibilityResult
    _,store=api
    class Engine:
        evaluation_scope='held_out_polyvore_fitb'
        def evaluate(self,context):
            return CompatibilityResult(product_id=context.candidate.product_id,status='evaluated',score=0.6,method_reference='EXPLICIT_SYNTHETIC_RANKER')
    with TestClient(create_app(store=store,encoder_factory=lambda:lambda p:[1.0,0.0],compatibility_engine=Engine())) as client:
        candidate=upload(client,'red');owned=upload(client,'blue')
        body={'candidate':{'image_id':candidate,'category':'outerwear'},'wardrobe':[{'image_id':owned,'category':'tops'}],
              'outfit_context':[{'image_id':owned,'category':'tops'}],'price':'110','budget':'180','currency':'TND'}
        response=client.post('/bo4/analyze',json=body)
        assert response.status_code==200,response.text
        data=response.json()
        assert data['compatibility']['status']=='evaluated' and data['compatibility']['calibrated'] is False
        assert data['decision']['recommendation']=='insufficient_information'
        assert data['decision']['confidence'] is None and data['decision']['compatibility_score'] is None
        assert 'Polyvore' in data['explanation'] and 'No evaluated compatibility method is available' not in data['explanation']
        response=client.post('/bo4/analyze',json={**body,'price':'220','budget':'150'})
        assert response.json()['decision']['recommendation']=='skip'
