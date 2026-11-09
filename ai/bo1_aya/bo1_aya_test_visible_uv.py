"""Visibility/orientation/material checks without trained weights or Drive."""
import numpy as np
from PIL import Image
import pytest
import trimesh
from ai.bo1_aya.bo1_aya_visible_uv import photographic_faces, texture_visible_front
from ai.bo1_aya.bo1_aya_v9_service import BO1AyaV9Service
from ai.bo1_aya.bo1_aya_hybrid_comparison_render import uv_diagnostics, geometries


def plane(x):
    mesh=trimesh.Trimesh(vertices=[[x,-.5,-.5],[x,.5,-.5],[x,.5,.5],[x,-.5,.5]],
                         faces=[[0,1,2],[0,2,3]],process=False)
    mesh.visual.vertex_colors=np.tile([30,60,90,255],(4,1)).astype(np.uint8)
    return mesh


def test_plus_x_occlusion_not_just_normal_sign():
    mesh=trimesh.util.concatenate([plane(.5),plane(-.5)])
    selected,uv=photographic_faces(mesh,np.full((64,64,4),255,dtype=np.uint8),64)
    np.testing.assert_array_equal(selected,[True,True,False,False])
    # Positive Y corresponds to increasing photo U, without per-image flips.
    assert uv[1,0]>uv[0,0]
    assert uv[2,1]>uv[1,1]


def test_transparent_photo_holes_are_not_filled_on_mesh():
    rgba=np.full((64,64,4),255,dtype=np.uint8);rgba[20:44,20:44,3]=0
    selected,_=photographic_faces(plane(.5),rgba,64)
    assert not selected.any()


def test_invisible_export_preserves_predicted_colors_geometry_and_normals(tmp_path):
    mesh=trimesh.util.concatenate([plane(.5),plane(-.5)])
    original=mesh.vertices.copy();colors=mesh.visual.vertex_colors.copy()
    photo=tmp_path/'bo1_aya_photo.png';Image.new('RGBA',(64,64),(200,90,20,255)).save(photo)
    output=tmp_path/'bo1_aya_visible.glb'
    metrics=texture_visible_front(mesh,photo,output,resolution=64)
    assert metrics['photo_faces']==2 and metrics['predicted_faces']==2
    parts=geometries(output)
    assert sum(len(m.faces) for m in parts)==4
    hidden=next(m for m in parts if m.visual.kind=='vertex')
    assert np.all(hidden.visual.vertex_colors==colors[0])
    assert uv_diagnostics(parts)['nonzero_geometry_faces_with_collapsed_uv']==0
    np.testing.assert_array_equal(mesh.vertices,original)
    np.testing.assert_array_equal(mesh.visual.vertex_colors,colors)
    with pytest.raises(FileExistsError):texture_visible_front(mesh,photo,output,resolution=64)


def test_partial_occlusion_keeps_entire_ambiguous_triangle_predicted():
    near=plane(.5);near.vertices[:,1:]*=.5
    mesh=trimesh.util.concatenate([near,plane(-.5)])
    chosen,_=photographic_faces(mesh,np.full((64,64,4),255,dtype=np.uint8),64)
    assert chosen[:2].all() and not chosen[2:].any()


@pytest.mark.parametrize('strategy',['visible_plus_x','visible_feathered','visible_harmonized'])
def test_service_exposes_candidate_without_loading_or_changing_weights(tmp_path,strategy):
    mesh=trimesh.creation.box();mesh.visual.vertex_colors=[40,80,120,255]
    photo=tmp_path/'bo1_aya_photo.png';Image.new('RGBA',(64,64),'red').save(photo)
    service=BO1AyaV9Service(texture_strategy=strategy)
    try:
        result=service.apply_texture(mesh,photo,tmp_path/'bo1_aya_model.glb')
        assert result['front_axis']=='+X raw TSR'
        assert service.model is None
    finally:service.close()
    with pytest.raises(ValueError):BO1AyaV9Service(texture_strategy='invented')
