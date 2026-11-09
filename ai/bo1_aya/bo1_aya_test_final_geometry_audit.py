"""Synthetic metric checks; not a substitute for rear 3D ground truth."""
import numpy as np
import pytest
from ai.bo1_aya.bo1_aya_final_geometry_audit import compare_maps


def sphere(stretch=1):
    x,y,z=np.meshgrid(*[np.linspace(-1,1,64)]*3,indexing='ij')
    return 10+10*(.7-np.sqrt((x/stretch)**2+y*y+z*z))


def test_identical_fields_have_zero_depth_difference():
    field=sphere();metrics=compare_maps({e:field for e in ['v5','v9','v11']},1)
    for row in metrics.values():
        assert row['front_depth_rms_vs_v5_over_domain']==0
        assert row['rear_depth_rms_vs_v5_over_domain']==0
        assert row['silhouette_iou_vs_v5']==1
        assert row['accuracy_measured'] is False


def test_depth_change_not_hidden_by_unchanged_projected_silhouette():
    field=sphere();metrics=compare_maps({'v5':field,'v9':field,'v11':sphere(1.15)},1)
    assert metrics['v11']['front_depth_rms_vs_v5_over_domain']>.01
    assert metrics['v11']['rear_depth_rms_vs_v5_over_domain']>.01
    assert metrics['v11']['silhouette_iou_vs_v5']>.99


def test_no_comparable_region_abstains():
    with pytest.raises(ValueError,match='abstain'):
        compare_maps({e:np.zeros((32,32,32)) for e in ['v5','v9','v11']},1)
