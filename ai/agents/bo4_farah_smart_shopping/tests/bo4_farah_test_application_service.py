"""Persistent SDK database; authentication simulated by a trusted test adapter."""
import os
import uuid
from pathlib import Path
import pytest
from ai.agents.bo4_farah_smart_shopping.bo4_farah_application_service import BO4ApplicationService,BO4Principal
from ai.agents.bo4_farah_smart_shopping.data.bo4_farah_dataset_validator import BO4_ROOT
from ai.agents.bo4_farah_smart_shopping.bo4_farah_wardrobe_tool import LocalWardrobeProvider
from ai.agents.bo4_farah_smart_shopping.tests.bo4_farah_test_agent_visual_workflow import scenario,results


class TestAccess:
    """Test-only session adapter, NOT production authentication."""
    __test__=False
    def __init__(self,product):self.product=product.model_copy(deep=True);self.calls=[]
    def authenticate(self,context):
        return BO4Principal('authorized-test-owner') if context is self else None
    def authorize_candidate(self,principal,product):
        self.calls.append(principal.subject)
        return product.product_id==self.product.product_id and product.image_path==self.product.image_path


def store_path():return BO4_ROOT/'bo4_farah_tmp/.cache'/('bo4_farah_persistence_'+uuid.uuid4().hex)


def test_disk_persistence_restart_and_real_json_provider(scenario):
    import json
    request,_,memory,provider,_,engine=scenario
    path=store_path();path.parent.mkdir(parents=True,exist_ok=True)
    wardrobe_path=path.parent/('bo4_farah_wardrobe_'+uuid.uuid4().hex+'.json')
    wardrobe_path.write_text(json.dumps({request.user_id:[i.model_dump() for i in provider.items]}))
    access=TestAccess(request.product)
    config=dict(access=access,wardrobe=LocalWardrobeProvider(wardrobe_path),storage_path=path,
                encoder=memory.encoder,compatibility_engine=engine)
    with BO4ApplicationService.persistent(**config) as service:
        assert service.sync_wardrobe(access)['indexed_count']==4
        first=service.analyze(access,request)
        assert results(first)['bo4_farah_compatibility']['status']=='ranked'
        with pytest.raises(RuntimeError):BO4ApplicationService.persistent(**config)
    import subprocess,sys
    script="""
import sys,json,socket
def blocked(*args,**kwargs):raise AssertionError('Network forbidden')
socket.socket.connect=blocked
from qdrant_client import QdrantClient
from ai.agents.bo4_farah_smart_shopping.bo4_farah_visual_index import BO4VisualIndex
client=QdrantClient(path=sys.argv[1])
try:
 index=BO4VisualIndex(client)
 rows=index.search_embedding(owner_id='authorized-test-owner',embedding=[1.0]+[0.0]*511)
 print(json.dumps({'count':len(rows),'ids':sorted(r['item_id'] for r in rows)}))
finally:client.close()
"""
    child=subprocess.run([sys.executable,'-B','-c',script,str(path)],capture_output=True,text=True,timeout=30,check=True)
    assert json.loads(child.stdout)['count']==4
    # Reopen the actual on-disk database and re-read the JSON; no re-indexing.
    with BO4ApplicationService.persistent(**config) as service:
        second=service.analyze(access,request)
        a=results(first)['bo4_farah_redundancy']['matches'];b=results(second)['bo4_farah_redundancy']['matches']
        assert [r['product_id'] for r in a]==[r['product_id'] for r in b]
        assert [r['cosine_similarity'] for r in a]==pytest.approx([r['cosine_similarity'] for r in b],abs=1e-6)
        assert results(first)['bo4_farah_compatibility']==results(second)['bo4_farah_compatibility']
    assert second['application_context']['execution_mode']=='local_technical_tool_driver_not_llm'
    assert not first['errors'] and not second['errors']


