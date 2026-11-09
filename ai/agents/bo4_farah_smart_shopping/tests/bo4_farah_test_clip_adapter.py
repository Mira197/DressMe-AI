"""Injected unit encoders; real model integration explicitly opt-in and offline."""
import math
import os
import shutil
import socket
import uuid
from pathlib import Path
from types import SimpleNamespace

import pytest
import torch
from PIL import Image

from ai.agents.bo4_farah_smart_shopping.vision.bo4_farah_clip_adapter import (
    OfflineClipEncoder, ClipUnavailableError, normalized_features, local_snapshot,
)
from ai.agents.bo4_farah_smart_shopping.data.bo4_farah_dataset_validator import BO4_ROOT
from ai.agents.bo4_farah_smart_shopping.data.bo4_farah_polyvore_parquet_inspector import _hash
from ai.agents.bo4_farah_smart_shopping.bo4_farah_redundancy_tool import redundancy_tool
from ai.agents.bo4_farah_smart_shopping.bo4_farah_schemas import ShoppingRequest


@pytest.mark.parametrize('target,category', [('blazer','outerwear'), ('an object that is not clothing or a fashion accessory',None)])
def test_zero_shot_suggestions_are_local_uncalibrated_and_cached(monkeypatch,target,category):
    """Synthetic feature tensors only; no real classification claims."""
    calls=[];prompts=[]
    class Model:
        def get_text_features(self,**kwargs):
            calls.append(True)
            vectors=torch.zeros((len(prompts),512))
            vectors[:,1]=1
            target_index=prompts.index(f'A photo of {target}.')
            vectors[target_index,1]=0
            vectors[target_index,0]=1
            return SimpleNamespace(pooler_output=vectors)
    def processor(**kwargs):
        assert kwargs['padding'] is True
        prompts[:]=kwargs['text']
        assert f'A photo of {target}.' in prompts
        return {'input_ids':torch.ones((len(prompts),4),dtype=torch.long)}
    adapter=OfflineClipEncoder(device='cpu')
    adapter.model=Model()
    adapter.processor=processor
    monkeypatch.setattr(OfflineClipEncoder,'__call__',lambda self,path:[1.0]+[0.0]*511)
    result=adapter.identify('synthetic_not_a_real_image')
    adapter.identify('synthetic_not_a_real_image')
    assert result['category']==category
    assert result['confidence'] is None
    assert result['status']==('unknown' if category is None else 'suggested')
    assert len(calls)==1


@pytest.fixture(autouse=True)
def no_network(monkeypatch):
    def blocked(*a, **k):
        raise AssertionError('Network forbidden')
    monkeypatch.setattr(socket, 'create_connection', blocked)
    monkeypatch.setattr(socket.socket, 'connect', blocked)


@pytest.fixture
def local():
    folder = BO4_ROOT/('bo4_farah_test_clip_adapter_'+uuid.uuid4().hex)
    folder.mkdir()
    image = folder/'bo4_farah_synthetic.png'
    Image.new('RGB',(5,5),'red').save(image)
    try:
        yield folder, image
    finally:
        shutil.rmtree(folder)


def encoder(*, projection=512, output=None, fail=False):
    class Model:
        config = SimpleNamespace(projection_dim=projection)
        def eval(self):
            return self
        def get_image_features(self, **kwargs):
            return output if output is not None else SimpleNamespace(pooler_output=torch.ones(1,512))
    def load_model():
        if fail:
            raise OSError('synthetic missing weights')
        return Model()
    def processor(**kwargs):
        assert kwargs['images'].mode == 'RGB'
        return {'pixel_values':torch.ones(1,3,5,5)}
    return OfflineClipEncoder(model_loader=load_model, processor_loader=lambda:processor, device='cpu')


@pytest.mark.parametrize('structured',[True,False])
def test_tensor_and_projected_output_normalization(structured):
    features = torch.full((1,512),2.0)
    value = SimpleNamespace(pooler_output=features) if structured else features
    result = normalized_features(value)
    assert len(result) == 512
    assert math.hypot(*result) == pytest.approx(1.0)
    assert result[0] == pytest.approx(1/math.sqrt(512))


@pytest.mark.parametrize('bad',[torch.zeros(1,512),torch.full((1,512),float('nan')),
                               torch.full((1,512),float('inf')),torch.ones(1,768),torch.ones(512)])
def test_invalid_features(bad):
    with pytest.raises(ValueError):
        normalized_features(bad)


def test_incompatible_output_and_model(local):
    with pytest.raises(ClipUnavailableError):
        normalized_features(SimpleNamespace(last_hidden_state=torch.ones(1,512)))
    with pytest.raises(ClipUnavailableError,match='dimension_incompatible'):
        encoder(projection=768)(str(local[1]))


def test_missing_cache_and_model(local):
    folder, _ = local
    with pytest.raises(ClipUnavailableError,match='cache_absent'):
        local_snapshot(folder/'bo4_farah_absent')
    with pytest.raises(ClipUnavailableError,match='revision_reference_absent'):
        local_snapshot(folder)
    with pytest.raises(ClipUnavailableError,match='offline_model_loading_failed:OSError'):
        encoder(fail=True)(str(local[1]))


def test_missing_weights_in_cache(local):
    folder, _ = local
    repo = folder/'bo4_farah_hub/models--openai--clip-vit-base-patch32'
    (repo/'refs').mkdir(parents=True)
    (repo/'refs/main').write_text('a'*40)
    with pytest.raises(ClipUnavailableError,match='model_or_processor_files_absent'):
        local_snapshot(folder)


