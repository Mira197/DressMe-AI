"""Synthetic contract/coverage fixtures only; no cloud or model downloads."""
import logging
from decimal import localcontext
import pytest
from pydantic import ValidationError
from ai.agents.bo4_farah_smart_shopping.bo4_farah_api_schemas import UploadedItem
from ai.agents.bo4_farah_smart_shopping.scoring.bo4_farah_purchase_assessment import assess, compare_assessments
from ai.agents.bo4_farah_smart_shopping.bo4_farah_diagnostics import log_analysis
from ai.agents.bo4_farah_smart_shopping.tests.bo4_farah_test_api import api, upload


def item(n, category='outerwear', **attrs):
    return UploadedItem(image_id=f'{n:032x}',category=category,confirmed_attributes=attrs)


def run(candidate, wardrobe, selected=None, hashes=None):
    all_items=[candidate]+wardrobe+(selected or [])
    hashes=hashes or {i.image_id:i.image_id for i in all_items}
    return assess(candidate,wardrobe,hashes,selected=selected)


def test_confirmed_novelty_and_unknowns():
    c,w=item(1,color='beige'),item(2,color='noir')
    a=run(c,[w])
    assert a['attributes'][0]['status']=='new_in_snapshot'
    assert a['attributes'][0]['source']=='user_confirmed'
    assert all(x['status']=='unknown' for x in a['attributes'][1:])
    assert a['comparable_count']==1 and a['idea_count']==0


def test_partial_attributes_cannot_claim_global_novelty():
    a=run(item(1,color='beige'),[item(2,color='noir'),item(3)])
    assert a['attributes'][0]['status']=='partially_different'
    assert run(item(1,color='noir'),[item(2,color='noir')])['attributes'][0]['status']=='represented'


def test_exact_image_not_product_identity():
    c,w=item(1),item(2)
    a=run(c,[w],hashes={c.image_id:'same',w.image_id:'same'})
    assert a['exact_image_ids']==[w.image_id]
    assert 'product_identity' not in a


@pytest.mark.parametrize('category',[None,'outerwear','footwear'])
def test_empty_wardrobe(category):
    a=run(item(1,category),[])
    assert a['idea_count']==0 and a['category_status']=='unknown'


def test_bounded_deterministic_distinct_outfits():
    c=item(1)
    clothes=[item(n,'tops' if n<10 else 'bottoms' if n<20 else 'footwear') for n in range(2,25)]
    a=run(c,clothes)
    assert a==run(c,list(reversed(clothes)))
    assert a['idea_count']==6
    for idea in a['outfit_ideas']:
        assert len(set(idea['image_ids']))==4
        assert idea['image_ids'][0]==c.image_id
        assert idea['compatibility_validated'] is False
    assert len({tuple(i['image_ids']) for i in a['outfit_ideas']})==6


def test_bounded_pool_covers_optional_bags_accessories_and_multiple_items():
    candidate=item(1,'footwear')
    wardrobe=[item(n,'tops') for n in range(2,8)]
    wardrobe += [item(n,'bottoms') for n in range(8,13)]
    wardrobe += [item(n,'outerwear') for n in range(13,16)]
    wardrobe += [item(n,'bags') for n in range(16,19)]
    wardrobe += [item(n,'accessories') for n in range(19,22)]
    result=run(candidate,wardrobe)
    visible=result['outfit_ideas']
    used={identifier for idea in visible for identifier in idea['image_ids'][1:]}
    signatures={tuple(sorted(idea['categories'])) for idea in visible}
    assert len(visible)==6
    assert len(used)>=12
    assert {'bags','accessories'} <= {category for idea in visible for category in idea['categories']}
    assert len(signatures)>=3


def test_dress_not_combined_with_required_top_bottom():
    a=run(item(1,'dresses'),[item(2,'tops'),item(3,'bottoms'),item(4,'footwear')])
    assert a['idea_count']==1 and a['outfit_ideas'][0]['categories']==['dresses','footwear']