def test_access_denied_before_candidate_model_or_wardrobe_access(scenario):
    request,_,index,provider,_,engine=scenario
    access=TestAccess(request.product)
    service=BO4ApplicationService(access=access,wardrobe=provider,visual_index=index,encoder=index.encoder,compatibility_engine=engine)
    with pytest.raises(PermissionError):service.analyze('unverified-owner',request)
    assert provider.calls==[] and access.calls==[]
    request.user_id='foreign'
    with pytest.raises(PermissionError):service.analyze(access,request)
    request.user_id='authorized-test-owner';request.product.product_id='foreign-candidate'
    with pytest.raises(PermissionError):service.analyze(access,request)
    with pytest.raises(PermissionError):service.sync_wardrobe('unverified-owner')
    service.close()
    with pytest.raises(RuntimeError):service.analyze(access,request)


def test_multi_owner_same_item_survives_restart(scenario):
    request,_,index,provider,paths,_=scenario
    access=TestAccess(request.product)
    path=store_path()
    with BO4ApplicationService.persistent(access=access,wardrobe=provider,storage_path=path,encoder=index.encoder) as service:
        service.sync_wardrobe(access)
        service.visual_index.index_image(owner_id='second-owner',item_id='owned-1',image_path=paths[0],
            category='outerwear',image_reference='second-owner-only')
    with BO4ApplicationService.persistent(access=access,wardrobe=provider,storage_path=path,encoder=index.encoder) as service:
        rows=service.visual_index.search_image(owner_id=request.user_id,image_path=paths[0],category='outerwear')
        assert len(rows)==1 and rows[0]['image_reference']!='second-owner-only'
        other=service.visual_index.search_image(owner_id='second-owner',image_path=paths[0])
        assert len(other)==1 and other[0]['image_reference']=='second-owner-only'


@pytest.mark.parametrize('server,consent',[('0',False),('0',True),('1',False)])
def test_no_groq_without_both_permissions(scenario,monkeypatch,server,consent):
    request,_,index,provider,_,engine=scenario
    monkeypatch.setenv('BO4_FARAH_ALLOW_GROQ_API',server)
    def forbidden():raise AssertionError('Groq client must not be created')
    access=TestAccess(request.product)
    service=BO4ApplicationService(access=access,wardrobe=provider,visual_index=index,encoder=index.encoder,
        compatibility_engine=engine,groq_factory=forbidden)
    with pytest.raises(PermissionError):service.analyze(access,request,provider='groq',cloud_consent=consent)


def test_groq_permitted_mock_only(scenario,monkeypatch):
    from ai.agents.bo4_farah_smart_shopping.tests.bo4_farah_test_agent import FakeModel
    from ai.agents.bo4_farah_smart_shopping.tests.bo4_farah_test_agent_visual_workflow import NAMES
    request,_,index,provider,_,engine=scenario
    monkeypatch.setenv('BO4_FARAH_ALLOW_GROQ_API','1')
    calls=[]
    def factory():calls.append(True);return FakeModel([NAMES,[]])
    access=TestAccess(request.product)
    service=BO4ApplicationService(access=access,wardrobe=provider,visual_index=index,encoder=index.encoder,
        compatibility_engine=engine,groq_factory=factory)
    result=service.analyze(access,request,provider='groq',cloud_consent=True)
    assert calls==[True] and not result['errors']


def test_persistent_path_cannot_escape_bo4(scenario):
    request,_,_,provider,*_=scenario
    with pytest.raises(ValueError):BO4ApplicationService.persistent(access=TestAccess(request.product),wardrobe=provider,
        storage_path=BO4_ROOT.parent/'bo4_farah_forbidden')


def test_missing_trained_model_preserves_budget(scenario):
    request,_,index,provider,_,_=scenario
    request.product.price='220';request.budget.budget='150'
    access=TestAccess(request.product)
    service=BO4ApplicationService(access=access,wardrobe=provider,visual_index=index,encoder=index.encoder,
        load_trained=True,artifact_directory=BO4_ROOT/'bo4_farah_missing_artifacts')
    output=service.analyze(access,request)
    assert output['application_context']['trained_model_status']=='unavailable'
    assert results(output)['bo4_farah_compatibility']['score'] is None
    assert output['decision']['recommendation']=='skip'


