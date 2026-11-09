"""Verify the alpha-only experimental intervention, without model inference."""
import numpy as np
from PIL import Image
import pytest
from ai.bo1_aya.bo1_aya_segmentation_3d_ab import paired_inputs


def test_identical_rgb_and_shared_framing_despite_different_alpha_extent():
    source=Image.fromarray(np.arange(40*30*3,dtype=np.uint8).reshape(40,30,3))
    a=np.zeros((40,30),dtype=np.uint8);a[20:35,10:20]=255
    b=a.copy();b[2:20,14:16]=255
    result,info=paired_inputs(source,{'u2net':Image.fromarray(a),'birefnet':Image.fromarray(b)},size=128)
    assert info['common_bbox_xyxy']==(10,2,20,35)
    u,v=np.asarray(result['u2net']),np.asarray(result['birefnet'])
    np.testing.assert_array_equal(u[:,:,:3],v[:,:,:3])
    assert not np.array_equal(u[:,:,3],v[:,:,3])
    assert info['per_mask_recrop'] is False


def test_mask_rgb_never_replaces_original_photo_rgb():
    source=Image.new('RGB',(20,20),(200,100,50))
    mask=Image.new('RGBA',(20,20),(0,255,0,255))
    result,_=paired_inputs(source,{'u2net':mask.getchannel('A'),'birefnet':mask.getchannel('A')},size=64)
    assert tuple(np.asarray(result['u2net'])[32,32,:3])==(200,100,50)


def test_wrong_mask_size_is_rejected():
    with pytest.raises(ValueError,match='dimensions'):
        paired_inputs(Image.new('RGB',(20,20)),{'u2net':Image.new('L',(21,20)),'birefnet':Image.new('L',(20,20))})


def test_empty_masks_do_not_produce_a_fake_reconstruction():
    with pytest.raises(ValueError,match='Empty'):
        paired_inputs(Image.new('RGB',(20,20)),{'u2net':Image.new('L',(20,20)),'birefnet':Image.new('L',(20,20))})