def test_images_and_read_only(local):
    folder, path = local
    before = _hash(path)
    value = encoder()(str(path))
    assert math.hypot(*value) == pytest.approx(1.0)
    assert _hash(path) == before
    with pytest.raises(FileNotFoundError):
        encoder()(str(folder/'bo4_farah_absent.png'))
    path.write_bytes(b'synthetic corrupt image')
    with pytest.raises(ValueError,match='unreadable'):
        encoder()(str(path))
    with pytest.raises(ValueError,match='BO4'):
        encoder()(str(BO4_ROOT.parent/'bo4_farah_outside.png'))


def test_redundancy_real_encoder_injection_contract(local):
    path = str(local[1])
    request = ShoppingRequest.model_validate({'user_id':'synthetic','product':{
        'product_id':'synthetic-candidate','image_path':path,'category':'tops'},
        'wardrobe_items':[{'product_id':'synthetic-owned','image_path':path,'category':'tops'}]})
    measured = redundancy_tool(request, encoder())
    assert measured['status'] == 'ranked'
    assert measured['matches'][0]['cosine_similarity'] == pytest.approx(1.0)
    unavailable = redundancy_tool(request, encoder(fail=True))
    assert unavailable['status'] == 'unavailable' and unavailable['score'] is None
    request.wardrobe_items[0].category = 'bottoms'
    def not_called(_):
        pytest.fail('Cross-category images must not be encoded')
    assert redundancy_tool(request, not_called)['status'] == 'no_comparable_items'


@pytest.mark.skipif(os.environ.get('BO4_FARAH_RUN_CLIP_INTEGRATION') != '1',
                    reason='Real CLIP integration requires explicit opt-in')
def test_real_offline_polyvore_encoding():
    try:
        local_snapshot()
    except ClipUnavailableError:
        pytest.skip('Local model weights unavailable')
    path = BO4_ROOT/'data/bo4_farah_polyvore_compatibility_sample/bo4_farah_item_033.jpg'
    if not path.is_file():
        pytest.skip('Authorized Polyvore local image absent')
    before = _hash(path)
    real = OfflineClipEncoder()
    result = real(str(path))
    assert len(result) == 512 and math.hypot(*result) == pytest.approx(1.0,abs=1e-6)
    assert _hash(path) == before


def test_automatic_attributes_are_local_top_ranked_and_cached(monkeypatch):
    calls=[]
    class Model:
        def get_text_features(self,**kwargs):
            count=kwargs['input_ids'].shape[0];calls.append(count)
            vectors=torch.zeros((count,512));vectors[:,1]=1
            vectors[0,1]=0;vectors[0,0]=1
            return SimpleNamespace(pooler_output=vectors)
    def processor(**kwargs):
        assert all('jacket or coat' in p for p in kwargs['text'])
        return {'input_ids':torch.ones((len(kwargs['text']),4),dtype=torch.long)}
    adapter=OfflineClipEncoder(device='cpu');adapter.model=Model();adapter.processor=processor
    monkeypatch.setattr(OfflineClipEncoder,'__call__',lambda self,path:[1.0]+[0.0]*511)
    result=adapter.detect_attributes('explicit_synthetic_fixture',category='outerwear')
    assert result['values']=={'color':'noir','pattern':'uni','texture':'smooth','silhouette':'ajustée','length':'courte'}
    assert result['calibrated'] is False
    assert all(v['confidence'] is None for v in result['measurements'].values())
    assert adapter.detect_attributes('explicit_synthetic_fixture',category='outerwear')==result
    assert calls==[11,4,5,3,3]
    assert adapter.detect_attributes('explicit_synthetic_fixture',category=None)['values']=={}


def test_scarf_attributes_use_scarf_prompts_without_garment_cut(monkeypatch):
    prompts=[]
    class Model:
        def get_text_features(self, **kwargs):
            vectors=torch.zeros((kwargs['input_ids'].shape[0],512));vectors[:,0]=1
            return SimpleNamespace(pooler_output=vectors)
    def processor(**kwargs):
        prompts.extend(kwargs['text'])
        return {'input_ids':torch.ones((len(kwargs['text']),4),dtype=torch.long)}
    adapter=OfflineClipEncoder(device='cpu');adapter.model=Model();adapter.processor=processor
    monkeypatch.setattr(OfflineClipEncoder,'__call__',lambda self,path:[1.0]+[0.0]*511)
    result=adapter.detect_attributes('explicit_synthetic_fixture',category='accessories',item_label='scarf')
    assert set(result['values'])=={'color','pattern','texture'}
    assert all('scarf' in prompt for prompt in prompts)
    assert result['calibrated'] is False


def test_footwear_laces_cannot_become_an_automatic_checked_pattern(monkeypatch):
    class Model:
        def get_text_features(self, **kwargs):
            vectors=torch.zeros((kwargs['input_ids'].shape[0],512));vectors[:,0]=1
            return SimpleNamespace(pooler_output=vectors)
    adapter=OfflineClipEncoder(device='cpu');adapter.model=Model()
    adapter.processor=lambda **kwargs:{'input_ids':torch.ones((len(kwargs['text']),4),dtype=torch.long)}
    monkeypatch.setattr(OfflineClipEncoder,'__call__',lambda self,path:[1.0]+[0.0]*511)
    result=adapter.detect_attributes('explicit_synthetic_fixture',category='footwear')
    assert set(result['values'])=={'color','texture'}
    assert 'pattern' not in result['measurements']