def test_no_candidate_self_or_duplicate_photos_in_ideas():
    c=item(1,'tops'); clothes=[item(2,'bottoms'),item(3,'footwear'),item(4,'bottoms')]
    hashes={i.image_id:i.image_id for i in [c]+clothes};hashes[clothes[-1].image_id]=hashes[clothes[0].image_id]
    a=run(c,clothes,hashes=hashes)
    assert a['idea_count']==1
    hashes[clothes[0].image_id]=hashes[c.image_id]
    hashes[clothes[-1].image_id]=hashes[c.image_id]
    assert run(c,clothes,hashes=hashes)['idea_count']==0


def test_unknown_candidate_cannot_generate_outfits():
    assert run(item(1,None),[item(2,'tops'),item(3,'bottoms'),item(4,'footwear')])['idea_count']==0


def test_selected_context_reports_self_image():
    c,w=item(1),item(2)
    a=run(c,[w],selected=[w],hashes={c.image_id:'same',w.image_id:'same'})
    assert a['selected_outfit']['self_image_present'] is True


def result(price, remaining, status='affordable'):
    return {'budget':{'price':price,'amount_difference':remaining,'status':status}}


@pytest.mark.parametrize('priority',['budget','novelty','outfits','replacement'])
def test_no_weighted_winner(priority):
    r=compare_assessments(result('110','70'),result('140','40'),priority)
    assert r['winner'] is None and r['global_score'] is None
    assert r['price_difference_a_minus_b']=='-30'


def test_budget_hard_constraint_and_missing_prices():
    r=compare_assessments(result('220','-40','exceeded'),result('110','70'),'budget')
    assert 'premier' in r['conclusion'] and r['winner'] is None
    assert compare_assessments(result(None,None),result('110','70'),'budget')['price_difference_a_minus_b'] is None
    assert 'deux' in compare_assessments(result('220','-40','exceeded'),result('210','-30','exceeded'),'budget')['conclusion']


def comparison_result(price, category, color, *, exact=(), ideas=3):
    return {**result(price, '70' if price else None, 'affordable' if price else 'unknown'),
            'candidate_source': {'category': category},
            'purchase_assessment': {
                'attributes': [{'attribute': 'color', 'candidate_value': color,
                                'status': 'unknown', 'source': 'user_confirmed',
                                'observation': color}] if color else [],
                'exact_image_ids': list(exact), 'idea_count': ideas},
            'compatibility': {'status': 'not_evaluated'}}


def test_comparison_objective_does_not_make_price_a_universal_winner():
    a = comparison_result('100', 'tops', 'noir')
    b = comparison_result('150', 'tops', 'bleu')
    assert compare_assessments(a, b, 'budget')['preferred_for_priority'] == 'A'
    for priority in ('novelty', 'outfits', 'replacement'):
        comparison = compare_assessments(a, b, priority)
        assert comparison['preferred_for_priority'] is None
        assert comparison['verdict_status'] == 'insufficient_or_not_comparable'


def test_different_categories_are_not_substitutable_by_default():
    comparison = compare_assessments(
        comparison_result('100', 'tops', 'noir'),
        comparison_result('100', 'footwear', 'noir'),
        'outfits')
    assert comparison['criteria']['category_function']['status'] == 'different_categories'
    assert comparison['verdict_status'] == 'insufficient_or_not_comparable'
    assert comparison['preferred_for_priority'] is None


def test_image_identity_is_separate_from_visual_redundancy_and_outfit_count():
    comparison = compare_assessments(
        comparison_result('100', 'tops', 'noir', exact=('wardrobe-image',), ideas=6),
        comparison_result('100', 'tops', 'bleu', ideas=1),
        'outfits')
    assert comparison['criteria']['identity']['status'] == 'same_verified_file_as_wardrobe'
    assert comparison['criteria']['redundancy']['a'] == 'same_verified_image_in_wardrobe'
    assert comparison['criteria']['complementarity']['status'] == 'not_evaluated'
    assert comparison['verdict_status'] == 'insufficient_or_not_comparable'


