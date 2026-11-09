"""Real existing handbag artifact, isolated API smoothing, no V5/wardrobe writes."""
from pathlib import Path
from hashlib import sha256
import json
import shutil
import argparse
import numpy as np
from PIL import Image, ImageDraw

from ai.bo1_aya.bo1_aya_3d_studio_service import BO1_ROOT


def silhouette(mesh, axes, resolution=256, bounds=None):
    bounds=mesh.bounds if bounds is None else bounds
    points=(mesh.vertices[:,axes]-bounds[0,list(axes)]) / np.maximum(bounds[1,list(axes)]-bounds[0,list(axes)],1e-9) * (resolution-5)+2
    image=Image.new('1',(resolution,resolution));draw=ImageDraw.Draw(image)
    for face in mesh.faces: draw.polygon([tuple(v) for v in points[face]],fill=1)
    return np.asarray(image,dtype=bool)


def compare(output):
    from fastapi.testclient import TestClient
    from ai.bo1_aya.bo1_aya_api import create_app
    from ai.bo1_aya.bo1_aya_validate_local_3d import ChatDisabled
    from ai.bo1_aya.bo1_aya_3d_studio_api import PREFIX
    from ai.bo1_aya.bo1_aya_vector_repository import AuthenticatedUser
    import os,trimesh
    from tempfile import TemporaryDirectory
    os.environ['BO1_ENABLE_DEV_API']='1'
    api_root=BO1_ROOT/'.cache/bo1_aya_dev_api'
    source=api_root/'bo1_aya_images/bo1_aya_a46c57d9-da79-5eff-9a49-7dbaedde505d.png'
    digest=sha256(source.read_bytes()).hexdigest()
    candidates=[(json.loads(p.read_text()),p.parent) for p in (api_root/'bo1_aya_3d_studio').rglob('bo1_aya_job.json')]
    candidates=[c for c in candidates if c[0]['source_sha256']==digest and c[0]['status']=='completed']
    job,folder=max(candidates,key=lambda c:c[0]['created_at'])
    original=folder/'bo1_aya_model.glb';original_hash=sha256(original.read_bytes()).hexdigest()
    with TemporaryDirectory(prefix='bo1_aya_handbag_api_',dir=BO1_ROOT/'.cache') as tmp:
        root=Path(tmp);app=create_app(llm=ChatDisabled(),root=root)
        with TestClient(app) as client:
            owner=app.state.principal.user_id.hex
            target=root/'bo1_aya_3d_studio'/f'bo1_aya_owner_{owner}'/folder.name
            target.mkdir(parents=True)
            shutil.copy2(original,target/'bo1_aya_model.glb')
            (target/'bo1_aya_job.json').write_text(json.dumps(job),encoding='utf-8')
            response=client.post(PREFIX+f"/jobs/{job['job_id']}/smooth")
            response.raise_for_status();record=response.json()
            data=client.get(record['model_url']);data.raise_for_status()
            output.mkdir(parents=True,exist_ok=True)
            before=output/'bo1_aya_current_handbag_original.glb';after=output/'bo1_aya_current_handbag_smoothed.glb'
            if before.exists() or after.exists(): raise ValueError('Comparison artifacts already exist; choose a fresh output folder')
            before.write_bytes(original.read_bytes());after.write_bytes(data.content)
    a=trimesh.load(before,force='mesh',process=False);b=trimesh.load(after,force='mesh',process=False)
    ious={}
    for axes in [(0,1),(0,2),(1,2)]:
        x=silhouette(a,axes,bounds=a.bounds);y=silhouette(b,axes,bounds=a.bounds)
        ious[str(axes)]=float(np.logical_and(x,y).sum()/np.logical_or(x,y).sum())
    assert sha256(original.read_bytes()).hexdigest()==original_hash
    assert np.array_equal(a.visual.vertex_colors,b.visual.vertex_colors)
    report={**record,'real_existing_glb':True,'source_photo_matched_by_sha256':True,'http_status':response.status_code,
            'source_job_id':job['job_id'],'original_unchanged':True,'silhouette_projection_iou':ious,
            'original_vertices':len(a.vertices),'original_faces':len(a.faces)}
    (output/'bo1_aya_handbag_comparison.json').write_text(json.dumps(report,indent=2),encoding='utf-8')
    colors=np.unique(a.visual.vertex_colors[:,:3],axis=0);order=np.argsort(colors.mean(axis=1))
    samples=colors[order[np.linspace(0,len(order)-1,8,dtype=int)]].tolist()
    (output/'bo1_aya_color_samples.json').write_text(json.dumps(samples),encoding='utf-8')
    print(json.dumps(report,indent=2),flush=True)


if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__);parser.add_argument('--output',type=Path,required=True)
    args=parser.parse_args()
    if not args.output.resolve().is_relative_to((BO1_ROOT/'.cache/bo1_aya_3d_quality').resolve()):parser.error('Output must stay in the BO1 quality lab')
    compare(args.output)
