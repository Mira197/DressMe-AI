"""Season semantics and reviewed persistence; synthetic scores are not an accuracy study."""
from math import sqrt
from pathlib import Path
from tempfile import TemporaryDirectory
from uuid import uuid4
import pytest
from fastapi.testclient import TestClient
from ai.bo1_aya.bo1_aya_attribute_classifier import BO1AttributeClassifier, PROMPTS
from ai.bo1_aya.bo1_aya_clip_classifier import BO1ClipClassifier
from ai.bo1_aya.bo1_aya_seasons import season_matches, season_label
from ai.bo1_aya.bo1_aya_test_api import api, _add_indexed, _png
from ai.bo1_aya.bo1_aya_api import create_app
from ai.bo1_aya.bo1_aya_database import BO1_ROOT
from ai.bo1_aya.bo1_aya_test_agent import ScriptedModel

@pytest.mark.parametrize('value,yes,no',[
    ('all_seasons','winter','not_a_season'),('summer','summer','winter'),
    ('winter','winter','summer'),('spring+autumn','autumn','summer'),(None,'never','spring'),
])
def test_membership(value,yes,no):
    assert season_matches(value,yes) == (value is not None)
    assert not season_matches(value,no)
    assert not season_matches(value,'all_seasons') or value=='all_seasons'

@pytest.mark.parametrize('category,winner,expected',[
    ('jeans','all_seasons','all_seasons'),('shirt','all_seasons','all_seasons'),
    ('shoes','all_seasons','all_seasons'),('bag','all_seasons','all_seasons'),
    ('watch','all_seasons','all_seasons'),('dress','summer','summer'),
    ('coat','winter','winter'),('jacket','spring+autumn','spring+autumn'),
    ('coat','all_seasons',None),('jeans',None,None),
])
def test_visual_suggestions_need_review_and_do_not_invent_fabric(category,winner,expected,monkeypatch):
    classifier=BO1AttributeClassifier(BO1ClipClassifier())
    scores={name:.2 for name in PROMPTS['season']}
    if winner:scores[winner]=.6
    vectors=[]
    for name,templates in PROMPTS['season'].items():
        score=scores[name]
        vectors.extend([(score,sqrt(1-score*score),*([0.]*510))]*len(templates))
    monkeypatch.setattr(classifier,'_text_vectors',lambda _:tuple(vectors))
    suggestion=classifier.rank([1.,*([0.]*511)],'season',category=category)
    assert suggestion.predicted==expected
    assert suggestion.ambiguous  # Even a strong visual cue cannot confirm fabric/use.
    assert 'cannot establish' in suggestion.explanation

def correct(client,item,value):
    return client.post('/api/bo1-aya/garments/'+item['metadata']['garment_id']+'/season',json={
        'season':value,'expected_updated_at':item['updated_at'],
    })

def test_sunglasses_use_hint_requires_reliable_category_and_human_review():
    classifier=BO1AttributeClassifier(BO1ClipClassifier())
    result=classifier.rank([1.,*([0.]*511)],'season',category='sunglasses',category_reliable=True)
    assert result.predicted=='all_seasons' and result.ambiguous
    assert result.method=='category_use_hint' and result.matches==()
    assert 'not a photo measurement' in result.explanation

def test_uncertain_sunglasses_category_does_not_get_year_round_hint(monkeypatch):
    classifier=BO1AttributeClassifier(BO1ClipClassifier())
    vectors=[(1.,*([0.]*511))]*sum(len(p) for p in PROMPTS['season'].values())
    monkeypatch.setattr(classifier,'_text_vectors',lambda _:tuple(vectors))
    result=classifier.rank([1.,*([0.]*511)],'season',category='sunglasses',category_reliable=False)
    assert result.predicted is None and result.ambiguous and result.method=='clip_cosine'

def test_new_upload_accepts_reviewed_multi_season_choice(api):
    client,_=api
    staged=client.post('/api/bo1-aya/images/analyze',content=_png(),headers={'Content-Type':'image/png'})
    assert staged.status_code==200
    saved=client.post('/api/bo1-aya/images/'+staged.json()['analysis_id']+'/confirm',json={'category':'jacket','season':'spring+autumn'})
    assert saved.status_code==200 and saved.json()['metadata']['season']=='spring+autumn'
    assert saved.json()['metadata']['attribute_provenance']['season']=='confirmed'

def test_explicit_edit_preserves_other_attributes_and_rejects_stale_unknown_and_foreign(api):
    client,app=api
    metadata=_add_indexed(client,app,category='jeans',color='blue')
    path='/api/bo1-aya/garments/'+str(metadata.garment_id)
    original=client.get(path).json()
    saved=correct(client,original,'all_seasons')
    assert saved.status_code==200
    assert saved.json()['metadata']['attribute_provenance']['season']=='confirmed'
    assert saved.json()['metadata']['color']=='blue'
    from ai.bo1_aya.bo1_aya_tool_contracts import UpdateGarmentInput
    attempted=app.state.runner.business.update_garment(UpdateGarmentInput(garment_id=metadata.garment_id,season='winter'))
    assert attempted.status.value=='error' and attempted.error.code=='FORBIDDEN'
    assert client.get(path).json()['metadata']['season']=='all_seasons'
    assert correct(client,original,'winter').status_code==409
    assert correct(client,saved.json(),'spring+autumn').status_code==200  # aware/naive timestamp round trip
    current=client.get(path).json()
    assert current['metadata']['season']=='spring+autumn'
    assert correct(client,current,'all-weather').status_code==422
    assert client.post('/api/bo1-aya/garments/'+str(uuid4())+'/season',json={
        'season':'winter','expected_updated_at':current['updated_at']}).status_code==404
    foreign=_add_indexed(client,app,user_id=uuid4())
    assert client.post('/api/bo1-aya/garments/'+str(foreign.garment_id)+'/season',json={
        'season':'winter','expected_updated_at':current['updated_at']}).status_code==404
    unknown=correct(client,current,None)
    assert unknown.status_code==200 and unknown.json()['metadata']['season'] is None
    assert 'season' not in unknown.json()['metadata']['attribute_provenance']

def test_filtering_insights_and_restart_keep_confirmed_selections(monkeypatch):
    monkeypatch.setenv('BO1_ENABLE_DEV_API','1')
    with TemporaryDirectory(prefix='bo1_aya_seasons_',dir=BO1_ROOT) as directory:
        root=Path(directory)
        app=create_app(root=root,llm=ScriptedModel([]))
        with TestClient(app) as client:
            for value in ('all_seasons','summer','winter','spring+autumn',None):
                meta=_add_indexed(client,app,category='jeans')
                original=client.get('/api/bo1-aya/garments/'+str(meta.garment_id)).json()
                assert correct(client,original,value).status_code==200
            service=app.state.multimodal.wardrobe
            for season,count in [('spring',2),('autumn',2),('summer',2),('winter',2),('all_seasons',1)]:
                assert len(service.list_garments(app.state.principal,season=season))==count
                if season!='all_seasons':
                    dna=client.get('/api/bo1-aya/wardrobe/insights?season='+season).json()['dna']
                    assert dna['compatible_with_selected_season']==count
            before=client.get('/api/bo1-aya/garments?limit=100').json()
        with TestClient(create_app(root=root,llm=ScriptedModel([]))) as reopened:
            assert reopened.get('/api/bo1-aya/garments?limit=100').json()==before
    assert season_label('spring+autumn')=='Spring + Autumn'
    assert season_label('all_seasons')=='All Seasons'
