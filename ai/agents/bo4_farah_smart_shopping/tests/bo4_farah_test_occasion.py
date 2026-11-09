"""Synthetic occasion propagation tests: no cloud calls or fashion ground truth."""
import pytest
from ai.agents.bo4_farah_smart_shopping.bo4_farah_api import create_app
from ai.agents.bo4_farah_smart_shopping.tests.bo4_farah_test_api import api, upload


@pytest.mark.parametrize('occasion',['work','casual','sport','experimental_streetwear'])
def test_occasion_end_to_end(api,occasion):
    client,store=api
    ids=[upload(client,c) for c in ('red','white','blue','green','black')]
    calls=[]
    class Encoder:
        def __call__(self,path):return [1.0,0.0]
        def rank_occasion(self,received,paths):
            calls.append((received,paths))
            # Synthetic ranking deliberately changes by context, not a model claim.
            selected=str(store.resolve(ids[2 if received=='work' else 3])[0])
            return {'score':0.5 if selected in paths else 0.1,'method':'synthetic_test_only'}
    from fastapi.testclient import TestClient
    payload={'candidate':{'image_id':ids[0],'category':'outerwear'},
             'wardrobe':[{'image_id':i,'category':c} for i,c in zip(ids[1:],['tops','bottoms','bottoms','footwear'])],
             'intended_occasion':occasion,'price':'110','budget':'180'}
    with TestClient(create_app(store=store,encoder_factory=Encoder)) as app:
        response=app.post('/bo4/analyze',json=payload)
    assert response.status_code==200
    data=response.json();assessment=data['purchase_assessment']
    assert assessment['intended_occasion']==occasion
    assert assessment['proposal_ranking_status']=='not_evaluated'
    if occasion=='experimental_streetwear':
        assert not calls and assessment['occasion_status']=='unrestricted_diversity'
    else:
        assert calls and all(c[0]==occasion for c in calls)
        assert assessment['occasion_status']=='exploratory_relevance'
        expected=ids[2 if occasion=='work' else 3]
        assert expected in assessment['outfit_ideas'][0]['image_ids']
    assert all(not i['compatibility_validated'] for i in assessment['outfit_ideas'])


def test_missing_context_model_is_not_silent(api):
    client,_=api
    candidate=upload(client)
    response=client.post('/bo4/analyze',json={'candidate':{'image_id':candidate,'category':'outerwear'},'intended_occasion':'work'})
    assert response.status_code==200
    assert response.json()['purchase_assessment']['occasion_status']=='unavailable'


def test_frontend_occasion_contract():
    from pathlib import Path
    page=Path('frontend/src/pages/bo4_farah_ShoppingPage.tsx').read_text(encoding='utf-8')
    assert 'intended_occasion:occasion' in page
    assert 'value="sport"' in page and 'value="experimental_streetwear"' in page
    assert 'value="casual"' in page
    assert 'setOccasion' in page and 'invalidate()' in page


def test_detected_subtype_reaches_attribute_prompts(api):
    client,store=api
    token=upload(client)
    seen=[]
    class Detector:
        def identify(self,path):return {'category':'bottoms','item_label':'short'}
        def detect_attributes(self,path,*,category,item_label=None):
            seen.append((category,item_label))
            return {'status':'estimated','values':{'color':'vert'}}
    from fastapi.testclient import TestClient
    with TestClient(create_app(store=store,encoder_factory=Detector)) as app:
        result=app.post('/bo4/images/'+token+'/identify')
    assert result.status_code==200 and seen==[('bottoms','short')]
    assert result.json()['item_label']=='short'


def test_structural_coverage_is_not_style_validation():
    from types import SimpleNamespace as Item
    from ai.agents.bo4_farah_smart_shopping.scoring.bo4_farah_purchase_assessment import propose_outfits
    candidate=Item(image_id='a',category='outerwear')
    wardrobe=[Item(image_id=i,category=c) for i,c in [('b','tops'),('c','bottoms'),('d','footwear')]]
    ideas=propose_outfits(candidate,wardrobe,dict(a='1',b='2',c='3',d='4'))
    assert ideas[0]['composition_status']=='structural_candidate_only'
    assert ideas[0]['compatibility_validated'] is False


