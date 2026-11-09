"""Reference asset is explicit, read-only and independent of inference."""
from hashlib import sha256
from pathlib import Path
import pytest

from ai.bo1_aya.bo1_aya_test_studio3d import api
from ai.bo1_aya.bo1_aya_3d_studio_api import PREFIX
from ai.bo1_aya import bo1_aya_studio_demo as demo


def test_real_reference_contains_uv_and_embedded_texture():
    import trimesh
    before=sha256(demo.demo_path().read_bytes()).hexdigest()
    descriptor=demo.demo_descriptor()
    assert descriptor['available'] and descriptor['uv_available'] and descriptor['embedded_texture']
    assert descriptor['generated_from_upload'] is False
    scene=trimesh.load(demo.demo_path(),force='scene')
    assert sum(len(g.faces) for g in scene.geometry.values())==19485
    assert all(g.visual.kind=='texture' for g in scene.geometry.values())
    assert sha256(demo.demo_path().read_bytes()).hexdigest()==before


def test_demo_routes_do_not_submit_reconstruction_and_download_real_asset(api):
    client,app,root=api
    descriptor=client.get(PREFIX+'/demo').json()
    assert descriptor['kind']=='reference_asset' and not descriptor['generated_from_upload']
    response=client.get(descriptor['model_url'])
    assert response.status_code==200 and response.headers['content-type']=='model/gltf-binary'
    assert response.content==demo.demo_path().read_bytes()
    assert client.get(descriptor['model_url']+'?download=true').headers['content-disposition'].startswith('attachment')
    assert not list(root.rglob('bo1_aya_job.json'))
    assert not list(root.rglob('bo1_aya_model.glb'))
    assert client.get(PREFIX+'/demo',headers={'Origin':'http://evil.example'}).status_code==403


def test_missing_demo_is_not_a_generation_fallback(api,monkeypatch,tmp_path):
    client,app,root=api
    monkeypatch.setattr(demo,'DEMO_ROOT',tmp_path)
    descriptor=client.get(PREFIX+'/demo').json()
    assert not descriptor['available'] and descriptor['model_url'] is None
    assert client.get(PREFIX+'/demo/model.glb').status_code==503
    assert not list(root.rglob('bo1_aya_job.json'))


def test_invalid_reference_cannot_be_served(api,monkeypatch,tmp_path):
    client,_,_=api
    (tmp_path/'v9x_final.glb').write_bytes(b'not a model')
    monkeypatch.setattr(demo,'DEMO_ROOT',tmp_path)
    assert not client.get(PREFIX+'/demo').json()['available']
    response=client.get(PREFIX+'/demo/model.glb')
    assert response.status_code==503 and str(tmp_path) not in response.text