def test_decimal_difference_not_rounded_by_context():
    with localcontext() as ctx:
        ctx.prec=2
        assert compare_assessments(result('110.123','1'),result('100.121','2'),'budget')['price_difference_a_minus_b']=='10.002'


def test_attribute_validation():
    with pytest.raises(ValidationError): item(1,color='invented')
    with pytest.raises(ValidationError): item(1,fabric='silk')


def test_api_enrichment_and_comparison_no_cloud(api):
    client,_=api
    a,b,w=upload(client,'red'),upload(client,'blue'),upload(client,'green')
    shared={'wardrobe':[{'image_id':w,'category':'outerwear','confirmed_attributes':{'color':'noir'}}], 'budget':'180'}
    first={**shared,'candidate':{'image_id':a,'category':'outerwear','confirmed_attributes':{'color':'beige'}},'price':'110'}
    second={**shared,'candidate':{'image_id':b,'category':'outerwear'},'price':'220'}
    response=client.post('/bo4/compare',json={'a':first,'b':second,'priority':'budget'})
    assert response.status_code==200
    data=response.json()
    assert data['a']['budget']['amount_difference']=='70'
    assert data['b']['decision']['recommendation']=='skip'
    assert data['a']['compatibility']['score'] is None
    assert data['a']['purchase_assessment']['attributes'][0]['status']=='new_in_snapshot'
    second['provider']='groq'
    assert client.post('/bo4/compare',json={'a':first,'b':second}).status_code==422
    second['provider']='local';second['budget']='190'
    assert client.post('/bo4/compare',json={'a':first,'b':second}).status_code==422


def test_comparison_rejects_different_categories(api):
    client,_=api
    a,b=upload(client,'red'),upload(client,'blue')
    response=client.post('/bo4/compare',json={
        'a':{'candidate':{'image_id':a,'category':'outerwear'}},
        'b':{'candidate':{'image_id':b,'category':'footwear'}}})
    assert response.status_code==422
    assert response.json()['detail']=='comparison_category_mismatch'


def test_comparison_rejects_different_detected_usage(api):
    from fastapi.testclient import TestClient
    from PIL import Image
    from ai.agents.bo4_farah_smart_shopping.bo4_farah_api import create_app
    _,store=api
    class Detector:
        def identify(self,path):
            return {'category':'outerwear'}
        def describe_garment(self,path,category):
            with Image.open(path) as picture:
                red=picture.convert('RGB').getpixel((0,0))[0]>100
            return {'status':'estimated','values':{'usage':'business clothing' if red else 'athletic exercise clothing'}}
    with TestClient(create_app(store=store,encoder_factory=Detector)) as client:
        a,b=upload(client,'red'),upload(client,'blue')
        response=client.post('/bo4/compare',json={
            'a':{'candidate':{'image_id':a,'category':'outerwear'}},
            'b':{'candidate':{'image_id':b,'category':'outerwear'}}})
        assert response.status_code==422
        assert response.json()['detail']=='comparison_style_mismatch'


def test_debug_default_off_and_allowlist(monkeypatch,caplog):
    data={'tool_results':[], 'secret':'DO_NOT_LOG','message':'PRIVATE','image_path':'PRIVATE_PATH'}
    a=run(item(1),[])
    monkeypatch.delenv('BO4_FARAH_DEBUG',raising=False)
    with caplog.at_level(logging.INFO,logger='uvicorn.error'):log_analysis(data,a)
    assert 'bo4_analysis' not in caplog.text
    monkeypatch.setenv('BO4_FARAH_DEBUG','1')
    with caplog.at_level(logging.INFO,logger='uvicorn.error'):log_analysis(data,a)
    assert 'bo4_analysis' in caplog.text
    assert 'PRIVATE' not in caplog.text and 'DO_NOT_LOG' not in caplog.text



