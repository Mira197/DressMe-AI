"""Offline unit tests. Synthetic geometry is never presented as real inference."""
from pathlib import Path
from types import SimpleNamespace

import numpy as np
from PIL import Image
import pytest
import torch
import trimesh

from ai.bo1_aya import bo1_aya_v9_service as v9
from ai.bo1_aya.bo1_aya_v9_texturing import texture_v9x


def test_largest_component_uses_eight_connectivity_and_keeps_alpha():
    rgba = np.zeros((8, 8, 4), dtype=np.uint8)
    rgba[1, 1] = [100, 150, 200, 200]
    rgba[2, 2] = [100, 150, 200, 100]
    rgba[6, 6] = [1, 2, 3, 255]
    result = np.asarray(v9.largest_component_rgba(Image.fromarray(rgba)))
    assert result[1, 1, 3] == 200 and result[2, 2, 3] == 100
    assert result[6, 6, 3] == 0
    np.testing.assert_array_equal(result[:, :, :3], rgba[:, :, :3])


def test_empty_segmentation_rejected():
    with pytest.raises(ValueError, match='empty'):
        v9.largest_component_rgba(Image.new('RGBA', (16, 16)))


def test_real_overlays_are_strict_and_ordered():
    calls = []
    class Module:
        def __init__(self, name): self.name = name
        def load_state_dict(self, state, *, strict):
            assert strict is True
            calls.append((self.name, len(state)))
    model = SimpleNamespace(backbone=SimpleNamespace(transformer_blocks=[None]*15+[Module('block15')]),
                            post_processor=Module('post'), decoder=Module('decoder'))
    factor = v9.load_overlays(model, v9.V7, v9.V9G)
    assert calls == [('block15', 20), ('post', 2), ('decoder', 20), ('decoder', 20)]
    assert factor == 1.184744410070264


def test_checkpoint_tampering_rejected_before_loading(tmp_path):
    bad = tmp_path / 'bo1_aya_bad.pt'
    bad.write_bytes(b'not the original V7')
    with pytest.raises(v9.StudioUnavailable, match='Empreinte'):
        v9.load_overlays(None, bad, v9.V9G)


def test_uv_export_preserves_geometry_and_uses_input_photo(tmp_path):
    mesh = trimesh.creation.icosphere(subdivisions=1)
    original = mesh.vertices.copy()
    colors = []
    for name, color in [('first', 'red'), ('second', 'blue')]:
        photo = tmp_path / f'bo1_aya_{name}.png'
        Image.new('RGBA', (48, 64), color).save(photo)
        output = tmp_path / f'bo1_aya_{name}.glb'
        report = texture_v9x(mesh, photo, output)
        assert report['rear_texture'] == 'synthetic_repeated_patch'
        v9.validate_glb(output)
        scene = trimesh.load(output, force='scene', process=False)
        result = next(iter(scene.geometry.values()))
        assert len(result.faces) == len(mesh.faces)
        assert len(result.vertices) == len(mesh.faces) * 3
        assert len(result.visual.uv) == len(result.vertices)
        texture = np.asarray(result.visual.material.baseColorTexture)
        colors.append(texture.mean(axis=(0, 1)))
    assert colors[0][0] > 200 and colors[0][2] < 10
    assert colors[1][2] > 200 and colors[1][0] < 10
    np.testing.assert_array_equal(mesh.vertices, original)


def test_v9_selection_is_explicit_and_v5_remains_default(monkeypatch):
    from ai.bo1_aya.bo1_aya_3d_remote_service import configured_studio_service
    monkeypatch.setenv('BO1_3D_MODE', 'local')
    monkeypatch.delenv('BO1_3D_ENGINE', raising=False)
    assert type(configured_studio_service()) is v9.BO1AyaTripoSRV5Service
    monkeypatch.setenv('BO1_3D_ENGINE', 'v9')
    assert isinstance(configured_studio_service(), v9.BO1AyaV9Service)


def test_missing_v7_is_not_ready_and_never_falls_back(tmp_path, monkeypatch):
    monkeypatch.setenv('BO1_3D_ALLOW_CPU', '1')
    monkeypatch.setenv('BO1_3D_DEVICE', 'cpu')
    service = v9.BO1AyaV9Service(v7=tmp_path / 'bo1_aya_missing_v7.pt')
    status = service.public_status()
    assert status['available'] is False and status['model'] == 'triposr-v9'
    assert 'bo1_aya_missing_v7.pt' in status['missing']
    assert service.model is None


def test_v9_job_metadata_and_uv_status_survive_api(monkeypatch):
    from ai.bo1_aya.bo1_aya_test_studio3d import OfflineReconstructor, context, png, completed, PREFIX
    class SyntheticV9(OfflineReconstructor):
        def public_status(self):
            return {**super().public_status(), 'model': 'triposr-v9', 'uv_texturing': True,
                    'appearance': 'uv_texture', 'checkpoint': {'label': 'TEST ONLY V9'}}
    monkeypatch.setenv('BO1_ENABLE_DEV_API', '1')
    with context(SyntheticV9()) as (client, app, root):
        assert client.get(PREFIX+'/status').json()['uv_texturing'] is True
        job = client.post(PREFIX+'/reconstruct', content=png(), headers={'Content-Type':'image/png'}).json()
        assert job['model'] == 'triposr-v9'
        done = completed(client, job['job_id'])
        assert done['model'] == 'triposr-v9'
        assert client.get(done['model_url']).status_code == 200
        assert client.post(PREFIX+'/jobs/'+job['job_id']+'/smooth').status_code == 409
