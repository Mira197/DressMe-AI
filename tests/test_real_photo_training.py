import json
import numpy as np
from ai.vision.fashionpedia_data import target_labels
from ai.vision.real_photo_head import train_linear,model_scores,review_threshold


def test_only_human_product_annotations_create_targets():
    categories={6:'pants',4:'jacket',31:'sleeve'}
    assert target_labels({'category_id':31,'attribute_ids':[131]},categories)=={}
    assert target_labels({'category_id':6,'attribute_ids':[131]},categories)['pants_style']=='baggy'
    assert target_labels({'category_id':6,'attribute_ids':[132]},categories)['pants_style']=='baggy'
    assert 'pants_style' not in target_labels({'category_id':6,'attribute_ids':[]},categories)
    assert 'pants_style' not in target_labels({'category_id':6,'attribute_ids':[131,135]},categories)
    assert target_labels({'category_id':4,'attribute_ids':[138]},categories)['top_fit']=='oversized'
    assert not any('color' in key for key in target_labels({'category_id':4,'attribute_ids':[138]},categories))


def test_supervised_linear_training_learns_independent_labels():
    rng=np.random.default_rng(42)
    x=np.vstack([rng.normal(-2,.1,(30,4)),rng.normal(2,.1,(30,4))])
    labels=['a']*30+['b']*30
    model=train_linear(x,labels,['a','b'],1.)
    test=np.array([[-2,-2,-2,-2],[2,2,2,2]])
    assert np.argmax(model_scores(model,test),axis=1).tolist()==[0,1]


def test_validation_gate_rejects_uncertain_or_incorrect_models():
    scores=np.tile([[1.,0.],[0.,1.]],(20,1))
    labels=['a','b']*20
    gate=review_threshold(scores,labels,['a','b'])
    assert gate and gate['validation_precision']==1 and gate['validation_accepted']==40
    assert review_threshold(scores,['b','a']*20,['a','b']) is None


def test_real_photo_head_activation_and_safe_fallback(tmp_path,monkeypatch):
    from ai.vision import real_photo_head as module
    monkeypatch.setattr(module,'DIRECTORY',tmp_path)
    weights=np.zeros((512,2));weights[0]=[1,-1]
    np.savez_compressed(tmp_path/'coarse_type.npz',mean=np.zeros(512),scale=np.ones(512),weights=weights,bias=np.zeros(2),labels=np.array(['watch','bag']))
    registry={'tasks':{'coarse_type':{'active':True,'allowed_labels':['watch','bag'],'margin_threshold':.5}}}
    (tmp_path/'registry.json').write_text(json.dumps(registry))
    module.load_heads.cache_clear()
    try:
        vector=np.zeros(512);vector[0]=1
        assert module.predict_real('coarse_type',vector)['label']=='watch'
        assert module.predict_real('coarse_type',np.zeros(512)) is None
        assert module.predict_real('coarse_type',np.ones(2)) is None
        registry['tasks']['coarse_type']['active']=False
        (tmp_path/'registry.json').write_text(json.dumps(registry));module.load_heads.cache_clear()
        assert module.predict_real('coarse_type',vector) is None
        (tmp_path/'registry.json').write_text('broken');module.load_heads.cache_clear()
        assert module.predict_real('coarse_type',vector) is None
    finally:module.load_heads.cache_clear()


def test_archive_member_crc_and_encryption_checks(monkeypatch):
    import io,zipfile,pytest
    from ai.vision import fashionpedia_data as module
    buffer=io.BytesIO()
    with zipfile.ZipFile(buffer,'w',compression=zipfile.ZIP_DEFLATED) as archive:
        archive.writestr('train/sample.jpg',b'verified image bytes')
    raw=buffer.getvalue()
    with zipfile.ZipFile(io.BytesIO(raw)) as archive:info=archive.getinfo('train/sample.jpg')
    source=object.__new__(module.RemoteImages);source.url='memory';source.etag=None;source.members={'sample.jpg':info}
    monkeypatch.setattr(module,'range_bytes',lambda url,start,length,etag=None:raw[start:start+length])
    assert source.read('sample.jpg')==b'verified image bytes'
    info.CRC=0
    with pytest.raises(ValueError,match='CRC'):source.read('sample.jpg')
    info.flag_bits=1
    with pytest.raises(ValueError,match='Encrypted'):source.read('sample.jpg')


