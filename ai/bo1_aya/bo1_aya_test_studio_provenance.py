"""Provenance persistence and exact reference bytes, isolated BO1 storage."""
from hashlib import sha256
from uuid import UUID
import json

from ai.bo1_aya.bo1_aya_test_studio3d import context, OfflineReconstructor, png, completed, api
from ai.bo1_aya.bo1_aya_3d_studio_api import PREFIX, StudioJobs
from ai.bo1_aya.bo1_aya_studio_demo import demo_path


def test_demo_served_bytes_have_original_sha_and_uv_metadata(api):
    client,_,_=api
    info=client.get(PREFIX+'/demo').json()
    data=client.get(info['model_url']).content
    assert info['sha256']==sha256(data).hexdigest()==sha256(demo_path().read_bytes()).hexdigest()
    assert info['filename']=='v9x_final.glb' and info['byte_length']==len(data)
    assert info['vertices']==58455 and info['faces']==19485
    assert info['uv_available'] and info['embedded_texture'] and not info['vertex_colors']


def test_new_job_persists_actual_service_checkpoint_and_history_is_not_relabelled(monkeypatch):
    monkeypatch.setenv('BO1_ENABLE_DEV_API','1')
    service=OfflineReconstructor()
    original=service.public_status
    identity={'label':'TripoSR V5','filename':'model.ckpt','resource':'bo1_aya_models/test/model/model.ckpt','format':'complete_state_dict'}
    service.public_status=lambda:{**original(),'checkpoint':identity}
    with context(service) as (client,app,root):
        response=client.post(PREFIX+'/reconstruct',content=png(),headers={'Content-Type':'image/png'})
        job=completed(client,response.json()['job_id'])
        assert job['checkpoint']==identity and job['artifact_filename']=='bo1_aya_model.glb'
        restored=StudioJobs(root,app.state.principal,service)
        try:
            assert restored.get(UUID(job['job_id']))['checkpoint']==identity
            manifest=next(root.rglob('bo1_aya_job.json'))
            old=json.loads(manifest.read_text());old.pop('checkpoint');manifest.write_text(json.dumps(old))
            assert 'checkpoint' not in restored.get(UUID(job['job_id']))
        finally: restored.close()
