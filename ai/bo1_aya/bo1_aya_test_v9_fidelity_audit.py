"""Offline checks of audit calculations; no inference or production writes."""
import json
from pathlib import Path

import numpy as np
from PIL import Image
import trimesh

from ai.bo1_aya.bo1_aya_v9_fidelity_audit import (
    ROOT, appearance_comparison, load_mesh, mesh_comparison,
    original_depth_function, original_uv_function, patch_description, uv_ast_comparison,
    matched_triangle_uv_comparison, camera_texture_visibility,
)
from ai.bo1_aya.bo1_aya_v9_texturing import texture_v9x


def sources():
    notebook = json.loads(next(ROOT.glob('*Finetuning*v2*.ipynb')).read_text(encoding='utf-8'))
    return {i: ''.join(notebook['cells'][i-1]['source']) for i in [106,112]}


def test_actual_uv_math_matches_notebook_excluding_io():
    import inspect
    assert uv_ast_comparison(sources()[112], inspect.getsource(texture_v9x))


def test_compiled_excerpt_excludes_training_loading_and_colab_viewer():
    function, wrapper = original_uv_function(sources()[112])
    assert callable(function)
    for unwanted in ['torch.save', 'optimizer', 'from_pretrained', 'files.upload', 'model-viewer']:
        assert unwanted not in wrapper


def test_original_notebook_uv_and_local_use_same_mesh_and_pixels(tmp_path):
    source = tmp_path/'bo1_aya_geometry.glb'
    trimesh.creation.icosphere(subdivisions=1).export(source)
    photo = tmp_path/'bo1_aya_photo.png'
    rgba = np.zeros((48,48,4), dtype=np.uint8)
    rgba[4:44,10:38] = [240,20,10,255]
    Image.fromarray(rgba).save(photo)
    function, _ = original_uv_function(sources()[112])
    a = function(source, photo, tmp_path, 'bo1_aya_notebook')
    b = tmp_path/'bo1_aya_local.glb'
    texture_v9x(load_mesh(source),photo,b)
    comparison = appearance_comparison(load_mesh(a),load_mesh(b))
    assert comparison['atlas_pixels_equal']
    assert comparison['uv_max_abs'] == 0
    assert mesh_comparison(load_mesh(a),load_mesh(b))['bidirectional_vertex_rmse'] == 0


def test_metric_does_not_assume_vertex_indices_correspond():
    a = trimesh.creation.box()
    order = np.arange(len(a.vertices))[::-1]
    inverse = np.argsort(order)
    b = trimesh.Trimesh(vertices=a.vertices[order], faces=inverse[a.faces], process=False)
    report = mesh_comparison(a,b)
    assert report['bidirectional_vertex_rmse'] == 0
    assert report['bidirectional_triangle_centroid_rmse'] < 1e-15
    assert report['vertex_index_correspondence_assumed'] is False


def test_metric_detects_geometric_translation_without_alignment():
    a = trimesh.creation.box()
    b = a.copy(); b.apply_translation([5,0,0])
    assert mesh_comparison(a,b)['bbox_max_abs'] == 5
    assert mesh_comparison(a,b)['bidirectional_vertex_rmse'] > 0


def test_depth_correction_is_x_only_and_does_not_mutate_original():
    depth = original_depth_function(sources()[106])
    a = trimesh.creation.box(); old = a.vertices.copy()
    b = depth(a, 1.184744410070264)
    np.testing.assert_array_equal(a.vertices,old)
    np.testing.assert_array_equal(b.vertices[:,1:],old[:,1:])
    np.testing.assert_allclose(b.extents[0],a.extents[0]*1.184744410070264)


def test_patch_is_fixed_geometric_roi_not_semantic_material_detection(tmp_path):
    source = tmp_path/'bo1_aya_rgba.png'
    Image.new('RGBA',(100,100),(255,0,0,255)).save(source)
    result = patch_description(source,tmp_path)
    assert result['patch_bbox'] == [25,55,75,82]
    assert (tmp_path/'bo1_aya_repeated_patch.png').is_file()


def test_gltf_rotation_keeps_v9_front_on_negative_x_not_front_camera_z():
    rotation = trimesh.transformations.rotation_matrix(-np.pi/2,[1,0,0])
    front = rotation[:3,:3]@np.array([-1,0,0])
    np.testing.assert_allclose(front,[-1,0,0])
    assert np.dot(front,[0,0,1]) == 0
    assert np.dot(front,[-1,0,0]) == 1


def test_spatial_matching_handles_uv_vertex_reordering():
    a=trimesh.creation.box()
    a.visual=trimesh.visual.texture.TextureVisuals(uv=(a.vertices[:,:2]+1)/2,
        material=trimesh.visual.material.PBRMaterial(baseColorTexture=Image.new('RGB',(8,8),'red')))
    order=np.arange(len(a.vertices))[::-1];inverse=np.argsort(order)
    b=trimesh.Trimesh(vertices=a.vertices[order],faces=inverse[a.faces],process=False)
    b.visual=trimesh.visual.texture.TextureVisuals(uv=a.visual.uv[order],material=a.visual.material)
    assert matched_triangle_uv_comparison(a,b)['uv_max_abs_after_spatial_matching']==0


def test_camera_measurement_distinguishes_front_texture_from_rear():
    a=trimesh.creation.box();a.unmerge_vertices()
    uv=np.full((len(a.vertices),2),.75)
    front=a.face_normals[:,0]<0
    uv[a.faces[front].ravel(),0]=.25
    a.visual=trimesh.visual.texture.TextureVisuals(uv=uv)
    result=camera_texture_visibility(a)
    assert result['v9_photo_front_minus_x']>.8
    assert result['v9_rear_plus_x']==0
