"""Eight-azimuth comparison; new GLBs are postprocessings of real V9 outputs."""
from pathlib import Path
import sys
sys.path.insert(0,str(Path(__file__).resolve().parents[2]))
import json,uuid,hashlib
import numpy as np
import trimesh
from scipy.spatial import cKDTree
from PIL import Image,ImageDraw
from ai.bo1_aya.bo1_aya_feathered_uv import texture_harmonized_front
from ai.bo1_aya.bo1_aya_hybrid_comparison_render import geometries,render,uv_diagnostics
from ai.bo1_aya.bo1_aya_compare_feathered_uv import seam_metric
from ai.bo1_aya.bo1_aya_3d_studio_service import validate_glb


def digest(path):return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def main():
    root=Path(__file__).resolve().parent
    raw_root=root/'outputs/bo1_aya_visible_uv_real_52690e6ec83a'
    old_root=root/'outputs/bo1_aya_photo_comparison_7f38a46eac49'
    feather_root=root/'outputs/bo1_aya_feathered_uv_75520aeb6442'
    notebook=json.loads((root/'notebooks/BO1_AYA_Hybrid_V1.ipynb').read_text(encoding='utf-8'))
    ns={'validate_glb':validate_glb}
    # Reviewed legacy bag function only, no setup/training/inference cells.
    exec(compile(''.join(notebook['cells'][9]['source']),'bo1_aya_bag_control','exec'),ns)
    destination=root/'outputs'/('bo1_aya_backcolor_360_'+uuid.uuid4().hex[:12]);destination.mkdir(exist_ok=False)
    print('OUTPUT',destination,flush=True)
    records={}
    for category in ['bag','dress','lipstick']:
        out=destination/category;out.mkdir()
        raw_path=raw_root/category/'bo1_aya_model_v9n.glb'
        photo=raw_root/category/'bo1_aya_model_segmented.png'
        raw=trimesh.load(raw_path,force='mesh',process=False)
        raw_hash=digest(raw_path)
        bag_control=out/'bo1_aya_bag_hybrid_control.glb'
        legacy=old_root/category/('bo1_aya_v9x_diagnostic.glb' if category=='lipstick' else 'v9x_textured.glb')
        # The historical UV GLB retains its own triangle order. Use its matching
        # historical raw mesh, not an equal-position regeneration with reordered faces.
        legacy_raw=trimesh.load(old_root/category/'v9_raw.glb',force='mesh',process=False)
        assert cKDTree(raw.vertices).query(legacy_raw.vertices)[0].max()<1e-7
        ns['v10_bag_no_repeat'](legacy_raw,legacy,bag_control)
        corrected=out/'bo1_aya_harmonized.glb'
        print('Photometric candidate',category,flush=True)
        report=texture_harmonized_front(raw,photo,corrected)
        with Image.open(photo) as image:rgba=np.asarray(image.convert('RGBA'))
        report['seam']=seam_metric(raw,rgba,corrected)
        report['before_feathered_seam']=seam_metric(raw,rgba,feather_root/category/'bo1_aya_visible_feathered_final.glb')
        report['real_neural_inference_this_step']=False
        report['source_real_glb']=str(raw_path);report['source_sha256']=raw_hash
        report['bag_control_domain']='bag' if category=='bag' else 'out_of_domain_diagnostic_not_selected'
        paths={'bag_hybrid'+(' diagnostic' if category!='bag' else ''):bag_control,
               'visible_plus_x':raw_root/category/'bo1_aya_model.glb',
               'visible_feathered':feather_root/category/'bo1_aya_visible_feathered_final.glb',
               'visible_harmonized':corrected}
        meshes={name:geometries(path) for name,path in paths.items()}
        bounds=np.array([np.min([m.bounds[0] for ms in meshes.values() for m in ms],axis=0),
                         np.max([m.bounds[1] for ms in meshes.values() for m in ms],axis=0)])
        render_dir=out/'bo1_aya_orbit';render_dir.mkdir()
        frames={name:[] for name in meshes};sheets={kind:Image.new('RGB',(8*256,4*284),'white') for kind in ['color','shaded']}
        for index,(name,parts) in enumerate(meshes.items()):
            print('Orbit',category,name,flush=True)
            for step in range(8):
                angle=step*np.pi/4
                images,_=render(parts,'front',bounds,256,camera_direction=[np.cos(angle),0,np.sin(angle)],light_direction=[1,2,1])
                frames[name].append(images['color'])
                for kind in sheets:
                    file=render_dir/f'bo1_aya_{index}_{kind}_{step*45:03d}.png';images[kind].save(file)
                    sheets[kind].paste(images[kind],(step*256,index*284+28))
                    ImageDraw.Draw(sheets[kind]).text((step*256+4,index*284+6),name+' '+str(step*45)+' deg',fill='black')
            frames[name][0].save(render_dir/f'bo1_aya_{index}_orbit.gif',save_all=True,append_images=frames[name][1:],duration=450,loop=0)
        for kind,image in sheets.items():image.save(out/f'bo1_aya_{kind}_360.png')
        report['new_glb']=str(corrected);report['new_glb_sha256']=digest(corrected)
        report['uv']=uv_diagnostics(meshes['visible_harmonized'])
        assert report['uv']['nonzero_geometry_faces_with_collapsed_uv']==0
        assert sum(len(m.faces) for m in meshes['visible_harmonized'])==len(raw.faces)
        assert digest(raw_path)==raw_hash
        records[category]=report
        (destination/'bo1_aya_results.json').write_text(json.dumps(records,indent=2),encoding='utf-8')
    html='<!doctype html><meta charset="utf-8"><title>BO1 couleurs 360</title><style>body{font-family:system-ui;max-width:1600px;margin:auto;padding:20px}img{max-width:100%}.orbits{display:flex;flex-wrap:wrap}.orbits figure{margin:10px}</style><h1>Couleurs du dos : comparaison 360° échantillonnée</h1><p>8 azimuts espacés de 45°, cadrage commun, lumière monde fixe. Pas de validation PBR Chrome ni de vue réelle du dos. bag_hybrid est un diagnostic hors domaine pour robe et cosmétique. Aucun motif photographique copié sur les faces cachées.</p>'
    for category in records:
        html+='<h2>'+category+'</h2><p><a download href="'+category+'/bo1_aya_harmonized.glb">GLB candidat</a></p><img src="'+category+'/bo1_aya_color_360.png"><details><summary>Diffus neutre</summary><img src="'+category+'/bo1_aya_shaded_360.png"></details><div class="orbits">'
        for i,name in enumerate(['bag_hybrid','visible_plus_x','visible_feathered','visible_harmonized']):
            links=[category+'/bo1_aya_bag_hybrid_control.glb',
                   '../'+raw_root.name+'/'+category+'/bo1_aya_model.glb',
                   '../'+feather_root.name+'/'+category+'/bo1_aya_visible_feathered_final.glb',
                   category+'/bo1_aya_harmonized.glb']
            html+='<figure><figcaption>'+name+' <a download href="'+links[i]+'">GLB</a></figcaption><img src="'+category+'/bo1_aya_orbit/bo1_aya_'+str(i)+'_orbit.gif"></figure>'
        html+='</div>'
    (destination/'bo1_aya_360.html').write_text(html,encoding='utf-8')
    print('COMPLETE',destination,flush=True)


if __name__=='__main__':main()
