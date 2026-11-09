"""Synthetic invariants for experiments; no checkpoint or real image inference."""
import numpy as np
from PIL import Image
import trimesh
from ai.bo1_aya.bo1_aya_quality_conservation_lab import (
    component_stats, thin_uniform_background_copy, protected_smooth)


def test_disconnected_fine_component_loss_is_measured():
    from ai.bo1_aya.bo1_aya_v9_service import largest_component_rgba
    a=np.zeros((32,32,4),dtype=np.uint8)
    a[12:25,12:25,3]=255;a[1:10,3,3]=255
    image=Image.fromarray(a);filtered=largest_component_rgba(image)
    metrics=component_stats(image,filtered)
    assert metrics['raw_components_alpha_gt15']==2
    assert metrics['discarded_pixels_alpha_gt15']==9
    assert metrics['preserved_main_component_alpha_exact']


def test_thin_candidate_preserves_every_existing_alpha_and_source_rgb():
    source=np.full((64,64,3),255,dtype=np.uint8)
    source[30:50,22:42]=50;source[8:30,30:32]=50
    raw=np.dstack([source,np.zeros((64,64),dtype=np.uint8)])
    raw[30:50,22:42,3]=200
    original=raw.copy()
    result,stats=thin_uniform_background_copy(Image.fromarray(source),Image.fromarray(raw))
    pixels=np.asarray(result)
    assert stats['added_pixels']>0
    np.testing.assert_array_equal(pixels[:,:,3][original[:,:,3]>0],original[:,:,3][original[:,:,3]>0])
    np.testing.assert_array_equal(pixels[:,:,:3],source)
    np.testing.assert_array_equal(raw,original)


def test_unconnected_contrast_is_not_automatically_an_article():
    source=np.full((64,64,3),255,dtype=np.uint8)
    source[30:50,22:42]=50;source[2:16,5]=0
    raw=np.dstack([source,np.zeros((64,64),dtype=np.uint8)])
    raw[30:50,22:42,3]=255
    result,_=thin_uniform_background_copy(Image.fromarray(source),Image.fromarray(raw))
    assert not np.asarray(result)[2:16,5,3].any()


def test_nonuniform_border_abstains_without_changing_mask():
    source=np.full((32,32,3),255,dtype=np.uint8);source[0]=0
    raw=np.dstack([source,np.full((32,32),127,dtype=np.uint8)])
    result,stats=thin_uniform_background_copy(Image.fromarray(source),Image.fromarray(raw))
    assert stats['reason']=='nonuniform_border'
    np.testing.assert_array_equal(np.asarray(result),raw)


def test_protected_smoothing_keeps_photo_faces_and_topology(tmp_path):
    mesh=trimesh.creation.icosphere(subdivisions=2)
    mesh.visual.vertex_colors=np.tile([100,150,200,255],(len(mesh.vertices),1))
    vertices=mesh.vertices.copy();colors=mesh.visual.vertex_colors.copy()
    photo=tmp_path/'photo.png';Image.new('RGBA',(64,64),'white').save(photo)
    result,metrics=protected_smooth(mesh,photo)
    assert metrics['protected_photographic_vertices']>0
    assert metrics['front_vertex_max_displacement']==0
    assert metrics['minimum_face_normal_dot']>0
    np.testing.assert_array_equal(mesh.vertices,vertices)
    np.testing.assert_array_equal(result.visual.vertex_colors,colors)
    np.testing.assert_array_equal(result.faces,mesh.faces)
    assert result.euler_number==mesh.euler_number


def test_orientation_rejection_is_not_silent_success(tmp_path,monkeypatch):
    from ai.bo1_aya import bo1_aya_mesh_refinement as refinement
    def reject(_):raise ValueError('Refinement rejected: surface orientation changed')
    monkeypatch.setattr(refinement,'conservative_smooth_copy',reject)
    mesh=trimesh.creation.icosphere(subdivisions=1)
    photo=tmp_path/'photo.png';Image.new('RGBA',(32,32),'white').save(photo)
    result,metrics=protected_smooth(mesh,photo)
    assert metrics['status']=='rejected_unchanged_copy'
    np.testing.assert_array_equal(result.vertices,mesh.vertices)
