"""New texture GLBs from the three previous REAL neural outputs, not new inference."""
from pathlib import Path
import sys
sys.path.insert(0,str(Path(__file__).resolve().parents[2]))
import json
import uuid
import hashlib
import numpy as np
from PIL import Image
import trimesh
from ai.bo1_aya.bo1_aya_feathered_uv import texture_feathered_front,to_linear
from ai.bo1_aya.bo1_aya_visible_uv import photographic_faces
from ai.bo1_aya.bo1_aya_hybrid_comparison_render import (
    geometries,render,sheet,texture_sample,uv_diagnostics,VIEWS)


def seam_metric(raw,rgba,path):
    selected,photo_uv=photographic_faces(raw,rgba)
    result=geometries(path)[0]
    expected=trimesh.transform_points(np.asarray(raw.vertices)[raw.faces.reshape(-1)],
        trimesh.transformations.rotation_matrix(-np.pi/2,[1,0,0]))
    assert np.allclose(result.vertices,expected,atol=1e-6)
    new_uv=np.asarray(result.visual.uv)[result.faces]
    atlas=to_linear(np.asarray(result.visual.material.baseColorTexture.convert('RGB'))/255.)
    source=to_linear(rgba[:,:,:3]/255.)
    predicted=np.asarray(raw.visual.vertex_colors)[:,:3]/255.
    old_delta=[];new_delta=[]
    for pair,edge in zip(raw.face_adjacency,raw.face_adjacency_edges):
        if selected[pair[0]]==selected[pair[1]]:continue
        f=int(pair[0] if selected[pair[0]] else pair[1]);hidden=int(pair[1] if selected[pair[0]] else pair[0])
        for s in [.25,.5,.75]:
            weights=[]
            for fi in [f,hidden]:
                weights.append(np.array([(1-s if vi==edge[0] else s if vi==edge[1] else 0.) for vi in raw.faces[fi]]))
            a,b=weights
            photo=texture_sample(source,(a@photo_uv[raw.faces[f]])[None])[0]
            prediction=b@predicted[raw.faces[hidden]]
            old_delta.append(float(np.mean(np.abs(photo-prediction))))
            blended=texture_sample(atlas,(a@new_uv[f])[None])[0]
            rear=texture_sample(atlas,(b@new_uv[hidden])[None])[0]
            new_delta.append(float(np.mean(np.abs(blended-rear))))
    return {'edge_samples':len(old_delta),'before_mean_linear_rgb_jump':float(np.mean(old_delta)),
            'after_mean_linear_rgb_jump':float(np.mean(new_delta)),
            'note':'Albedo discontinuity on the shared seam, not a perceptual or geometry accuracy score.'}


def main():
    root=Path(__file__).resolve().parent
    before=root/'outputs/bo1_aya_visible_uv_real_52690e6ec83a'
    destination=root/'outputs'/('bo1_aya_feathered_uv_'+uuid.uuid4().hex[:12]);destination.mkdir(exist_ok=False)
    records={}
    print('COMPARISON_ROOT',destination,flush=True)
    for category in ['bag','dress','lipstick']:
        out=destination/category;out.mkdir()
        raw_path=before/category/'bo1_aya_model_v9n.glb'
        photo_path=before/category/'bo1_aya_model_segmented.png'
        raw=trimesh.load(raw_path,force='mesh',process=False)
        paths={'visible_plus_x':before/category/'bo1_aya_model.glb'}
        for label,blend in [('shared_material_control',False),('visible_feathered',True)]:
            print('Baking',category,label,flush=True)
            path=out/('bo1_aya_'+label+'.glb')
            report=texture_feathered_front(raw,photo_path,path,blend=blend)
            paths[label]=path
            records.setdefault(category,{})[label]=report
        with Image.open(photo_path) as image:rgba=np.asarray(image.convert('RGBA'))
        records[category]['seam']=seam_metric(raw,rgba,paths['visible_feathered'])
        records[category]['new_neural_inference']=False
        records[category]['source_real_inference_glb']=str(raw_path)
        records[category]['raw_sha256']=hashlib.sha256(raw_path.read_bytes()).hexdigest()
        parts={label:geometries(path) for label,path in paths.items()}
        bounds=np.array([np.min([m.bounds[0] for ms in parts.values() for m in ms],axis=0),
                         np.max([m.bounds[1] for ms in parts.values() for m in ms],axis=0)])
        render_dir=out/'bo1_aya_renders';render_dir.mkdir()
        collected={kind:[] for kind in ['color','shaded','geometry']}
        for index,(label,meshes) in enumerate(parts.items()):
            print('Rendering',category,label,flush=True)
            frames={kind:{} for kind in collected}
            for view in VIEWS:
                rendered,_=render(meshes,view,bounds,384)
                for kind,png in rendered.items():
                    frames[kind][view]=png;png.save(render_dir/f'bo1_aya_{index}_{kind}_{view}.png')
            for kind in collected:collected[kind].append((label,frames[kind]))
            assert sum(len(m.faces) for m in meshes)==len(raw.faces)
            if label!='visible_plus_x':
                records[category][label]['uv']=uv_diagnostics(meshes)
                records[category][label]['glb_sha256']=hashlib.sha256(paths[label].read_bytes()).hexdigest()
        for kind,rows in collected.items():sheet(rows,render_dir/f'bo1_aya_{kind}_comparison.png',384)
        (destination/'bo1_aya_results.json').write_text(json.dumps(records,indent=2),encoding='utf-8')
    html='<!doctype html><meta charset="utf-8"><title>BO1 transition avant après</title><style>body{font-family:system-ui;max-width:1400px;margin:auto;padding:20px}img{max-width:100%}</style><h1>Transitions photo / V9</h1><p>Colonnes +X / +Z / -X. Lignes : avant, matériau commun sans fusion, transition douce. Même cadrage. Couleur sans éclairage coloré ; ce rendu ne simule pas les reflets PBR métalliques.</p>'
    for category in records:
        html+='<h2>'+category+'</h2><img src="'+category+'/bo1_aya_renders/bo1_aya_color_comparison.png"><details><summary>Géométrie</summary><img src="'+category+'/bo1_aya_renders/bo1_aya_geometry_comparison.png"></details>'
    (destination/'bo1_aya_before_after.html').write_text(html,encoding='utf-8')
    print('COMPARISON_DONE',destination,flush=True)


if __name__=='__main__':main()
