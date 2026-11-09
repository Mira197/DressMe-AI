"""Real appearance-only comparison on identified saved V9 jobs; no TripoSR call."""
import argparse
from hashlib import sha256
import json
from pathlib import Path
from uuid import uuid4
import numpy as np
from PIL import Image,ImageDraw
from ai.bo1_aya.bo1_aya_material_export import enhance_material,OUTPUTS
from ai.bo1_aya.bo1_aya_hybrid_comparison_render import geometries,render


def run(use_clip=False):
    root=OUTPUTS.parent
    out=OUTPUTS/('bo1_aya_material_validation_'+uuid4().hex[:12]);out.mkdir()
    audit=json.loads((OUTPUTS/'bo1_aya_uv_integration_audit.json').read_text())
    reports={};page=['<meta charset="utf-8"><style>body{font:16px sans-serif}img{max-width:100%}</style><h1>Material-aware appearance experiment</h1><p>Saved V9 jobs, not new reconstruction. Before/after, identical camera, light, geometry. No physical material or unseen surface ground truth.</p>']
    for row in audit:
        category=row['category']
        if category not in {'bag','lipstick'}:continue
        folder=next((root/'.cache/bo1_aya_dev_api/bo1_aya_3d_studio').glob('**/bo1_aya_'+row['job'].replace('-','')))
        original=folder/'bo1_aya_model.glb';image=folder/'bo1_aya_model_segmented.png'
        before=sha256(original.read_bytes()).hexdigest()
        if before!=row['sha256']:raise ValueError('Saved artifact changed')
        metrics=json.loads((folder/'bo1_aya_model_v9_provenance.json').read_text())
        dest=out/category
        enhanced,report=enhance_material(original,image,dest,metrics,use_clip=use_clip)
        (dest/'bo1_aya_before.glb').write_bytes(original.read_bytes())
        report.update(baseline_job_id=row['job'],identified_cached_artifact=True,new_neural_inference=False)
        before_mesh=geometries(original);after_mesh=geometries(enhanced)
        def triangles(parts):return sorted(tuple(sorted(tuple(v) for v in tri)) for part in parts for tri in part.triangles)
        report['triangles_exactly_preserved']=triangles(before_mesh)==triangles(after_mesh)
        if not report['triangles_exactly_preserved']:raise ValueError('Geometry changed')
        sheets={k:Image.new('RGB',(8*192,2*216),'white') for k in ['geometry','color']}
        base_frames={};errors=[]
        for index,(name,parts) in enumerate([('before',before_mesh),('after',after_mesh)]):
            print('RENDER',category,name,flush=True)
            for i in range(8):
                a=i*np.pi/4;frames,_=render(parts,'front',before_mesh[0].bounds,192,
                    camera_direction=[np.cos(a),0,np.sin(a)],light_direction=[1,2,1])
                for key in sheets:
                    frames[key].save(dest/f'bo1_aya_{name}_{key}_{i*45:03d}.png')
                    sheets[key].paste(frames[key],(i*192,index*216+24))
                    ImageDraw.Draw(sheets[key]).text((i*192+3,index*216+4),f'{name} {i*45}',fill='black')
                if index==0:base_frames[i]=frames
                else:
                    geoerr=int(np.abs(np.asarray(frames['geometry']).astype(int)-np.asarray(base_frames[i]['geometry']).astype(int)).max())
                    if geoerr:raise ValueError('Geometry shading changed')
                    errors.append(float(np.abs(np.asarray(frames['color']).astype(float)-np.asarray(base_frames[i]['color']).astype(float)).mean()))
                    if i==0:
                        report['front_color_max_rgb_error']=int(np.abs(np.asarray(frames['color']).astype(int)-np.asarray(base_frames[i]['color']).astype(int)).max())
        report['eight_view_mean_rgb_change']=errors
        assert report['front_color_max_rgb_error']==0
        assert sha256(original.read_bytes()).hexdigest()==before
        for key,sheet in sheets.items():sheet.save(dest/f'bo1_aya_{key}_comparison.png')
        profile=report['material_profile'];print(category,'applied',report['appearance_completion']['applied'],profile['material'],profile['texture'],flush=True)
        page.append(f'<h2>{category}</h2><p>Applied: {report["appearance_completion"]["applied"]}. Material: {profile["material"]} (unverified). <a href="{category}/bo1_aya_before.glb">Before GLB</a> | <a href="{category}/bo1_aya_material_aware.glb">After GLB</a></p>')
        page.extend(f'<h3>{key}</h3><img src="{category}/bo1_aya_{key}_comparison.png">' for key in sheets)
        reports[category]=report
    (out/'bo1_aya_results.json').write_text(json.dumps(reports,indent=2),encoding='utf-8')
    (out/'bo1_aya_comparison.html').write_text('\n'.join(page),encoding='utf-8')
    print('RESULT',out,flush=True)


if __name__=='__main__':
    parser=argparse.ArgumentParser();parser.add_argument('--use-local-clip',action='store_true')
    args=parser.parse_args();run(args.use_local_clip)
