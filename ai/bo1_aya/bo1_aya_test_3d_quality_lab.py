"""Synthetic numerical checks only; real-inference evidence is kept separately."""
import numpy as np
from PIL import Image
import pytest

from ai.bo1_aya.bo1_aya_3d_quality_lab import clean_foreground, composite, linear_color_glb, smooth_copy, srgb_to_linear


def test_clean_padding_preserves_rgb_proportions_and_inclusive_last_row():
    array = np.zeros((40,60,4),dtype=np.uint8)
    array[10:30,20:30] = [230,45,75,255]
    array[1,1] = [0,0,0,1]
    source = Image.fromarray(array)
    prepared, info = clean_foreground(source,.85)
    actual=np.asarray(prepared)
    assert np.array_equal(np.asarray(source),array)
    foreground=actual[...,3]>0
    assert foreground.sum()==200 and np.all(actual[foreground,:3]==[230,45,75])
    assert info['removed_mask_pixels']==1
    y,x=np.where(foreground)
    assert y.max()-y.min()+1==20 and x.max()-x.min()+1==10
    assert prepared.width==prepared.height
    assert abs((x.min()+x.max())/2-(prepared.width-1)/2)<=1


def test_unknown_empty_masks_are_not_invented():
    with pytest.raises(ValueError,match='foreground'):
        clean_foreground(Image.new('RGBA',(20,20)),.85)


@pytest.mark.parametrize('ratio',[.75,.85,.90])
def test_explicit_ratios_leave_padding_and_keep_all_supported_pixels(ratio):
    source=Image.new('RGBA',(30,50),(30,60,90,255))
    image,_=clean_foreground(source,ratio)
    alpha=np.asarray(image)[...,3]
    assert np.count_nonzero(alpha)==1500
    assert not alpha[0].any() and not alpha[-1].any()


def test_color_composite_and_transfer_do_not_invent_colors():
    rgba=Image.fromarray(np.array([[[150,90,30,255],[0,0,0,0]]],dtype=np.uint8))
    assert np.array_equal(np.asarray(composite(rgba))[0],[[150,90,30],[127,127,127]])
    assert np.allclose(srgb_to_linear([0,.04045,.5,1]),[0,.0031308,.214041,1],atol=1e-6)
    with pytest.raises(ValueError): srgb_to_linear([float('nan')])


def test_smoothed_copy_preserves_original_colors_and_topology():
    import trimesh
    mesh=trimesh.creation.icosphere(subdivisions=2)
    mesh.visual.vertex_colors=np.tile([80,90,100,255],(len(mesh.vertices),1))
    vertices=mesh.vertices.copy(); colors=mesh.visual.vertex_colors.copy()
    result,info=smooth_copy(mesh)
    assert np.array_equal(mesh.vertices,vertices)
    assert np.array_equal(result.faces,mesh.faces)
    assert np.array_equal(result.visual.vertex_colors,colors)
    assert info['max_displacement_over_diagonal']<=.01


def test_diagnostic_linear_export_is_valid_and_preserves_geometry(tmp_path):
    import trimesh
    from ai.bo1_aya.bo1_aya_3d_studio_service import validate_glb
    mesh=trimesh.creation.icosphere(subdivisions=1)
    mesh.visual.vertex_colors=np.tile([128,64,32,255],(len(mesh.vertices),1))
    original=mesh.visual.vertex_colors.copy()
    path=tmp_path/'bo1_aya_linear.glb'
    linear_color_glb(mesh,path); validate_glb(path)
    loaded=trimesh.load(path,force='mesh',process=False)
    assert np.allclose(loaded.vertices,mesh.vertices)
    assert np.array_equal(mesh.visual.vertex_colors,original)