def test_partial_style_head_does_not_override_untrained_labels(tmp_path,monkeypatch):
    from ai.vision import real_photo_head as module
    monkeypatch.setattr(module,'DIRECTORY',tmp_path)
    weights=np.zeros((512,2));weights[0]=[1,-1]
    np.savez_compressed(tmp_path/'top_fit.npz',mean=np.zeros(512),scale=np.ones(512),weights=weights,bias=np.zeros(2),labels=np.array(['fitted','regular fit']))
    (tmp_path/'registry.json').write_text(json.dumps({'tasks':{'top_fit':{'active':True,'allowed_labels':['fitted','regular fit'],'margin_threshold':.5}}}))
    module.load_heads.cache_clear()
    try:
        vector=np.zeros(512);vector[0]=1
        assert module.predict_style('shirts',vector,baseline_style='fitted')['label']=='fitted'
        assert module.predict_style('shirts',vector,baseline_style='oversized') is None
        assert module.predict_style('shirts',vector,requested_style='cropped') is None
    finally:module.load_heads.cache_clear()


def test_real_photo_agreement_supports_review_without_forcing_types():
    from ai.vision.outfit_review import assess_piece
    categories={'jeans':'Bottoms','dresses':'Dresses'}
    item={'kind':'jeans','detection_score':.3,'real_type_agrees':True,'real_type_label':'pants'}
    assert not assess_piece(item,categories)['needs_review']
    conflict=assess_piece({**item,'real_type_agrees':False,'real_type_label':'dress'},categories)
    assert conflict['kind']=='jeans'
    assert conflict['needs_review'] and conflict['review_exclude_default']


def test_downloaded_training_sample_has_disjoint_photo_groups_and_real_labels():
    from pathlib import Path
    import pytest
    from ai.vision.fashionpedia_data import ALLOWED_LICENSES
    path=Path(__file__).resolve().parents[1]/'data/processed/fashionpedia/manifest.json'
    if not path.is_file():pytest.skip('Real training data not installed on this checkout')
    manifest=json.loads(path.read_text(encoding='utf-8'))
    groups={name:{r['image_hash'] for r in manifest['samples'] if r['split']==name} for name in ['train','validation','test']}
    assert not groups['train']&groups['validation']
    assert not (groups['train']|groups['validation'])&groups['test']
    assert not manifest['user_images_used'] and not manifest['synthetic_images_used']
    assert all(row['category_id']<=26 and row['license']['id'] in ALLOWED_LICENSES for row in manifest['samples'])


def test_real_photo_head_requires_independent_consensus_before_contradicting_type(monkeypatch):
    from ai.vision import real_photo_head as module
    monkeypatch.setattr(module,'load_heads',lambda:{'coarse_type':({}, {'allowed_labels':['top, t-shirt, sweatshirt','dress']})})
    monkeypatch.setattr(module,'predict_real',lambda task,vector:{'label':'dress','margin':.5,'score':.9})
    vector=np.zeros(512)
    assert module.verify_kind('tshirts',vector) is None
    assert module.verify_kind('tshirts',vector,'necklaces',.8,.2) is None
    assert module.verify_kind('tshirts',vector,'dresses',.8,.01) is None
    assert module.verify_kind('tshirts',vector,'dresses',.8,.2)['agrees'] is False
    monkeypatch.setattr(module,'predict_real',lambda task,vector:{'label':'top, t-shirt, sweatshirt','margin':.5,'score':.9})
    assert module.verify_kind('tshirts',vector)['agrees'] is True