@pytest.mark.skipif(os.environ.get('BO4_FARAH_RUN_PERSISTENT_INTEGRATION')!='1',reason='Real persistent CLIP run is opt-in')
def test_real_models_persistent_service_restart(monkeypatch):
    """Real reference images; test principal and reference snapshot are simulated."""
    import json,hashlib,socket
    import torch
    from ai.agents.bo4_farah_smart_shopping.vision.bo4_farah_clip_adapter import OfflineClipEncoder
    from ai.agents.bo4_farah_smart_shopping.scoring.bo4_farah_compatibility_ranker import SOURCE_CATEGORY_MAP
    from ai.agents.bo4_farah_smart_shopping.bo4_farah_schemas import WardrobeItem,ShoppingRequest
    def blocked(*a,**k):raise AssertionError('External network forbidden')
    monkeypatch.setattr(socket.socket,'connect',blocked)
    torch.set_num_threads(4)
    root=BO4_ROOT/'data/bo4_farah_polyvore_compatibility_sample'
    case=json.loads((root/'bo4_farah_compatibility_sample_index.json').read_text())['questions'][0]
    meta=json.loads((BO4_ROOT/'data/bo4_farah_polyvore/bo4_farah_polyvore_item_metadata.json').read_text())
    def item(identifier):
        record=case['images'][identifier];path=root/record['relative_path']
        assert hashlib.sha256(path.read_bytes()).hexdigest()==record['sha256']
        category=meta[identifier]['semantic_category']
        return WardrobeItem(product_id=identifier,image_path=str(path),image_reference='reference:'+identifier,
            category=SOURCE_CATEGORY_MAP.get(category,category))
    context=[item(row['item_id']) for row in case['members'] if row['position']!=case['blank_position']]
    options=[item(row['item_id']) for row in case['options']]
    request=ShoppingRequest.model_validate({'user_id':'authorized-test-owner','product':{
        'product_id':options[0].product_id,'image_path':options[0].image_path,'category':options[0].category,
        'price':'110','currency':'TND'},'budget':{'budget':'180','currency':'TND'},
        'outfit_context':[i.model_dump() for i in context]})
    path=store_path();path.parent.mkdir(parents=True,exist_ok=True)
    wardrobe_path=path.parent/('bo4_farah_reference_wardrobe_'+uuid.uuid4().hex+'.json')
    wardrobe_path.write_text(json.dumps({request.user_id:[i.model_dump() for i in context+options[1:]]}))
    access=TestAccess(request.product)
    config=dict(access=access,wardrobe=LocalWardrobeProvider(wardrobe_path),storage_path=path,
                encoder=OfflineClipEncoder(),load_trained=True)
    with BO4ApplicationService.persistent(**config) as service:
        service.sync_wardrobe(access)
        first=service.analyze(access,request)
    # Fresh encoder/head instances; disk index reopens without re-indexing.
    config['encoder']=OfflineClipEncoder()
    with BO4ApplicationService.persistent(**config) as service:
        second=service.analyze(access,request)
    ranking=results(second)['bo4_farah_compatibility']['relative_ranking']
    assert ranking['scores']==pytest.approx(results(first)['bo4_farah_compatibility']['relative_ranking']['scores'],abs=1e-5)
    assert second['application_context']['trained_model_status']=='ready'
    assert second['decision']['recommendation']=='insufficient_information'
    assert not first['errors'] and not second['errors']
    print({'mode':'technical_polyvore_reference_not_personal_possessions','persisted_without_reindex':True,
           'raw_logits':ranking['scores'],'tool_calls':[r['tool_name'] for r in second['tool_results']]})
