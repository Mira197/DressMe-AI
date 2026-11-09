"""Real LangGraph + memory Qdrant + real ranker; synthetic LLM/images/features.

These are orchestration/authorization tests, not fashion accuracy measurements.
The opt-in test at the end uses actual Polyvore images and offline CLIP.
"""
import hashlib
import json
import math
import os
import socket
import uuid
from pathlib import Path
import pytest
from PIL import Image
from qdrant_client import QdrantClient
from ai.agents.bo4_farah_smart_shopping.bo4_farah_agent import BO4FarahAgent
from ai.agents.bo4_farah_smart_shopping.bo4_farah_schemas import ShoppingRequest,WardrobeItem
from ai.agents.bo4_farah_smart_shopping.bo4_farah_visual_index import BO4VisualIndex
from ai.agents.bo4_farah_smart_shopping.vision.bo4_farah_trained_compatibility import TrainedCompatibilityEngine
from ai.agents.bo4_farah_smart_shopping.data.bo4_farah_dataset_validator import BO4_ROOT
from ai.agents.bo4_farah_smart_shopping.tests.bo4_farah_test_agent import FakeModel

NAMES=['bo4_farah_wardrobe','bo4_farah_budget','bo4_farah_redundancy',
       'bo4_farah_compatibility','bo4_farah_knowledge','bo4_farah_decision']
ARTIFACT=BO4_ROOT/'models/bo4_farah_compatibility_model_v1'


class Snapshot:
    def __init__(self,items):self.items=items;self.calls=[]
    def read(self,owner):
        self.calls.append(owner)
        assert owner=='authorized-test-owner'
        return self.items


def results(output):return {row['tool_name']:row['result'] for row in output['tool_results']}


@pytest.fixture
def scenario(monkeypatch):
    original_connect=socket.socket.connect
    def forbidden(sock,address):
        if isinstance(address,tuple) and address[0] in ('127.0.0.1','::1'):
            return original_connect(sock,address)  # Windows event-loop self-pipe only.
        raise AssertionError('External network forbidden')
    monkeypatch.setattr(socket.socket,'connect',forbidden)
    monkeypatch.setenv('HF_HUB_OFFLINE','1');monkeypatch.setenv('TRANSFORMERS_OFFLINE','1')
    root=BO4_ROOT/'bo4_farah_tmp'/('bo4_farah_workflow_'+uuid.uuid4().hex)
    root.mkdir(parents=True)
    paths=[];vectors={}
    for i,color in enumerate(['black','gray','white','blue','brown']):
        path=root/f'bo4_farah_synthetic_{i}.png';Image.new('RGB',(16,16),color).save(path);paths.append(path)
        vector=[0.0]*512;vector[0]=1;vector[i+1]=0.2
        norm=math.hypot(*vector);vectors[hashlib.sha256(path.read_bytes()).hexdigest()]=[v/norm for v in vector]
    encoder=lambda path:vectors[hashlib.sha256(Path(path).read_bytes()).hexdigest()]
    owned=[WardrobeItem(product_id=f'owned-{i}',image_path=str(paths[i]),image_reference=f'fixture-{i}',category=category)
           for i,category in enumerate(['outerwear','tops','bottoms','footwear'],start=1)]
    # Correct structural roles: jacket alternative, shirt, trousers and shoes.
    request=ShoppingRequest.model_validate({'user_id':'authorized-test-owner','product':{
        'product_id':'candidate','image_path':str(paths[0]),'category':'outerwear','price':'110','currency':'TND'},
        'budget':{'budget':'180','currency':'TND'},'outfit_context':[i.model_dump() for i in owned[1:]]})
    client=QdrantClient(':memory:');index=BO4VisualIndex(client,encoder=encoder);index.ensure_collection()
    for item in owned:
        index.index_image(owner_id=request.user_id,item_id=item.product_id,image_path=item.image_path,
                          category=item.category,image_reference=item.image_reference)
    # Stronger match from another owner must never be returned.
    index.index_image(owner_id='other-owner',item_id='foreign',image_path=paths[0],category='outerwear',image_reference='foreign')
    meta=json.loads((ARTIFACT/'bo4_farah_ranker_metadata.json').read_text())
    engine=TrainedCompatibilityEngine(ARTIFACT,encoder,encoder_revision=meta['encoder_revision'],preprocessing_sha256=meta['preprocessing_sha256'])
    provider=Snapshot(owned)
    def agent(**kwargs):
        params=dict(model=FakeModel([NAMES,[]]),wardrobe_provider=provider,encoder=encoder,
                    compatibility_engine=engine,visual_index=index,authenticated_owner_id='authorized-test-owner')
        params.update(kwargs)
        return BO4FarahAgent(**params)
    yield request,agent,index,provider,paths,engine
    client.close()
    # Keep BO4-prefixed synthetic evidence; never delete original uploads/data.


