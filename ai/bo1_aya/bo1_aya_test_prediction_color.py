"""Photometric statistics and abstention checks, no training or real inference."""
import numpy as np
from ai.bo1_aya.bo1_aya_prediction_color import estimate_response


def test_global_response_reduces_known_visible_exposure_bias_without_clipping():
    pred=np.full((64,64,3),.5);target=pred*.5;core=np.ones((64,64),bool)
    vertices=np.array([[.3,.5,.7],[.6,.2,.4]])
    gain,report=estimate_response(pred,target,core,vertices)
    assert report['accepted']
    np.testing.assert_allclose(gain,[.5,.5,.5])
    assert np.max(vertices*gain)<=1 and np.min(gain)>0


def test_visible_held_out_failure_abstains_instead_of_forcing_back_color():
    y,x=np.indices((64,64));train=((x//16+y//16)%2)==0
    pred=np.full((64,64,3),.5);target=pred.copy();target[train]=.1
    gain,report=estimate_response(pred,target,np.ones((64,64),bool),np.full((8,3),.5))
    np.testing.assert_array_equal(gain,np.ones(3));assert not report['accepted']


def test_insufficient_signal_abstains_and_duplicate_colors_stay_identical():
    pred=np.zeros((16,16,3));gain,report=estimate_response(pred,pred,np.ones((16,16),bool),np.zeros((8,3)))
    assert not report['accepted']
    np.testing.assert_array_equal(gain,np.ones(3))


def test_dominant_dark_region_cannot_override_regression_on_red_detail_group():
    pred=np.full((64,64,3),.4);target=np.full((64,64,3),.1)
    pred[:16]=[.8,.05,.05];target[:16]=[.8,.01,.01]
    gain,report=estimate_response(pred,target,np.ones((64,64),bool),pred.reshape(-1,3))
    assert not report['accepted']
    np.testing.assert_array_equal(gain,[1,1,1])
    assert any(c['groups']['0']['after']>c['groups']['0']['before'] for c in report['candidates'].values())
