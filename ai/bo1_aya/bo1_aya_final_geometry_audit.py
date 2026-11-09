"""Final offline V5/V9/V11 density comparison; no repair or active changes."""
import argparse
import json
import os
from pathlib import Path
from time import perf_counter
from uuid import uuid4
import numpy as np
from PIL import Image, ImageDraw
from scipy.ndimage import gaussian_filter, binary_erosion
from ai.bo1_aya.bo1_aya_density_diagnostic import digest, rear_boundary

ROOT=Path(__file__).resolve().parent
BASE=ROOT/'outputs/bo1_aya_density_7b206fa39e77'
V11=Path(r'G:\Mon Drive\bo1_aya_v11c_real_dataset\v11i_finetuning\v11_best_experimental.pt')
EXPECTED='4eecf3a09a0c33988eaa00d6ca8776e3b5d553077bdb51830111de59efb068a9'


def infer(out):
    os.environ.update(HF_HUB_OFFLINE='1',TRANSFORMERS_OFFLINE='1',BO1_3D_ALLOW_CPU='1',BO1_3D_DEVICE='cpu')
    import torch,trimesh
    from ai.bo1_aya.bo1_aya_3d_studio_service import BO1AyaTripoSRV5Service
    torch.set_num_threads(6)
    before=digest(V11)
    if before!=EXPECTED:raise ValueError('V11 differs from original comparison checkpoint')
    payload=torch.load(V11,map_location='cpu',weights_only=True)
    decoder=payload['decoder']
    if not all(torch.isfinite(v).all() for v in decoder.values()):raise ValueError('Invalid decoder')
    service=BO1AyaTripoSRV5Service()
    report={'v11_checkpoint_sha256':before,'base_run':str(BASE),'configuration':{'resolution':256,'threshold':10.,'depth_correction':False},'products':{}}
    try:
        print('LOAD V5 + strict V11 decoder; reuse V5 scene codes',flush=True)
        model=service._load_model('cpu');model.eval()
        model.decoder.load_state_dict(decoder,strict=True)
        from tsr.utils import scale_tensor
        model.set_marching_cubes_resolution(256);helper=model.isosurface_helper
        radius=float(model.renderer.cfg.radius);report['radius']=radius
        for category in ['bag','lipstick']:
            folder=out/category;folder.mkdir()
            codes_path=BASE/category/'v5/bo1_aya_scene_codes.npy'
            codes=torch.from_numpy(np.load(codes_path))
            density=np.empty(256**3,dtype=np.float32);start=perf_counter()
            print('REAL V11 FIELD',category,flush=True)
            with torch.inference_mode():
                for i in range(0,len(density),8192):
                    positions=scale_tensor(helper.grid_vertices[i:i+8192],helper.points_range,(-radius,radius))
                    density[i:i+len(positions)]=model.renderer.query_triplane(model.decoder,positions,codes[0])['density_act'].flatten().numpy()
            np.save(folder/'bo1_aya_v11_density.npy',density.reshape((256,)*3))
            vertices,faces=helper(-(torch.from_numpy(density[:,None])-10.))
            vertices=scale_tensor(vertices,helper.points_range,(-radius,radius))
            mesh=trimesh.Trimesh(vertices.numpy(),faces.numpy())
            mesh.apply_transform(trimesh.transformations.rotation_matrix(-np.pi/2,[1,0,0]))
            mesh.export(folder/'bo1_aya_v11.glb')
            report['products'][category]={'codes_sha256':digest(codes_path),'vertices':len(mesh.vertices),'faces':len(mesh.faces),'seconds':perf_counter()-start}
            (out/'bo1_aya_inference.json').write_text(json.dumps(report,indent=2))
    finally:service.close()
    assert digest(V11)==before
    report['checkpoint_unchanged']=True
    (out/'bo1_aya_inference.json').write_text(json.dumps(report,indent=2))
    print('INFERENCE_COMPLETE',out,flush=True)