def test_known_blocking_occasion_constraint_removes_clearly_incompatible_option():
    from types import SimpleNamespace as Item
    from ai.agents.bo4_farah_smart_shopping.scoring.bo4_farah_purchase_assessment import propose_outfits
    candidate=Item(image_id='candidate',category='dresses')
    wardrobe=[
        Item(image_id='heels',category='footwear'),
        Item(image_id='sneakers',category='footwear'),
    ]
    profiles={
        'candidate': {'garment_type':'casual dress','usage':'casual everyday clothing'},
        'heels': {'garment_type':'high heels','usage':'formal occasion clothing'},
        'sneakers': {'garment_type':'casual sneakers','usage':'casual everyday clothing'},
    }
    ideas=propose_outfits(candidate,wardrobe,
                          {'candidate':'candidate','heels':'heels','sneakers':'sneakers'},
                          pool_limit=10,profiles=profiles,intended_occasion='sport')
    assert ideas
    assert all('heels' not in idea['image_ids'] for idea in ideas)
    assert all(idea['occasion_admissibility']['status']=='admissible' for idea in ideas)


def test_unknown_occasion_attributes_are_not_treated_as_blocking():
    from types import SimpleNamespace as Item
    from ai.agents.bo4_farah_smart_shopping.scoring.bo4_farah_purchase_assessment import propose_outfits
    candidate=Item(image_id='candidate',category='dresses')
    shoe=Item(image_id='shoe',category='footwear')
    ideas=propose_outfits(candidate,[shoe],{'candidate':'candidate','shoe':'shoe'},
                          profiles={},intended_occasion='sport')
    assert len(ideas)==1
    assert ideas[0]['occasion_admissibility']['status']=='admissible'
    assert ideas[0]['occasion_admissibility']['unknown_reasons']


def test_evidence_tradeoffs_are_not_mean_only_or_weighted_winners():
    from ai.agents.bo4_farah_smart_shopping.scoring.bo4_farah_purchase_assessment import select_evidence_ideas
    def idea(name,mean,weakest,learned):
        return {'image_ids':['candidate',name],'occasion_evidence':{'score':mean,'weakest_item_score':weakest},
                'compatibility_validated':True,'score':learned}
    a=idea('high_mean_weak_member',.8,.1,.9)
    b=idea('better_weak_member',.6,.5,.7)
    c=idea('dominated',.4,.05,.2)
    results=select_evidence_ideas([c,a,b])
    assert results[0]['presentation_layer']==results[1]['presentation_layer']==0
    assert len(results)==2
    assert {r['image_ids'][1] for r in results[:2]}=={'high_mean_weak_member','better_weak_member'}
    assert all(r['ranking_interpretation']=='evidence_tradeoff_not_validated_best_outfit' for r in results)


def test_content_order_survives_new_upload_ids():
    from types import SimpleNamespace as Item
    from ai.agents.bo4_farah_smart_shopping.scoring.bo4_farah_purchase_assessment import propose_outfits
    def build(ids):
        c=Item(image_id=ids[0],category='outerwear')
        rows=[Item(image_id=i,category=t) for i,t in zip(ids[1:],['tops','tops','bottoms','footwear'])]
        hashes=dict(zip(ids,['c','b','a','d','e']))
        return [[hashes[i] for i in q['image_ids']] for q in propose_outfits(c,rows,hashes)]
    assert build(['1','2','3','4','5'])==build(['z','y','x','w','v'])


def test_profile_estimates_not_universal_fashion_rules():
    from ai.agents.bo4_farah_smart_shopping.scoring.bo4_farah_purchase_assessment import outfit_observations
    rows=outfit_observations([{'usage':'business clothing'},{'usage':'athletic exercise clothing'},None])
    assert 'bureau' in rows[0] and 'sport' in rows[0]
    assert 'pas une compatibilité démontrée' in rows[1]
    assert 'Certaines pièces' in rows[2]


