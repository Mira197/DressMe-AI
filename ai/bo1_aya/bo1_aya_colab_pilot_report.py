"""Eight-angle offline comparison. No inference, correction or model ranking."""
from pathlib import Path
import importlib.util
import json
import csv
import hashlib
import html
import sys
import time


def report(config):
    import numpy as np
    from PIL import Image,ImageDraw
    root=Path(config['run_root']);bundle=Path(config['bundle_root'])
    manifest=json.loads(Path(config['manifest']).read_text())
    spec=importlib.util.spec_from_file_location('bo1_renderer',bundle/'bo1_aya_hybrid_comparison_render.py')
    renderer=importlib.util.module_from_spec(spec);spec.loader.exec_module(renderer)
    records={};reviews=[]
    page='<meta charset="utf-8"><title>BO1 GPU pilot</title><style>body{font:16px system-ui;max-width:1600px;margin:auto;padding:20px}img{max-width:100%}pre{white-space:pre-wrap}</style><h1>BO1 — comparaison à examiner</h1><p>Aucune supériorité automatique. Repères nouveaux provisoires tant que non confirmés. Rendus gris/base color, pas un rendu PBR physique. Échelle normalisée isotropiquement, aucune dimension réelle connue.</p>'
    for item in manifest['items']:
        started=time.perf_counter()
        category=item['category'];out=root/category/'comparison';out.mkdir(parents=True,exist_ok=True)
        entries={};meshes={}
        for engine,asset in item['baselines'].items():
            entries[engine]={'status':'historical_baseline','path':str(bundle/asset['path']),'sha256':asset['sha256']}
        for engine in ['triposg','sf3d']:
            p=root/category/engine/'bo1_aya_result.json'
            result=json.loads(p.read_text()) if p.exists() else {'status':'not_run'}
            entries[engine]=result
            if result.get('status')=='generated_pending_visual_review':
                result['path']=str(root/category/engine/'bo1_aya_model.glb')
                result['sha256']=result['artifact']['sha256']
        for engine,entry in entries.items():
            if 'path' not in entry:continue
            try:
                path=Path(entry['path'])
                if hashlib.sha256(path.read_bytes()).hexdigest()!=entry['sha256']:raise ValueError('GLB hash mismatch')
                parts=renderer.geometries(path)
                matrix=np.asarray(config['alignments'].get(engine,np.eye(4)),dtype=float)
                if matrix.shape!=(4,4):raise ValueError('4x4 orientation required')
                rot=matrix[:3,:3]
                if not np.allclose(rot.T@rot,np.eye(3)) or not np.isclose(np.linalg.det(rot),1) or not np.allclose(matrix[3],[0,0,0,1]):raise ValueError('Rigid orientation only')
                for mesh in parts:mesh.apply_transform(matrix)
                lo=np.min([m.bounds[0] for m in parts],axis=0);hi=np.max([m.bounds[1] for m in parts],axis=0)
                scale=float(max(hi-lo))
                if scale<=0 or not np.isfinite(scale):raise ValueError('Invalid bounds')
                norm=np.eye(4);norm[:3,:3]*=2/scale;norm[:3,3]=-(lo+hi)/scale
                for mesh in parts:mesh.apply_transform(norm)
                meshes[engine]=parts
                entry['diagnostics']={'faces':sum(len(m.faces) for m in parts),'vertices':sum(len(m.vertices) for m in parts),
                    'extent_before_normalization':(hi-lo).tolist(),'normalization':norm.tolist(),
                    'orientation_confirmed':config['alignment_confirmed'].get(engine,True),
                    'appearance_available':engine!='triposg',**renderer.uv_diagnostics(parts)}
            except Exception as exc:entry.update(render_error=type(exc).__name__+': '+str(exc))
        size=config['render_size']
        if meshes:
            bounds=np.array([np.min([m.bounds[0] for ps in meshes.values() for m in ps],axis=0),np.max([m.bounds[1] for ps in meshes.values() for m in ps],axis=0)])
            sheets={kind:Image.new('RGB',(8*size,len(meshes)*(size+28)),'white') for kind in ['geometry','color']}
            for row,(engine,parts) in enumerate(meshes.items()):
                print('Render',category,engine,'eight angles',flush=True)
                for step in range(8):
                    a=step*np.pi/4
                    frames,_=renderer.render(parts,'front',bounds,size,camera_direction=[np.cos(a),0,np.sin(a)],light_direction=[1,2,1])
                    for kind,sheet in sheets.items():
                        frames[kind].save(out/f'bo1_aya_{engine}_{kind}_{step*45:03d}.png')
                        sheet.paste(frames[kind],(step*size,row*(size+28)+28))
                        label=engine+' '+str(step*45)+' deg'+(' NO TEXTURE' if engine=='triposg' and kind=='color' else '')
                        ImageDraw.Draw(sheet).text((step*size+3,row*(size+28)+6),label,fill='black')
            for kind,sheet in sheets.items():sheet.save(out/f'bo1_aya_{kind}_comparison.png')
        page+='<h2>'+html.escape(category)+' — '+html.escape(item['view'])+'</h2>'
        for kind in ['geometry','color']:
            if meshes:page+='<p>'+kind+'</p><img src="'+category+'/comparison/bo1_aya_'+kind+'_comparison.png">'
        page+='<details><summary>Statuts et mesures</summary><pre>'+html.escape(json.dumps(entries,indent=2,ensure_ascii=False))+'</pre></details>'
        for engine in ['triposg','sf3d']:
            if engine in meshes:page+='<p><a download href="'+category+'/'+engine+'/bo1_aya_model.glb">'+engine+' GLB</a></p>'
        records[category]={'models':entries,'decision':'pending_visual_review','render_seconds':time.perf_counter()-started}
        reviews.append({'category':category,'geometry_front':'','geometry_side':'','geometry_back':'','thin_structures':'','texture_details':'','uv_repetitions':'','materials':'','regressions':'','decision':'pending_visual_review'})
    (root/'bo1_aya_report.json').write_text(json.dumps(records,indent=2,ensure_ascii=False),encoding='utf-8')
    (root/'bo1_aya_report.html').write_text(page,encoding='utf-8')
    target=root/'bo1_aya_human_review.csv'
    if not target.exists():
        with target.open('w',newline='',encoding='utf-8') as f:
            writer=csv.DictWriter(f,fieldnames=list(reviews[0]));writer.writeheader();writer.writerows(reviews)
    return records


if __name__=='__main__':report(json.loads(Path(sys.argv[1]).read_text()))
