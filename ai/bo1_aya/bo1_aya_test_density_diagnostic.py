"""Scalar-grid tests independent of weights; no fake inference claims."""
import numpy as np
from ai.bo1_aya.bo1_aya_density_diagnostic import rear_boundary, boundary_stats


def test_first_crossing_interpolates_without_mesh():
    density=np.broadcast_to(np.arange(5,dtype=float)[:,None,None],(5,8,8))
    rear,mask=rear_boundary(density,1.5,1)
    assert mask.all()
    np.testing.assert_allclose(rear,-.25)


def test_no_occupied_surface_remains_missing():
    rear,mask=rear_boundary(np.zeros((8,8,8)),10,1)
    assert not mask.any() and np.isnan(rear).all()
    assert boundary_stats(rear,mask,1)['rear_highpass_rms_over_domain'] is None


def test_flat_plane_has_no_high_frequency_relief():
    rear=np.full((128,128),-.4)
    stats=boundary_stats(rear,np.ones((128,128),bool),1)
    assert stats['rear_highpass_rms_over_domain'] < 1e-7


def test_field_with_corrugation_is_detected_before_extraction():
    rear=np.broadcast_to(-.4+.03*np.sin(np.arange(128)*2*np.pi/12)[None,:],(128,128))
    stats=boundary_stats(rear,np.ones((128,128),bool),1)
    assert stats['rear_highpass_rms_over_domain'] > .001
