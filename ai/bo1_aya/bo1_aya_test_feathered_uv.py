"""Synthetic feathering tests, never presented as real neural inference."""
import json
import struct
import numpy as np
from PIL import Image
import pytest
import trimesh
from ai.bo1_aya.bo1_aya_feathered_uv import texture_feathered_front,feather_field,to_linear
from ai.bo1_aya.bo1_aya_visible_uv import photographic_faces
from ai.bo1_aya.bo1_aya_hybrid_comparison_render import geometries,texture_sample,uv_diagnostics


def grid():
    n=17;y,z=np.meshgrid(np.linspace(-1,1,n),np.linspace(-1,1,n))
    vertices=np.column_stack([np.ones(n*n)*.5,y.ravel(),z.ravel()])
    faces=[]
    for row in range(n-1):
        for col in range(n-1):
            i=row*n+col;faces.extend([[i,i+1,i+1+n],[i,i+1+n,i+n]])
    front=trimesh.Trimesh(vertices=vertices,faces=faces,process=False)
    back=front.copy();back.vertices[:,0]=-.5;back.invert()
    mesh=trimesh.util.concatenate([front,back]);mesh.visual.vertex_colors=[0,0,80,255]
    return mesh


def test_gpu_texel_centers_are_not_shifted_half_a_pixel():
    pixels=np.array([[[1.,0,0],[0,1.,0]]])
    np.testing.assert_allclose(texture_sample(pixels,np.array([[.25,.5],[.75,.5]])),[[1,0,0],[0,1,0]])


def test_feather_is_zero_at_boundary_full_in_photo_core_and_never_on_hidden_pixels():
    mask=np.zeros((32,32),bool);mask[4:28,4:28]=True
    alpha=feather_field(mask,2)
    assert alpha[4,16]==0 and alpha[16,16]==1
    assert np.all(alpha[~mask]==0)
    assert 0<alpha[5,16]<1


def test_core_detail_hidden_colors_geometry_and_material_are_preserved(tmp_path):
    mesh=grid();original=mesh.vertices.copy()
    source=np.zeros((96,96,4),np.uint8);source[:]=[230,20,10,255]
    source[35:60:2,35:60]=[10,220,40,255]
    photo=tmp_path/'bo1_aya_photo.png';Image.fromarray(source).save(photo)
    path=tmp_path/'bo1_aya_feather.glb'
    report=texture_feathered_front(mesh,photo,path,resolution=96)
    assert report['photo_core_pixels']>1000 and report['core_max_rgb_byte_error']==0
    parts=geometries(path);assert sum(len(m.faces) for m in parts)==len(mesh.faces)
    assert uv_diagnostics(parts)['nonzero_geometry_faces_with_collapsed_uv']==0
    part=parts[0];texture=to_linear(np.asarray(part.visual.material.baseColorTexture.convert('RGB'))/255.)
    rgba=np.asarray(Image.open(photo));selected,_=photographic_faces(mesh,rgba,96)
    hidden_faces=np.flatnonzero(~selected)
    uv=part.visual.uv[part.faces[hidden_faces]].mean(axis=1)
    sampled=texture_sample(texture,uv)
    np.testing.assert_allclose(sampled,np.tile([0,0,80/255],(len(sampled),1)),atol=.006)
    with path.open('rb') as stream:
        stream.read(12);size,_=struct.unpack('<II',stream.read(8));gltf=json.loads(stream.read(size))
    assert len(gltf['materials'])==1
    material=gltf['materials'][0]['pbrMetallicRoughness']
    assert material['metallicFactor']==0 and material['roughnessFactor']==.95
    assert all(p['material']==0 for m in gltf['meshes'] for p in m['primitives'])
    assert gltf['samplers']==[{'magFilter':9729,'minFilter':9729,'wrapS':33071,'wrapT':33071}]
    np.testing.assert_array_equal(mesh.vertices,original)
    with pytest.raises(FileExistsError):texture_feathered_front(mesh,photo,path,resolution=96)


def test_coarse_triangles_do_not_fade_the_entire_photograph(tmp_path):
    mesh=trimesh.Trimesh(vertices=[[.5,-1,-1],[.5,1,-1],[.5,1,1],[.5,-1,1]],
                         faces=[[0,1,2],[0,2,3]],process=False)
    mesh.visual.vertex_colors=[0,0,80,255]
    photo=tmp_path/'bo1_aya_coarse.png';Image.new('RGBA',(96,96),'red').save(photo)
    result=texture_feathered_front(mesh,photo,tmp_path/'bo1_aya_coarse.glb',resolution=96)
    assert result['photo_core_pixels']>7000
    assert result['core_max_rgb_byte_error']==0


def test_accepted_global_harmonization_still_preserves_source_core_and_raw_colors(tmp_path):
    mesh=grid();mesh.visual.vertex_colors=[128,128,128,255]
    original=mesh.visual.vertex_colors.copy()
    photo=tmp_path/'bo1_aya_gray.png';Image.new('RGBA',(96,96),(128,128,128,255)).save(photo)
    result=texture_feathered_front(mesh,photo,tmp_path/'bo1_aya_response.glb',resolution=96,harmonize=True)
    assert result['prediction_response']['accepted']
    assert result['core_max_rgb_byte_error']==0
    assert result['photo_core_pixels']>7000
    np.testing.assert_array_equal(mesh.visual.vertex_colors,original)


@pytest.mark.parametrize('width',[0,-1,17])
def test_invalid_feathering_is_not_silently_accepted(tmp_path,width):
    with pytest.raises(ValueError):texture_feathered_front(grid(),tmp_path/'absent.png',tmp_path/'bo1_aya.glb',feather_pixels=width)
