"""Synthetic renderer checks only, no reconstruction or Drive access."""
import numpy as np
from PIL import Image
import pytest
import trimesh

from ai.bo1_aya.bo1_aya_hybrid_comparison_render import (
    linear, srgb, render, uv_diagnostics, geometries, repeat_diagnostic,
)


def plane(x, color):
    mesh = trimesh.Trimesh(vertices=[[x,.5,-.5],[x,.5,.5],[x,-.5,.5],[x,-.5,-.5]],
                           faces=[[0,1,2],[0,2,3]], process=False)
    mesh.visual = trimesh.visual.texture.TextureVisuals(
        uv=[[0,1],[1,1],[1,0],[0,0]],
        material=trimesh.visual.material.PBRMaterial(
            baseColorTexture=Image.new('RGB',(8,8),color), metallicFactor=0, roughnessFactor=1))
    return mesh


def test_transfer_roundtrip_is_not_a_tint():
    rgb=np.array([0.,.03,.3,.6,1.])
    np.testing.assert_allclose(srgb(linear(rgb)),rgb,atol=1e-7)


@pytest.mark.parametrize('reverse',[False,True])
def test_actual_near_surface_wins_independent_of_draw_order(reverse):
    meshes=[plane(-.4,'red'),plane(.4,'blue')]
    frames,mask=render(meshes[::-1] if reverse else meshes,'back',np.array([[-.5,-.6,-.6],[.5,.6,.6]]),64)
    assert mask[32,32]
    np.testing.assert_allclose(np.asarray(frames['color'])[32,32],[255,0,0],atol=1)


def test_texture_uv_orientation_and_source_unchanged():
    mesh=plane(-.4,'white')
    texture=np.zeros((8,8,3),dtype=np.uint8)
    texture[:4,:4]=[255,0,0];texture[:4,4:]=[0,255,0]
    texture[4:,:4]=[0,0,255];texture[4:,4:]=[255,255,255]
    mesh.visual.material.baseColorTexture=Image.fromarray(texture)
    vertices=mesh.vertices.copy();uv=mesh.visual.uv.copy()
    frames,_=render([mesh],'back',np.array([[-.5,-.5,-.5],[.5,.5,.5]]),64)
    output=np.asarray(frames['color'])
    np.testing.assert_allclose(output[14,14],[255,0,0],atol=1)
    np.testing.assert_allclose(output[49,14],[0,0,255],atol=1)
    np.testing.assert_array_equal(mesh.vertices,vertices)
    np.testing.assert_array_equal(mesh.visual.uv,uv)
    np.testing.assert_array_equal(np.asarray(mesh.visual.material.baseColorTexture),texture)


def test_collapsed_uv_detected_without_zero_area_geometry():
    mesh=plane(-.4,'red');mesh.visual.uv[:]=.5
    result=uv_diagnostics([mesh])
    assert result['nonzero_geometry_faces_with_collapsed_uv']==2


def test_geometry_view_is_independent_of_texture_color():
    bounds=np.array([[-.5,-.5,-.5],[.5,.5,.5]])
    a,_=render([plane(-.4,'red')],'front',bounds,64)
    b,_=render([plane(-.4,'blue')],'front',bounds,64)
    np.testing.assert_array_equal(np.asarray(a['geometry']),np.asarray(b['geometry']))
    assert not np.array_equal(np.asarray(a['color']),np.asarray(b['color']))


def test_scene_graph_transforms_are_applied_and_glb_is_read_only(tmp_path):
    mesh=trimesh.creation.box();scene=trimesh.Scene()
    transform=np.eye(4);transform[0,3]=3
    scene.add_geometry(mesh,transform=transform)
    path=tmp_path/'bo1_aya_scene.glb';scene.export(path)
    before=path.read_bytes();parts=geometries(path)
    np.testing.assert_allclose(parts[0].centroid,[3,0,0],atol=1e-6)
    assert path.read_bytes()==before


def test_glb_imported_smooth_normals_survive_uv_vertex_duplication(tmp_path):
    mesh=trimesh.creation.icosphere(subdivisions=1)
    ids=mesh.faces.reshape(-1)
    flat=trimesh.Trimesh(vertices=mesh.vertices[ids],
        faces=np.arange(len(ids)).reshape(-1,3),process=False)
    flat.vertex_normals=mesh.vertex_normals[ids]
    path=tmp_path/'bo1_aya_smooth.glb';flat.export(path)
    result=geometries(path)[0]
    np.testing.assert_allclose(result.vertex_normals,flat.vertex_normals,atol=1e-6)


def test_unused_rear_atlas_is_not_reported_as_actual_mesh_repetition():
    mesh=plane(-.4,'red')
    mesh.visual.uv[:,0]*=.49
    result=repeat_diagnostic([mesh])
    assert result=={'rear_atlas_present_but_not_referenced_by_this_texture':True}
