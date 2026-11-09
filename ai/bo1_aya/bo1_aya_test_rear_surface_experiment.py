"""Synthetic safety tests, not a claim of real reconstruction accuracy."""
import numpy as np
from PIL import Image
import trimesh
from trimesh.visual.material import PBRMaterial
from trimesh.visual.texture import TextureVisuals

from ai.bo1_aya.bo1_aya_rear_surface_experiment import prepare, candidate_copy, visibility, export_copy


def textured_sphere():
    mesh = trimesh.creation.icosphere(subdivisions=3)
    mesh.visual = TextureVisuals(uv=np.column_stack([(mesh.vertices[:, 1]+1)/2, (mesh.vertices[:, 2]+1)/2]),
                               material=PBRMaterial(baseColorTexture=Image.new('RGB', (8,8), 'red')))
    return mesh


def test_visibility_rejects_occluded_faces_even_with_correct_normals():
    front = trimesh.creation.box(extents=[.2,1,1])
    rear = front.copy()
    front.apply_translation([1,0,0])
    mesh = trimesh.util.concatenate([front,rear])
    visible, _, _, _ = visibility(mesh,[1,0,0],64)
    assert visible[:len(front.faces)].any()
    assert not visible[len(front.faces):].any()


def test_local_correction_preserves_original_front_uv_texture_and_protected_points(tmp_path):
    mesh = textured_sphere()
    original = mesh.vertices.copy()
    prepared = prepare(mesh)
    welded, inverse, protected, correction, _ = prepared
    # Force a synthetic proposed depth displacement to exercise the guards.
    correction[:] = .1
    result, metrics = candidate_copy(mesh,prepared,.5,.003)
    np.testing.assert_array_equal(mesh.vertices,original)
    np.testing.assert_array_equal(result.vertices[protected[inverse]],original[protected[inverse]])
    np.testing.assert_array_equal(result.vertices[:,1:],original[:,1:])
    assert metrics['uv_preserved'] and metrics['texture_preserved']
    assert metrics['max_displacement_over_diagonal'] <= .003000001
    assert np.all(result.vertices[:,0] >= original[:,0])
    path = tmp_path/'bo1_aya_copy.glb'
    export_copy(result,path)
    loaded = trimesh.load(path,force='mesh',process=False)
    np.testing.assert_allclose(loaded.visual.uv,result.visual.uv,atol=1e-7)
    np.testing.assert_array_equal(np.asarray(loaded.visual.material.baseColorTexture), np.asarray(result.visual.material.baseColorTexture))


def test_zero_intensity_is_no_geometry_change():
    mesh = textured_sphere()
    result, metrics = candidate_copy(mesh,prepare(mesh),0,.003)
    np.testing.assert_array_equal(result.vertices,mesh.vertices)
    assert metrics['max_displacement_over_diagonal'] == 0
