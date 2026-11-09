"""Existing HTTP contract with persistent Qdrant. Real inference is opt-in."""
import json
import os
import uuid
import pytest
from fastapi.testclient import TestClient
from ai.agents.bo4_farah_smart_shopping.bo4_farah_api import create_app
from ai.agents.bo4_farah_smart_shopping.bo4_farah_image_service import ImageStore
from ai.agents.bo4_farah_smart_shopping.data.bo4_farah_dataset_validator import BO4_ROOT
from ai.agents.bo4_farah_smart_shopping.tests.bo4_farah_test_api import upload


def test_demo_real_qdrant_synthetic_encoder_budget_and_review():
    root=BO4_ROOT/'bo4_farah_tmp/.cache'/('bo4_farah_demo_test_'+uuid.uuid4().hex)
    root.mkdir(parents=True)
    app=create_app(store=ImageStore(root/'bo4_farah_images'),encoder_factory=lambda:lambda p:[1.0]+[0.0]*511,
        local_visual_demo=True,visual_storage_path=root/'bo4_farah_qdrant')
    with TestClient(app) as client:
        candidate,owned=upload(client),upload(client)
        body={'candidate':{'image_id':candidate,'category':'outerwear'},
            'wardrobe':[{'image_id':owned,'category':'outerwear'}],'price':'110','budget':'180'}
        value=client.post('/bo4/analyze',json=body).json()
        assert value['local_demo']['visual_index_status']=='ready'
        assert value['local_demo']['authentication']=='none'
        assert value['redundancy']['source']=='bo4_owner_scoped_visual_index'
        assert value['image_evidence']['exact_match_image_ids']==[owned]
        assert value['shopping_verdict']=='REVIEW' and value['budget']['amount_difference']=='70'
        contradictory=client.post('/bo4/analyze',json={**body,
            'outfit_context':[{'image_id':owned,'category':'outerwear'}],
            'purchase_assessment':{'added_value_reason':'Explicit controlled declaration',
                'outfit_acceptable':True,'concerning_overlap':False}}).json()
        assert contradictory['shopping_verdict']=='REVIEW'
        assert contradictory['decision_criteria']['exact_image_requires_review'] is True
        value=client.post('/bo4/analyze',json={**body,'price':'220','budget':'150'}).json()
        assert value['shopping_verdict']=='SKIP' and value['budget']['overrun']=='70'


@pytest.mark.skipif(os.environ.get('BO4_FARAH_RUN_DEMO_INTEGRATION')!='1',reason='Offline real models explicitly enabled')
def test_actual_demo_api_images_clip_qdrant_ranker():
    import hashlib,socket
    import torch
    from ai.agents.bo4_farah_smart_shopping.scoring.bo4_farah_compatibility_ranker import SOURCE_CATEGORY_MAP
    original=socket.socket.connect
    def blocked(sock,address):
        if isinstance(address,tuple) and address[0] in ('127.0.0.1','::1'):return original(sock,address)
        raise AssertionError('External network forbidden')
    from unittest.mock import patch
    torch.set_num_threads(4)
    root=BO4_ROOT/'bo4_farah_tmp/.cache'/('bo4_farah_real_demo_'+uuid.uuid4().hex);root.mkdir(parents=True)
    sample=BO4_ROOT/'data/bo4_farah_polyvore_compatibility_sample'
    case=json.loads((sample/'bo4_farah_compatibility_sample_index.json').read_text())['questions'][0]
    meta=json.loads((BO4_ROOT/'data/bo4_farah_polyvore/bo4_farah_polyvore_item_metadata.json').read_text())
    with patch.object(socket.socket,'connect',blocked):
        with TestClient(create_app(store=ImageStore(root/'bo4_farah_images'),load_trained_compatibility=True,
                local_visual_demo=True,visual_storage_path=root/'bo4_farah_qdrant')) as client:
            references={}
            for identifier,record in case['images'].items():
                blob=(sample/record['relative_path']).read_bytes()
                assert hashlib.sha256(blob).hexdigest()==record['sha256']
                response=client.post('/bo4/images',content=blob,headers={'Content-Type':'image/jpeg'})
                assert response.status_code==201
                category=meta[identifier]['semantic_category']
                references[identifier]={'image_id':response.json()['image_id'],'category':SOURCE_CATEGORY_MAP.get(category,category)}
            options=[references[row['item_id']] for row in case['options']]
            context=[references[row['item_id']] for row in case['members'] if row['position']!=case['blank_position']]
            body={'candidate':options[0],'wardrobe':context+options[1:],'outfit_context':context,
                  'price':'110','budget':'180'}
            response=client.post('/bo4/analyze',json=body)
            assert response.status_code==200,response.status_code
            value=response.json()
            assert value['local_demo']['visual_index_status']=='ready'
            assert value['compatibility']['status']=='ranked'
            assert len(value['compatibility']['relative_ranking']['ranking'])==4
            assert value['budget']['amount_difference']=='70' and value['shopping_verdict']=='REVIEW'
            assert value['redundancy']['matches'] and value['redundancy']['redundancy_status']=='not_established'
            manual=client.post('/bo4/outfits/evaluate',json=body)
            assert manual.status_code==200
            assert manual.json()['method']=='trained' and manual.json()['compatibility']['status']=='ranked'
            declarations={'added_value_reason':'Controlled explicit human assessment, not a Polyvore label.',
                          'outfit_acceptable':True,'concerning_overlap':False}
            matrix=[]
            for name,changes,expected in [
                ('confirmed_purchase',{'purchase_assessment':declarations},'BUY'),
                ('budget_overrun',{'price':'220','budget':'150'},'SKIP'),
                ('confirmed_overlap',{'purchase_assessment':{**declarations,'concerning_overlap':True,
                    'overlap_reason':'Controlled user-confirmed overlap, not inferred from the dataset.'}},'SKIP'),
                ('missing_evidence',{},'REVIEW'),
                ('groq_disabled',{'provider':'groq','cloud_consent':True},'REVIEW')]:
                with patch.dict(os.environ,{'BO4_FARAH_ALLOW_GROQ_API':'0'}):
                    evaluated=client.post('/bo4/analyze',json={**body,**changes})
                assert evaluated.status_code==200,evaluated.text
                actual=evaluated.json()
                assert actual['shopping_verdict']==expected
                assert actual['local_demo']['visual_index_status']=='ready'
                assert actual['compatibility']['status']=='ranked'
                matrix.append({'scenario':name,'expected':expected,'response':actual})
            (BO4_ROOT/'evaluation/bo4_farah_purchase_v2_real_models.json').write_text(json.dumps({
                'scope':'real_images_models_and_index_with_controlled_human_declarations_not_purchase_ground_truth',
                'scenarios':matrix},indent=2),encoding='utf-8')
            report={'scope':'technical_polyvore_reference_demo_not_real_possessions','images_used':len(references),
                'tool_calls':value['tool_calls'],'verdict':value['shopping_verdict'],
                'budget':value['budget'],'visual':value['redundancy'],'compatibility':value['compatibility']}
            (BO4_ROOT/'evaluation/bo4_farah_local_demo_results.json').write_text(json.dumps(report,indent=2),encoding='utf-8')
            print(json.dumps(report))