def test_full_workflow_relative_rank_not_purchase_probability(scenario):
    request,agent,_,_,_,_=scenario
    output=agent().run(request);observations=results(output)
    assert [row['tool_name'] for row in output['tool_results']]==NAMES
    assert not output['errors']
    visual=observations['bo4_farah_redundancy']
    assert [row['product_id'] for row in visual['matches']]==['owned-1']
    assert visual['catalog_identity_status']==visual['redundancy_status']=='not_established'
    assert visual['exact_image_match_ids']==[]
    compatibility=observations['bo4_farah_compatibility']
    assert compatibility['status']=='ranked' and compatibility['score'] is None
    ranking=compatibility['relative_ranking']
    assert set(ranking['candidate_ids'])=={'candidate','owned-1'}
    assert ranking['context_ids']==['owned-2','owned-3','owned-4']
    assert ranking['output_semantics']=='raw_ranking_logit_not_probability'
    assert output['decision']['recommendation']=='insufficient_information'
    assert output['decision']['confidence'] is None
    assert output['decision_report']['observed_compatibility']==compatibility


def test_exact_image_is_not_verified_physical_identity(scenario):
    request,agent,index,provider,paths,_=scenario
    provider.items[0]=provider.items[0].model_copy(update={'image_path':str(paths[0])})
    index.index_image(owner_id=request.user_id,item_id='owned-1',image_path=paths[0],category='outerwear',image_reference='same-photo')
    visual=results(agent().run(request))['bo4_farah_redundancy']
    assert visual['exact_image_match_ids']==['owned-1']
    assert visual['matches'][0]['cosine_similarity']==pytest.approx(1,abs=1e-5)
    assert visual['catalog_identity_status']=='not_established'


def test_budget_exceeded_still_skip(scenario):
    request,agent,*_=scenario
    request.product.price='220';request.budget.budget='150'
    output=agent().run(request)
    assert output['decision']['recommendation']=='skip'
    assert results(output)['bo4_farah_budget']['overrun']=='70'


def test_empty_wardrobe_no_invented_results(scenario):
    request,agent,_,provider,_,_=scenario
    provider.items=[];request.outfit_context=None
    observations=results(agent().run(request))
    assert observations['bo4_farah_redundancy']['status']=='empty_wardrobe'
    assert observations['bo4_farah_compatibility']['status']=='not_evaluated'


def test_automatic_ideas_rank_substitutions_not_whole_wardrobe(scenario):
    request,agent,*_=scenario
    request.outfit_context=None
    observations=results(agent().run(request))
    proposals=observations['bo4_farah_wardrobe']['outfit_proposals']
    assert proposals['ranking_status']=='evaluated'
    assert proposals['ranking_comparison']=='per_context_only'
    assert proposals['ideas'] and all(i['output_semantics']=='raw_ranking_logit_not_probability' for i in proposals['ideas'])
    assert observations['bo4_farah_compatibility']['status']=='not_evaluated'


def test_foreign_owner_and_context_rejected_before_llm(scenario):
    request,agent,_,provider,_,_=scenario
    request.user_id='other-owner'
    with pytest.raises(PermissionError):agent().run(request)
    assert provider.calls==[]
    request.user_id='authorized-test-owner'
    request.outfit_context=[WardrobeItem(product_id='foreign',category='tops')]
    with pytest.raises(PermissionError):agent().run(request)


def test_untrusted_fields_replaced_by_authoritative_snapshot(scenario):
    request,agent,_,provider,_,_=scenario
    request.outfit_context[0].image_path='untrusted-path'
    request.outfit_context[0].category='bags'
    output=agent().run(request)
    assert output['provided_data']['outfit_context'][0]['image_path']==provider.items[1].image_path
    assert results(output)['bo4_farah_compatibility']['status']=='ranked'


def test_qdrant_outage_is_explicit_budget_survives(scenario,monkeypatch):
    request,agent,index,*_=scenario
    def failed(**kwargs):raise ConnectionError('simulated outage')
    monkeypatch.setattr(index,'search_embedding',failed)
    output=agent().run(request)
    assert results(output)['bo4_farah_redundancy']['status']=='unavailable'
    assert results(output)['bo4_farah_budget']['status']=='affordable'
    assert output['decision']['recommendation']=='insufficient_information'