def compare_maps(fields,radius):
    maps={}
    for engine,field in fields.items():
        rear,mask=rear_boundary(field,10.,radius)
        front=-rear_boundary(field[::-1],10.,radius)[0]
        maps[engine]=(rear,front,mask)
    common=binary_erosion(np.logical_and.reduce([m[2] for m in maps.values()]),iterations=8)
    if not common.any():raise ValueError('No comparable interior region; abstain')
    zvalid=np.where(common)[1];bounds=np.linspace(zvalid.min(),zvalid.max()+1,5)
    metrics={}
    for engine,(rear,front,mask) in maps.items():
        valid=np.isfinite(rear)
        trend=gaussian_filter(np.nan_to_num(rear),4)/np.maximum(gaussian_filter(valid.astype(float),4),1e-10)
        residual=rear-trend
        regional=[]
        for i in range(4):
            selected=common & (np.arange(common.shape[1])[None,:]>=bounds[i]) & (np.arange(common.shape[1])[None,:]<bounds[i+1])
            regional.append(float(np.sqrt(np.mean(residual[selected]**2))/(2*radius)) if selected.any() else None)
        metrics[engine]={'rear_rms_quartiles_bottom_to_top':regional,
            'front_depth_rms_vs_v5_over_domain':float(np.sqrt(np.mean((front[common]-maps['v5'][1][common])**2))/(2*radius)),
            'rear_depth_rms_vs_v5_over_domain':float(np.sqrt(np.mean((rear[common]-maps['v5'][0][common])**2))/(2*radius)),
            'silhouette_iou_vs_v5':float((mask & maps['v5'][2]).sum()/(mask | maps['v5'][2]).sum()),
            'common_pixels':int(common.sum()),'accuracy_measured':False}
    return metrics


def analyze_render(out):
    from ai.bo1_aya.bo1_aya_hybrid_comparison_render import geometries,render
    inference=json.loads((out/'bo1_aya_inference.json').read_text());radius=inference['radius']
    report={};html=['<meta charset="utf-8"><style>body{font:16px sans-serif}img{max-width:100%}</style><h1>Final geometry audit V5 / V9 / V11</h1><p>All 256/10, before depth correction. Same cameras, neutral light, no repairs. Rows V5/V9/V11.</p>']
    for category in ['bag','lipstick']:
        fields={e:np.load(BASE/category/e/'bo1_aya_density_r256.npy',mmap_mode='r') for e in ['v5','v9']}
        fields['v11']=np.load(out/category/'bo1_aya_v11_density.npy',mmap_mode='r')
        report[category]=compare_maps(fields,radius)
        paths={e:BASE/category/e/'bo1_aya_r256_t10.glb' for e in ['v5','v9']}
        paths['v11']=out/category/'bo1_aya_v11.glb'
        groups={e:geometries(p) for e,p in paths.items()}
        bounds=np.array([np.min([m.bounds[0] for g in groups.values() for m in g],axis=0),np.max([m.bounds[1] for g in groups.values() for m in g],axis=0)])
        sheet=Image.new('RGB',(8*256,3*280),'white')
        for row,(engine,parts) in enumerate(groups.items()):
            print('RENDER',category,engine,flush=True)
            for i in range(8):
                a=i*np.pi/4
                images,_=render(parts,'front',bounds,256,camera_direction=[np.cos(a),0,np.sin(a)],light_direction=[1,2,1])
                image=images['geometry'];image.save(out/category/f'bo1_aya_{engine}_{i*45:03d}.png')
                sheet.paste(image,(i*256,row*280+24));ImageDraw.Draw(sheet).text((i*256+4,row*280+4),f'{engine} {i*45}',fill='black')
            html.append(f'<p>{category} {engine}: <a href="{os.path.relpath(paths[engine],out).replace(chr(92),"/")}">GLB</a></p>')
        sheet.save(out/category/'bo1_aya_comparison.png');html.append(f'<h2>{category}</h2><img src="{category}/bo1_aya_comparison.png">')
    (out/'bo1_aya_metrics.json').write_text(json.dumps(report,indent=2))
    (out/'bo1_aya_comparison.html').write_text('\n'.join(html),encoding='utf-8')
    print('COMPLETE',out,flush=True)


if __name__=='__main__':
    parser=argparse.ArgumentParser();parser.add_argument('stage',choices=['infer','compare']);parser.add_argument('--out',type=Path)
    args=parser.parse_args();out=(args.out or ROOT/'outputs'/('bo1_aya_final_geometry_'+uuid4().hex[:12])).resolve()
    if not out.is_relative_to((ROOT/'outputs').resolve()):raise ValueError('BO1 outputs required')
    if args.stage=='infer' and out.exists():raise FileExistsError(out)
    out.mkdir(exist_ok=True)
    print('OUTPUT',out,flush=True)
    if args.stage=='infer':infer(out)
    else:analyze_render(out)
