"""Synthetic checks of diagnostic calculations, not evidence of real accuracy."""
import numpy as np
import pytest
import trimesh
from ai.bo1_aya.bo1_aya_geometry_diagnostic import shape_metrics,comparison_metrics,normalize_mask,iou


def test_box_proportions_components_and_topology():
    box=trimesh.creation.box(extents=[2,4,3]);report=shape_metrics(box)
    assert report['depth_over_height']==.5 and report['width_over_height']==.75
    assert report['watertight'] and report['boundary_edges']==0 and report['nonmanifold_edges']==0
    assert report['components']==1 and report['euler_number']==2


def test_disconnected_parts_and_open_edges_are_not_hidden():
    a=trimesh.creation.box();b=a.copy();b.apply_translation([3,0,0])
    assert shape_metrics(trimesh.util.concatenate([a,b]))['components']==2
    open_mesh=trimesh.Trimesh(vertices=a.vertices,faces=a.faces[:-1],process=False)
    assert shape_metrics(open_mesh)['boundary_edges']>0


def test_reference_distance_does_not_assume_matching_vertex_indices():
    mesh=trimesh.creation.box();order=np.arange(len(mesh.vertices))[::-1]
    candidate=trimesh.Trimesh(vertices=mesh.vertices[order],faces=np.argsort(order)[mesh.faces],process=False)
    metrics=comparison_metrics(mesh,candidate)
    assert metrics['symmetric_nearest_vertex_rmse_native_units']==0
    assert metrics['reference_is_v5_prediction_NOT_ground_truth']


def test_ratio_changes_do_not_become_a_quality_ranking():
    mesh=trimesh.creation.box();other=mesh.copy();other.vertices[:,0]*=2
    report=comparison_metrics(mesh,other)
    np.testing.assert_allclose(report['bbox_extent_change_percent'],[100,0,0])
    assert 'winner' not in report


def test_silhouette_fit_preserves_aspect_and_handles_absent_regions():
    mask=np.zeros((100,100),bool);mask[10:90,40:60]=True
    fit=normalize_mask(mask);y,x=np.where(fit)
    assert abs((x.max()-x.min()+1)/(y.max()-y.min()+1)-.25)<.01
    assert iou(fit,fit)==1
    assert iou(np.zeros((4,4),bool),np.zeros((4,4),bool)) is None
    with pytest.raises(ValueError):normalize_mask(np.zeros((4,4),bool))


def test_attribute_splits_do_not_become_physical_holes_or_components():
    box=trimesh.creation.box();ids=box.faces.reshape(-1)
    split=trimesh.Trimesh(vertices=box.vertices[ids],faces=np.arange(len(ids)).reshape(-1,3),process=False)
    report=shape_metrics(split)
    assert report['components']==12
    assert report['exact_position_weld_diagnostic_only']['components']==1
    assert report['exact_position_weld_diagnostic_only']['watertight']
