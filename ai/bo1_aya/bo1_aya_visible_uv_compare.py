"""Same-frame before/after images and geometry/UV checks, never edits GLBs."""
from pathlib import Path
import sys
sys.path.insert(0,str(Path(__file__).resolve().parents[2]))
import argparse
import hashlib
import json
import numpy as np
from PIL import Image
from scipy.spatial import cKDTree
import trimesh
from ai.bo1_aya.bo1_aya_hybrid_comparison_render import geometries,render,sheet,uv_diagnostics,VIEWS


def sha(path):return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def run(before,after):
    controls=json.loads((before/'bo1_aya_batch_results.json').read_text(encoding='utf-8'))
    results=json.loads((after/'bo1_aya_results.json').read_text(encoding='utf-8'))
    metrics={}
    for category,old in controls.items():
        new=results[category]
        if new.get('status')=='failed':raise RuntimeError(new)
        assert new['source_sha256']==old['image_sha256'],'Different input photo'
        rows=[('V5 control',old['outputs']['v5']['path']),
              ('V11 control',old['outputs']['v11_experimental']['path']),
              ('V9 predicted',old['outputs']['v9']['path']),
              ('Old V9-X'+(' diagnostic' if category=='lipstick' else ''),
               old['outputs']['v9x_diagnostic_only' if category=='lipstick' else 'v9x']['path']),
              ('Old Hybrid = '+old['selected_engine'],old['selected']['path']),
              ('New V9 visible +X',new['path'])]
        meshes={name:geometries(path) for name,path in rows}
        bounds=np.array([np.min([m.bounds[0] for ms in meshes.values() for m in ms],axis=0),
                         np.max([m.bounds[1] for ms in meshes.values() for m in ms],axis=0)])
        output=after/category/'bo1_aya_before_after';output.mkdir(exist_ok=False)
        collected={kind:[] for kind in ['color','geometry','shaded']}
        for index,(name,parts) in enumerate(meshes.items()):
            print('Rendering',category,name,flush=True)
            frames={kind:{} for kind in collected}
            for view in VIEWS:
                rendered,_=render(parts,view,bounds,384)
                for kind,png in rendered.items():
                    frames[kind][view]=png
                    png.save(output/f'bo1_aya_{index}_{kind}_{view}.png')
            for kind in collected:collected[kind].append((name,frames[kind]))
        for kind,images in collected.items():sheet(images,output/f'bo1_aya_{kind}_comparison.png',384)
        raw_old=trimesh.load(before/category/'v9_raw.glb',force='mesh',process=False)
        raw_new=trimesh.load(after/category/'bo1_aya_model_v9n.glb',force='mesh',process=False)
        a,b=np.asarray(raw_old.vertices),np.asarray(raw_new.vertices)
        distance=cKDTree(a).query(b)[0]
        assert len(raw_old.faces)==len(raw_new.faces)
        photo_parts=[m for m in meshes['New V9 visible +X'] if m.visual.kind=='texture']
        assert photo_parts and all(np.min(m.face_normals[:,0])>0 for m in photo_parts)
        diag=uv_diagnostics(meshes['New V9 visible +X'])
        assert diag['nonzero_geometry_faces_with_collapsed_uv']==0
        assert sha(after/category/'bo1_aya_model_segmented.png')==sha(before/category/'segmented.png')
        metrics[category]={'same_source_sha256':True,'identical_preprocessed_mask':True,
            'before_faces':len(raw_old.faces),'after_faces':len(raw_new.faces),
            'new_vs_old_geometry_max_nearest_vertex_distance':float(distance.max()),
            'new_vs_old_geometry_rmse':float(np.sqrt(np.mean(distance**2))),
            'old_uv':uv_diagnostics(meshes[rows[3][0]]),'new_uv':diag,
            'all_photo_faces_on_plus_x':True,'photo_faces':new['photo_faces'],
            'predicted_faces':new['predicted_faces'],'new_service_seconds':new['seconds'],
            'geometry_accuracy_measured':False}
        (after/'bo1_aya_comparison_metrics.json').write_text(json.dumps(metrics,indent=2),encoding='utf-8')
    html='<!doctype html><meta charset="utf-8"><title>BO1 UV avant après</title><style>body{font-family:system-ui;max-width:1400px;margin:auto;padding:20px}img{max-width:100%}</style><h1>BO1 : avant / après projection visible</h1><p>Colonnes fixes : face +X, côté +Z, dos -X. Même cadrage par produit. Contrôles V5/V11 antérieurs inchangés ; trois nouvelles inférences réelles V9. Rendu logiciel neutre, non PBR photoréaliste.</p>'
    for category in controls:
        html+='<h2>'+category+'</h2><img src="'+category+'/bo1_aya_before_after/bo1_aya_color_comparison.png"><details><summary>Géométrie grise</summary><img src="'+category+'/bo1_aya_before_after/bo1_aya_geometry_comparison.png"></details>'
    (after/'bo1_aya_before_after.html').write_text(html,encoding='utf-8')


if __name__=='__main__':
    parser=argparse.ArgumentParser();parser.add_argument('before',type=Path);parser.add_argument('after',type=Path)
    args=parser.parse_args();run(args.before,args.after)