def test_missing_checkpoint_not_faked(scenario):
    request,agent,_,_,_,engine=scenario
    engine.artifact=BO4_ROOT/'bo4_farah_missing_checkpoint'
    output=agent().run(request)
    assert results(output)['bo4_farah_compatibility']['status']=='unavailable'
    assert output['decision']['recommendation']=='insufficient_information'


def test_visual_index_requires_authorization_boundary(scenario):
    _,_,index,*_=scenario
    with pytest.raises(ValueError):BO4FarahAgent(visual_index=index)


def test_no_index_hits_are_not_proof_of_no_redundancy(scenario):
    request,agent,index,*_=scenario
    index.delete(owner_id=request.user_id,item_id='owned-1')
    visual=results(agent().run(request))['bo4_farah_redundancy']
    assert visual['status']=='ranked' and visual['matches']==[]
    assert visual['redundancy_status']=='not_established'


@pytest.mark.skipif(os.environ.get('BO4_FARAH_RUN_VISUAL_INTEGRATION')!='1',reason='Real offline CLIP experiment is opt-in')
def test_actual_reference_images_clip_qdrant_checkpoint_graph(monkeypatch):
    """Technical reference snapshot ONLY, never claimed as user possessions.

    Source answer is not read or passed to inference. No fashion-quality label
    is inferred from this single demonstration or its purchase decision.
    """
    from ai.agents.bo4_farah_smart_shopping.vision.bo4_farah_clip_adapter import OfflineClipEncoder
    from ai.agents.bo4_farah_smart_shopping.vision.bo4_farah_trained_compatibility import load_local_trained_engine
    from ai.agents.bo4_farah_smart_shopping.scoring.bo4_farah_compatibility_ranker import SOURCE_CATEGORY_MAP
    import torch
    def forbidden(*a,**k):raise AssertionError('External network forbidden')
    monkeypatch.setattr(socket.socket,'connect',forbidden)
    monkeypatch.setenv('HF_HUB_OFFLINE','1');monkeypatch.setenv('TRANSFORMERS_OFFLINE','1')
    torch.set_num_threads(4)
    root=BO4_ROOT/'data/bo4_farah_polyvore_compatibility_sample'
    case=json.loads((root/'bo4_farah_compatibility_sample_index.json').read_text())['questions'][0]
    metadata=json.loads((BO4_ROOT/'data/bo4_farah_polyvore/bo4_farah_polyvore_item_metadata.json').read_text())
    def item(identifier):
        record=case['images'][identifier];path=root/record['relative_path']
        assert hashlib.sha256(path.read_bytes()).hexdigest()==record['sha256']
        category=metadata[identifier]['semantic_category']
        return WardrobeItem(product_id=identifier,image_path=str(path),image_reference='reference:'+identifier,
                            category=SOURCE_CATEGORY_MAP.get(category,category))
    context=[item(row['item_id']) for row in case['members'] if row['position']!=case['blank_position']]
    options=[item(row['item_id']) for row in case['options']]
    provider=Snapshot(context+options[1:])
    request=ShoppingRequest.model_validate({'user_id':'authorized-test-owner','product':{
        'product_id':options[0].product_id,'image_path':options[0].image_path,'category':options[0].category,
        'price':'110','currency':'TND'},'budget':{'budget':'180','currency':'TND'},
        'outfit_context':[i.model_dump() for i in context]})
    encoder=OfflineClipEncoder().load();engine=load_local_trained_engine(encoder,ARTIFACT)
    client=QdrantClient(':memory:')
    try:
        index=BO4VisualIndex(client,encoder=encoder);index.ensure_collection()
        for garment in provider.items:
            index.index_image(owner_id=request.user_id,item_id=garment.product_id,image_path=garment.image_path,
                category=garment.category,image_reference=garment.image_reference,
                metadata={'source':'technical_polyvore_reference_snapshot_not_personal_possessions'})
        output=BO4FarahAgent(model=FakeModel([NAMES,[]]),wardrobe_provider=provider,encoder=encoder,
            compatibility_engine=engine,visual_index=index,authenticated_owner_id=request.user_id).run(request)
        observed=results(output)
        assert not output['errors']
        assert observed['bo4_farah_redundancy']['status']=='ranked'
        assert observed['bo4_farah_compatibility']['status']=='ranked'
        assert len(observed['bo4_farah_compatibility']['relative_ranking']['ranking'])==4
        assert output['decision']['recommendation']=='insufficient_information'
        print(json.dumps({'mode':'technical_reference_snapshot_not_user_possessions',
            'tool_calls':[r['tool_name'] for r in output['tool_results']],
            'visual':observed['bo4_farah_redundancy'],
            'relative_ranking':observed['bo4_farah_compatibility']['relative_ranking'],
            'decision':output['decision']['recommendation']},indent=2))
    finally:client.close()
