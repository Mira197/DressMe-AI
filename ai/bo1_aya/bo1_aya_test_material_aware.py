"""Synthetic validation of appearance-only completion, never physical accuracy."""
import json
from tempfile import TemporaryDirectory
from pathlib import Path
import numpy as np
from PIL import Image
import pytest
import trimesh
from ai.bo1_aya.bo1_aya_material_texture_analyzer import analyze_material_texture
from ai.bo1_aya.bo1_aya_material_export import enhance_material,OUTPUTS
from ai.bo1_aya.bo1_aya_feathered_uv import texture_harmonized_front
from ai.bo1_aya.bo1_aya_test_feathered_uv import grid


def photo(path,multiple=False):
    a=np.zeros((96,96,4),dtype=np.uint8);a[3:-3,3:-3]=[200,180,150,255]
    if multiple:a[3:48,3:-3]=[200,0,0,255]
    Image.fromarray(a).save(path)


def test_profile_is_deterministic_uncalibrated_and_material_is_not_invented(tmp_path):
    p=tmp_path/'bo1_aya_photo.png';photo(p)
    a=analyze_material_texture(p)
    assert a==analyze_material_texture(p)
    assert a['material']=='unknown' and a['confidence'] is None
    assert a['fill_eligible'] and a['transmission']==0 and a['metallic']==0
    assert a['patch']['use']=='audit_only_never_repeated'


def test_ambiguous_color_and_missing_mask_abstain(tmp_path):
    p=tmp_path/'bo1_aya_photo.png';photo(p,True)
    assert not analyze_material_texture(p)['fill_eligible']
    Image.new('RGB',(96,96),'beige').save(p)
    assert not analyze_material_texture(p)['fill_eligible']


def test_bad_mask_rejected(tmp_path):
    p=tmp_path/'bo1_aya_photo.png';photo(p)
    m=tmp_path/'bo1_aya_mask.png';Image.new('L',(8,8)).save(m)
    with pytest.raises(ValueError):analyze_material_texture(p,m)


def test_partially_visible_non_photo_rear_faces_are_protected():
    from ai.bo1_aya.bo1_aya_texture_completion import observed_front
    mesh=grid()
    centers=mesh.triangles_center
    # Open half of the front plane: some back-facing triangles are now visible.
    mesh.update_faces(~((centers[:,0]>0)&(centers[:,1]>0)))
    selected=observed_front(mesh)
    centers=mesh.triangles_center
    exposed=(centers[:,0]<0)&(centers[:,1]>.3)&(np.abs(centers[:,2])<.7)
    assert exposed.any() and selected[exposed].all()


def test_export_preserves_all_triangles_normals_front_texture_and_material():
    with TemporaryDirectory(prefix='bo1_aya_material_test_',dir=OUTPUTS) as tmp:
        root=Path(tmp);p=root/'bo1_aya_photo.png';photo(p)
        original=root/'bo1_aya_original.glb'
        metrics=texture_harmonized_front(grid(),p,original,resolution=96)
        before=original.read_bytes();output,report=enhance_material(original,p,root/'bo1_aya_variant',metrics)
        assert report['appearance_completion']['applied']
        assert original.read_bytes()==before
        source=trimesh.load(original,force='mesh',process=False)
        scene=trimesh.load(output,force='scene',process=False)
        parts=list(scene.geometry.values())
        def triangles(meshes):return sorted(tuple(sorted(tuple(v) for v in tri)) for mesh in meshes for tri in mesh.triangles)
        assert triangles(parts)==triangles([source])
        front=next(scene.geometry[scene.graph[n][1]] for n in scene.graph.nodes_geometry if n=='observed_front_unchanged')
        np.testing.assert_array_equal(np.asarray(front.visual.material.baseColorTexture),np.asarray(source.visual.material.baseColorTexture))
        assert front.visual.material.roughnessFactor==source.visual.material.roughnessFactor
        assert report['appearance_completion']['patch_repeated'] is False
        assert json.loads((output.parent/'bo1_aya_material_provenance.json').read_text())['geometry_modified'] is False


def test_fallback_is_byte_identical_and_outputs_are_scoped(tmp_path):
    with TemporaryDirectory(prefix='bo1_aya_material_test_',dir=OUTPUTS) as tmp:
        root=Path(tmp);p=root/'bo1_aya_photo.png';photo(p,True)
        baseline=root/'bo1_aya_original.glb';metrics=texture_harmonized_front(grid(),p,baseline,resolution=96)
        output,report=enhance_material(baseline,p,root/'bo1_aya_variant',metrics)
        assert output.read_bytes()==baseline.read_bytes()
        assert not report['appearance_completion']['applied']
        with pytest.raises(FileExistsError):enhance_material(baseline,p,root/'bo1_aya_variant',metrics)
        with pytest.raises(ValueError):enhance_material(baseline,p,tmp_path,metrics)


def test_pipeline_option_preserves_defaults_and_runs_without_model_loading(monkeypatch):
    from ai.bo1_aya.bo1_aya_v9_service import BO1AyaV9Service
    monkeypatch.delenv('BO1_V9_TEXTURE_STRATEGY',raising=False)
    assert BO1AyaV9Service().texture_strategy=='legacy'
    with TemporaryDirectory(prefix='bo1_aya_material_test_',dir=OUTPUTS) as tmp:
        root=Path(tmp);p=root/'bo1_aya_photo.png';photo(p)
        from ai.bo1_aya import bo1_aya_material_export
        monkeypatch.setattr(bo1_aya_material_export,'OUTPUTS',root)
        service=BO1AyaV9Service(texture_strategy='material_aware')
        result=service.apply_texture(grid(),p,root/'bo1_aya_result.glb')
        assert result['texture_strategy']=='material_aware'
        assert result['geometry_modified'] is False
        # Integration writes its own traceable output directory, not a database.
        assert (OUTPUTS.parent/result['material_output_directory']/'bo1_aya_material_provenance.json').is_file()