def test_api_preserves_profile_and_confirmed_attribute_priority(api):
    client,store=api
    ids=[upload(client,c) for c in ('red','white','blue','black')]
    class Detector:
        def __call__(self,path):return [1.0,0.0]
        def identify(self,path):return {'category':'bottoms','item_label':'short'}
        def describe_garment(self,path,*,category):
            return {'status':'estimated','values':{'garment_type':'athletic shorts','usage':'athletic exercise clothing'}}
        def detect_attributes(self,path,*,category,item_label=None):return {'values':{'color':'jaune'}}
    from fastapi.testclient import TestClient
    with TestClient(create_app(store=store,encoder_factory=Detector)) as app:
        payload={'candidate':{'image_id':ids[0],'category':'outerwear','confirmed_attributes':{'color':'vert'}},
                 'wardrobe':[{'image_id':i,'category':c} for i,c in zip(ids[1:],['tops','bottoms','footwear'])]}
        response=app.post('/bo4/analyze',json=payload)
    assert response.status_code==200
    idea=response.json()['purchase_assessment']['outfit_ideas'][0]
    profile=idea['garment_evidence'][0]
    assert profile['color']=='vert' and profile['confirmed_fields']==['color']
    assert profile['usage']=='athletic exercise clothing' and profile['calibrated'] is False
    assert idea['compatibility_validated'] is False


def test_compatibility_engine_does_not_erase_occasion_evidence(api):
    client,store=api
    ids=[upload(client,c) for c in ('red','white','blue','green','black')]
    class Encoder:
        def __call__(self,path):return [1.0,0.0]
        def rank_occasion(self,occasion,paths):
            score=.8 if str(store.resolve(ids[2])[0]) in paths else .2
            return {'score':score,'weakest_item_score':score,'method':'synthetic_context'}
    from ai.agents.bo4_farah_smart_shopping.scoring.bo4_farah_compatibility import CompatibilityResult
    class Engine:
        def evaluate(self,context):
            score=.1 if any(i.product_id==ids[2] for i in context.wardrobe_items) else .9
            return CompatibilityResult(product_id=context.candidate.product_id,status='evaluated',score=score,method_reference='synthetic_compatibility')
    from fastapi.testclient import TestClient
    with TestClient(create_app(store=store,encoder_factory=Encoder,compatibility_engine=Engine())) as app:
        result=app.post('/bo4/analyze',json={'candidate':{'image_id':ids[0],'category':'outerwear'},
            'wardrobe':[{'image_id':i,'category':c} for i,c in zip(ids[1:],['tops','bottoms','bottoms','footwear'])],
            'intended_occasion':'work'})
    assert result.status_code==200
    assessment=result.json()['purchase_assessment']
    assert assessment['proposal_selection_method']=='pareto_context_compatibility_diversity_v1'
    assert all(i['occasion_evidence'] for i in assessment['outfit_ideas'])
    assert all(i['presentation_layer']==0 for i in assessment['outfit_ideas'])


def test_optional_profile_failure_preserves_identification(api):
    client,store=api
    token=upload(client)
    class Detector:
        def identify(self,path):return {'category':'tops','item_label':'chemise'}
        def describe_garment(self,path,*,category):raise RuntimeError('synthetic failure')
    from fastapi.testclient import TestClient
    with TestClient(create_app(store=store,encoder_factory=Detector)) as app:
        result=app.post('/bo4/images/'+token+'/identify')
    assert result.status_code==200 and result.json()['item_label']=='chemise'
    assert result.json()['garment_profile']['status']=='unavailable'


def test_wardrobe_is_never_one_implicit_outfit():
    from ai.agents.bo4_farah_smart_shopping.bo4_farah_schemas import ShoppingRequest
    from ai.agents.bo4_farah_smart_shopping.bo4_farah_compatibility_tool import compatibility_tool
    class Engine:
        def evaluate(self,context):raise AssertionError('Entire wardrobe must not be evaluated as one outfit')
    request=ShoppingRequest(user_id='synthetic',product={'product_id':'candidate'},
        wardrobe_items=[{'product_id':'top'},{'product_id':'dress'},{'product_id':'shorts'}])
    result=compatibility_tool(request,Engine())
    assert result['status']=='not_evaluated' and result['score'] is None
    assert result['reasons']==['explicit_outfit_context_required']