def test_conflicting_confirmations_for_identical_bytes():
    c,w=item(1,color='beige'),item(2,color='noir')
    a=run(c,[w],hashes={c.image_id:'same',w.image_id:'same'})
    assert a['attributes'][0]['status']=='conflicting_confirmations'


def test_compare_with_empty_wardrobe_and_unknown_prices(api):
    client,_=api
    a,b=upload(client,'red'),upload(client,'blue')
    result=client.post('/bo4/compare',json={'a':{'candidate':{'image_id':a}},'b':{'candidate':{'image_id':b}}})
    assert result.status_code==200
    result=result.json()
    assert result['a']['purchase_assessment']['idea_count']==0
    assert result['b']['budget']['status']=='unknown'
    assert result['winner'] is None


def test_automatic_attribute_evidence_not_mislabelled_as_confirmed():
    c,w=item(1),item(2)
    detections={c.image_id:{'color':'beige'},w.image_id:{'color':'noir'}}
    report=assess(c,[w],{c.image_id:'a',w.image_id:'b'},detected_attributes=detections)
    color=report['attributes'][0]
    assert color['status']=='new_in_snapshot'
    assert color['source']=='automatic_visual_estimate'
    assert 'beige' in color['observation'] and 'noir' in color['observation']
    declared=item(1,color='rouge')
    report=assess(declared,[w],{c.image_id:'a',w.image_id:'b'},detected_attributes=detections)
    assert report['attributes'][0]['candidate_value']=='rouge'


def test_budget_priority_produces_specific_conditional_choice():
    result_a,result_b=result('110','70'),result('150','30')
    comparison=compare_assessments(result_a,result_b,'budget')
    assert comparison['preferred_for_priority']=='A'
    assert '40 TND' in comparison['conclusion']
    assert comparison['winner'] is None
    assert comparison['insights']==['A coûte 40 TND de moins.']
    comparison=compare_assessments(result('220','-40','exceeded'),result('210','-30','exceeded'),'budget')
    assert 'deux' in comparison['conclusion'] and comparison['preferred_for_priority'] is None


def test_detected_colors_explain_real_comparison_without_fake_score():
    c,w=item(1),item(2)
    hashes={c.image_id:'a',w.image_id:'b'}
    a=result('110','70');b=result('150','30')
    a['purchase_assessment']=assess(c,[w],hashes,detected_attributes={c.image_id:{'color':'beige'},w.image_id:{'color':'noir'}})
    b['purchase_assessment']=assess(w,[c],hashes,detected_attributes={c.image_id:{'color':'noir'},w.image_id:{'color':'noir'}})
    comparison=compare_assessments(a,b,'novelty')
    assert any('A beige ; B noir' in text for text in comparison['insights'])
    assert any('différence de couleur' in text for text in comparison['insights'])
    assert comparison['global_score'] is None


def test_api_automatic_attributes_no_manual_fields_required(api):
    from fastapi.testclient import TestClient
    from ai.agents.bo4_farah_smart_shopping.bo4_farah_api import create_app
    from ai.agents.bo4_farah_smart_shopping.tests.bo4_farah_test_api import synthetic_image
    _,store=api
    class Detector:
        def __call__(self,path):return [1.0,0.0]
        def identify(self,path):return {'status':'suggested','item_label':'blazer','category':'outerwear','confidence':None}
        def detect_attributes(self,path,category):
            color='beige' if __import__('pathlib').Path(path).read_bytes()==synthetic_image('red') else 'noir'
            return {'status':'estimated','values':{'color':color,'pattern':'uni'}}
    with TestClient(create_app(store=store,encoder_factory=Detector)) as client:
        a,b,w=upload(client,'red'),upload(client,'blue'),upload(client,'green')
        shared={'wardrobe':[{'image_id':w}],'budget':'180'}
        first={**shared,'candidate':{'image_id':a},'price':'110'}
        second={**shared,'candidate':{'image_id':b},'price':'150'}
        response=client.post('/bo4/compare',json={'a':first,'b':second,'priority':'novelty'})
        assert response.status_code==200
        data=response.json()
        assert data['a']['candidate_source']['category_source']=='suggested'
        assert data['a']['purchase_assessment']['attributes'][0]['source']=='automatic_visual_estimate'
        assert data['preferred_for_priority']=='A'
        assert 'beige' in data['conclusion'] and 'noir' in data['conclusion']
        assert data['winner'] is None


