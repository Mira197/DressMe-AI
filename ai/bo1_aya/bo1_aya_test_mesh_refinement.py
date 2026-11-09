"""Real mesh math and HTTP with synthetic fixtures; no inference/network."""
from hashlib import sha256
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from uuid import UUID, uuid4
import numpy as np
import pytest
import trimesh

from ai.bo1_aya.bo1_aya_mesh_refinement import conservative_smooth_copy
from ai.bo1_aya.bo1_aya_test_studio3d import api, completed
from ai.bo1_aya.bo1_aya_3d_studio_api import PREFIX, StudioJobs
from ai.bo1_aya.bo1_aya_vector_repository import AuthenticatedUser


def test_handles_topology_colors_and_original_are_preserved():
    mesh=trimesh.creation.torus(major_radius=1,minor_radius=.1)
    mesh.visual.vertex_colors=np.tile([200,150,50,255],(len(mesh.vertices),1))
    original=mesh.vertices.copy(); colors=mesh.visual.vertex_colors.copy()
    result,metrics=conservative_smooth_copy(mesh)
    assert np.array_equal(mesh.vertices,original)
    assert np.array_equal(result.faces,mesh.faces)
    assert np.array_equal(result.visual.vertex_colors,colors)
    assert result.euler_number==mesh.euler_number==0
    assert metrics['max_displacement_over_diagonal']<=.001001
    assert metrics['roughness_after']<=metrics['roughness_before']


def test_boundary_and_sharp_detail_vertices_are_fixed():
    mesh=trimesh.creation.box()
    result,metrics=conservative_smooth_copy(mesh)
    assert np.array_equal(mesh.vertices,result.vertices)
    assert metrics['pinned_vertices']==len(mesh.vertices)


def test_http_copy_download_owner_and_no_second_reconstruction(api):
    from ai.bo1_aya.bo1_aya_test_studio3d import png
    client,app,root=api
    original_job=client.post(PREFIX+'/reconstruct',content=png(),headers={'Content-Type':'image/png'}).json()
    job=completed(client,original_job['job_id']); job_id=job['job_id']
    original=client.get(job['model_url']).content
    assert client.get(PREFIX+f'/jobs/{job_id}/smoothed.glb').status_code==404
    response=client.post(PREFIX+f'/jobs/{job_id}/smooth')
    assert response.status_code==200
    copy=response.json()
    assert copy['original_sha256']==sha256(original).hexdigest()
    assert copy['source_sha256']==job['source_sha256']
    assert copy['metrics']['vertex_colors_preserved']
    assert copy['metrics']['topology_preserved']
    assert not copy['metrics']['accuracy_improvement_established']
    assert client.get(copy['model_url']).status_code==200
    assert client.get(copy['model_url']+'?download=true').headers['content-disposition'].startswith('attachment')
    assert client.post(PREFIX+f'/jobs/{job_id}/smooth').json()==copy
    assert client.get(job['model_url']).content==original
    assert client.post(PREFIX+f'/jobs/{uuid4()}/smooth').status_code==404
    other=StudioJobs(root,AuthenticatedUser(uuid4()),object())
    try:
        from fastapi import HTTPException
        with pytest.raises(HTTPException): other.smooth_variant(UUID(job_id))
    finally: other.close()


def test_concurrent_requests_share_one_immutable_copy(api):
    from ai.bo1_aya.bo1_aya_test_studio3d import png
    client,app,root=api
    job=completed(client,client.post(PREFIX+'/reconstruct',content=png(),headers={'Content-Type':'image/png'}).json()['job_id'])
    jobs=StudioJobs(root,app.state.principal,object())
    try:
        with ThreadPoolExecutor(max_workers=2) as pool:
            values=list(pool.map(lambda _:jobs.smooth_variant(UUID(job['job_id'])),range(2)))
        assert values[0]==values[1]
        assert len(list(root.rglob('bo1_aya_smoothed_v1.glb')))==1
    finally: jobs.close()