def test_agent_proposals_use_entire_wardrobe_not_manual_selection(api):
    client,_=api
    candidate=upload(client,'red')
    clothes=[{'image_id':upload(client,color),'category':category} for color,category in
             [('green','tops'),('blue','tops'),('yellow','bottoms'),('purple','bottoms'),('white','footwear'),('black','footwear')]]
    base={'candidate':{'image_id':candidate,'category':'outerwear'},'wardrobe':clothes,'intended_occasion':'work'}
    automatic=client.post('/bo4/analyze',json=base)
    assert automatic.status_code==200
    automatic=automatic.json()['purchase_assessment']
    assert automatic['proposal_source']=='bo4_farah_wardrobe'
    assert automatic['idea_count']==3
    assert automatic['proposal_pool_count']==8
    assert automatic['proposal_ranking_status']=='not_evaluated'
    manual=client.post('/bo4/analyze',json={**base,'outfit_context':clothes[:1]})
    assert manual.status_code==200
    manual=manual.json()['purchase_assessment']
    assert manual['outfit_ideas']==automatic['outfit_ideas']
    assert manual['selected_outfit']['image_ids']==[candidate,clothes[0]['image_id']]
    assert manual['manual_context_affects_proposals'] is False
    assert all(i['intended_occasion_label']=='travail' for i in automatic['outfit_ideas'])


def test_evaluated_engine_can_rank_agent_proposals_when_explicitly_injected(api):
    from fastapi.testclient import TestClient
    from ai.agents.bo4_farah_smart_shopping.bo4_farah_api import create_app
    from ai.agents.bo4_farah_smart_shopping.scoring.bo4_farah_compatibility import CompatibilityResult
    _,store=api
    calls=[]
    class SyntheticEngine:
        def evaluate(self,context):
            calls.append(context)
            return CompatibilityResult(product_id=context.candidate.product_id,status='evaluated',
                score=len(calls)/100.0,method_reference='explicit_synthetic_test_not_a_real_model')
    with TestClient(create_app(store=store,encoder_factory=lambda:lambda path:[1.0,0.0],compatibility_engine=SyntheticEngine())) as client:
        candidate=upload(client,'red')
        clothes=[{'image_id':upload(client,color),'category':category} for color,category in
             [('green','tops'),('blue','tops'),('yellow','bottoms'),('purple','bottoms'),('white','footwear'),('black','footwear')]]
        response=client.post('/bo4/analyze',json={'candidate':{'image_id':candidate,'category':'outerwear'},'wardrobe':clothes})
        assert response.status_code==200
        report=response.json()['purchase_assessment']
        assert report['proposal_ranking_status']=='not_applicable'
        assert report.get('proposal_ranking_comparison') is None
        assert all(not i.get('ranking_evaluated',False) for i in report['outfit_ideas'])
        assert not calls


def test_type_aware_ranks_substitutable_candidates_on_same_context(api):
    from fastapi.testclient import TestClient
    from ai.agents.bo4_farah_smart_shopping.bo4_farah_api import create_app
    from ai.agents.bo4_farah_smart_shopping.scoring.bo4_farah_compatibility import CompatibilityResult
    _,store=api
    calls=[]
    class SyntheticEngine:
        def evaluate(self,context):
            calls.append(context)
            score={'candidate':.2,'first-top':.4,'second-top':.8}.get(
                context.candidate.product_id,.1)
            return CompatibilityResult(product_id=context.candidate.product_id,status='evaluated',
                score=score,method_reference='explicit_synthetic_test_not_a_real_model')
    with TestClient(create_app(store=store,encoder_factory=lambda:lambda path:[1.0,0.0],
                               compatibility_engine=SyntheticEngine())) as client:
        candidate=upload(client,'red')
        clothes=[{'image_id':upload(client,color),'category':category} for color,category in
             [('green','tops'),('blue','tops'),('yellow','bottoms'),('white','footwear')]]
        response=client.post('/bo4/analyze',json={
            'candidate':{'image_id':candidate,'category':'tops'},
            'wardrobe':clothes})
        assert response.status_code==200
        report=response.json()['purchase_assessment']
        assert report['proposal_ranking_status']=='evaluated'
        assert report['proposal_ranking_comparison']=='same_context_candidates'
        assert all(i['ranking_evaluated'] and i['candidate_count']>=2
                   for i in report['outfit_ideas'])
        assert calls and all(c.metadata['context_role']=='automatic_substitution_ranking'
                             for c in calls)


def test_manual_outfit_uses_same_injected_model_but_only_explicit_items():
    from ai.agents.bo4_farah_smart_shopping.bo4_farah_schemas import ShoppingRequest
    from ai.agents.bo4_farah_smart_shopping.bo4_farah_compatibility_tool import compatibility_tool
    from ai.agents.bo4_farah_smart_shopping.scoring.bo4_farah_compatibility import CompatibilityResult
    seen=[]
    class SyntheticEngine:
        def evaluate(self,context):
            seen.append(context)
            return CompatibilityResult(product_id=context.candidate.product_id,status='evaluated',score=0.2,
                method_reference='synthetic_only_not_a_trained_model')
    request=ShoppingRequest(user_id='synthetic',product={'product_id':'candidate'},
                            wardrobe_items=[{'product_id':'owned1'},{'product_id':'owned2'}],
                            outfit_context=[{'product_id':'owned2'}],intended_occasion='work')
    result=compatibility_tool(request,SyntheticEngine())
    assert result['status']=='evaluated'
    assert [i.product_id for i in seen[0].wardrobe_items]==['owned2']
    assert seen[0].metadata['context_role']=='manual_outfit'
    assert seen[0].metadata['intended_occasion']=='work'


def test_same_trainers_different_colour_are_not_proven_duplicates():
    c,w=item(1,category='footwear',color='noir'),item(2,category='footwear',color='blanc')
    profiles={i.image_id:{'garment_type':'casual sneakers','usage':'casual everyday clothing'} for i in (c,w)}
    result=assess(c,[w],{c.image_id:'first',w.image_id:'second'},
                  garment_types={i.image_id:'casual sneakers' for i in (c,w)},garment_profiles=profiles)
    pair=result['piece_comparisons'][0]
    axes={row['criterion']:row for row in pair['criteria']}
    assert axes['garment_type']['status']=='same' and axes['usage']['status']=='same'
    assert axes['color']['status']=='different'
    assert axes['pattern']['status']=='unknown'
    assert pair['product_identity_verified'] is False and pair['exact_image_match'] is False


def test_surface_texture_is_compared_without_claiming_fabric():
    a=run(item(1,texture='knitted'),[item(2,texture='smooth')])
    evidence=next(v for v in a['attributes'] if v['attribute']=='texture')
    assert evidence['candidate_value']=='knitted'
    assert evidence['status']=='new_in_snapshot'
    assert evidence['source']=='user_confirmed'
    unknown=run(item(3),[item(4,texture='smooth')])
    assert next(v for v in unknown['attributes'] if v['attribute']=='texture')['status']=='unknown'
