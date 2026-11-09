"""Offline scalar-field/extraction audit. No training, texture changes or defaults.

Uses the installed TSR grid/helper and query_triplane, retaining density before
marching cubes. Same conditioning PNG for both existing checkpoints.
"""
import argparse
import gc
from hashlib import sha256
import json
import os
from pathlib import Path
from time import perf_counter
from uuid import uuid4

import numpy as np
from PIL import Image, ImageDraw
from scipy.ndimage import gaussian_filter, binary_erosion

ROOT = Path(__file__).resolve().parent


def digest(path):
    h = sha256()
    with Path(path).open('rb') as stream:
        for block in iter(lambda: stream.read(4*1024*1024), b''):
            h.update(block)
    return h.hexdigest()


def rear_boundary(density, threshold, radius):
    """First occupied X, with linear grid-edge interpolation; no mesh is used."""
    inside = density >= threshold
    exists = inside.any(axis=0)
    idx = inside.argmax(axis=0)
    yy, zz = np.indices(idx.shape)
    previous = np.maximum(idx-1, 0)
    lo, hi = density[previous, yy, zz], density[idx, yy, zz]
    fraction = np.clip((threshold-lo)/np.maximum(hi-lo, 1e-20), 0, 1)
    coordinate = np.where(idx > 0, previous+fraction, 0)
    rear = -radius + coordinate * (2*radius/(len(density)-1))
    rear[~exists] = np.nan
    return rear, exists


def boundary_stats(rear, mask, radius):
    # Standardize evaluation to 128 pixels; not a modification of geometry.
    grid = np.asarray(Image.fromarray(rear.astype('float32')).resize((128,128),Image.Resampling.BILINEAR))
    valid = np.isfinite(grid)
    roi = binary_erosion(valid, iterations=6)
    filled = np.where(valid, grid, 0)
    weight = gaussian_filter(valid.astype(float), 2)
    trend = gaussian_filter(filled, 2)/np.maximum(weight,1e-10)
    residual = grid-trend
    return {'interior_pixels':int(roi.sum()),
            'rear_highpass_rms_over_domain':float(np.sqrt(np.mean(residual[roi]**2))/(2*radius)) if roi.any() else None,
            'domain_boundary_contacts':int(np.count_nonzero(mask & (rear <= -radius+1e-8)))}


def field_images(field, rear, folder, threshold, radius):
    log = np.log1p(np.maximum(field,0))
    # Shared log scale, NOT per-image contrast normalization.
    middle = field.shape[1]//2
    a = np.uint8(np.clip(log[:,middle,:].T/np.log1p(100),0,1)*255)
    im = Image.fromarray(a[::-1]).resize((512,512))
    ImageDraw.Draw(im).text((8,8),'raw X horizontal / Z up; log1p density [0,100]',fill='white')
    im.save(folder/'bo1_aya_density_slice.png')
    valid = np.isfinite(rear)
    values = np.uint8(np.clip((np.nan_to_num(rear)+radius)/(2*radius),0,1)*255)
    rgb = np.repeat(values[:,:,None],3,axis=2)
    rgb[~valid] = [180,60,60]
    Image.fromarray(rgb.transpose(1,0,2)[::-1]).resize((512,512)).save(folder/f'bo1_aya_rear_field_t{threshold}.png')


def infer(out):
    os.environ.update(HF_HUB_OFFLINE='1',TRANSFORMERS_OFFLINE='1',BO1_3D_DEVICE='cpu',BO1_3D_ALLOW_CPU='1')
    import torch
    import trimesh
    from ai.bo1_aya.bo1_aya_3d_studio_service import BO1AyaTripoSRV5Service
    from ai.bo1_aya.bo1_aya_v9_service import load_overlays, V7, V9G
    torch.set_num_threads(min(6,torch.get_num_threads()))
    weights=[ROOT/'bo1_aya_models/bo1_aya_triposr_v5_full_deploy/model/model.ckpt',V7,V9G]
    hashes={str(p.relative_to(ROOT)):digest(p) for p in weights}
    audit=json.loads((ROOT/'outputs/bo1_aya_uv_integration_audit.json').read_text())
    sources={}
    for item in audit:
        if item['category'] not in {'bag','lipstick'}: continue
        folder=next((ROOT/'.cache/bo1_aya_dev_api/bo1_aya_3d_studio').glob('**/bo1_aya_'+item['job'].replace('-','')))
        if digest(folder/'bo1_aya_model.glb') != item['sha256']:raise ValueError('Original artifact changed')
        sources[item['category']]=folder/'bo1_aya_model_processed.png'
    report={'checkpoints_before':hashes,'conditioning':{k:{'path':str(v),'sha256':digest(v)} for k,v in sources.items()},
            'versions':{'torch':torch.__version__},'device':'cpu','training':False,'variants':[],'fields':[]}
    service=BO1AyaTripoSRV5Service()
    try:
        print('LOAD V5 CPU',flush=True)
        model=service._load_model('cpu');model.eval()
        from tsr.utils import scale_tensor
        radius=float(model.renderer.cfg.radius)
        report['radius']=radius
        for engine in ['v5','v9']:
            factor=1.0
            if engine=='v9':
                factor=load_overlays(model,V7,V9G);model.eval()
            for category,source in sources.items():
                folder=out/category/engine;folder.mkdir(parents=True)
                torch.manual_seed(42)
                with torch.inference_mode():codes=model(Image.open(source).convert('RGB'),device='cpu')
                np.save(folder/'bo1_aya_scene_codes.npy',codes.cpu().numpy())
                for resolution in [128,192,256]:
                    print('FIELD',category,engine,resolution,flush=True)
                    started=perf_counter()
                    model.set_marching_cubes_resolution(resolution)
                    helper=model.isosurface_helper
                    density=np.empty(resolution**3,dtype=np.float32)
                    # Bound query temporaries independently of the full output grid.
                    with torch.inference_mode():
                        for start in range(0,len(density),8192):
                            positions=scale_tensor(helper.grid_vertices[start:start+8192],helper.points_range,(-radius,radius))
                            density[start:start+len(positions)]=model.renderer.query_triplane(model.decoder,positions,codes[0])['density_act'].flatten().cpu().numpy()
                    field=density.reshape((resolution,)*3)
                    np.save(folder/f'bo1_aya_density_r{resolution}.npy',field)
                    if not np.isfinite(field).all():raise ValueError('Nonfinite density')
                    thresholds=[5.,10.,25.] if resolution==128 else ([10.,25.] if engine=='v5' and resolution==256 else [10.])
                    field_stats={'category':category,'engine':engine,'resolution':resolution,'seconds':round(perf_counter()-started,3),
                                 'min':float(field.min()),'max':float(field.max()),'quantiles':np.quantile(field,[.5,.9,.99,.999]).tolist()}
                    report['fields'].append(field_stats)
                    for threshold in thresholds:
                        rear,mask=rear_boundary(field,threshold,radius)
                        np.save(folder/f'bo1_aya_rear_r{resolution}_t{threshold:g}.npy',rear)
                        if resolution==128:field_images(field,rear,folder,threshold,radius)
                        start=perf_counter()
                        vertices,faces=helper(-(torch.from_numpy(density[:,None])-threshold))
                        vertices=scale_tensor(vertices,helper.points_range,(-radius,radius)).cpu().numpy()
                        mesh=trimesh.Trimesh(vertices,faces.cpu().numpy())
                        if not len(mesh.faces):raise ValueError('Empty extraction')
                        # Check real neural density at MC vertices, before any depth correction.
                        with torch.inference_mode():
                            check=model.renderer.query_triplane(model.decoder,torch.as_tensor(mesh.vertices,dtype=torch.float32),codes[0])['density_act'].flatten().cpu().numpy()
                        stats=boundary_stats(rear,mask,radius)
                        stats.update(category=category,engine=engine,resolution=resolution,threshold=threshold,
                                     vertices=len(mesh.vertices),faces=len(mesh.faces),depth_factor=factor,
                                     vertex_density_abs_median=float(np.median(np.abs(check-threshold))),
                                     vertex_density_abs_p95=float(np.quantile(np.abs(check-threshold),.95)),
                                     extraction_seconds=round(perf_counter()-start,3))
                        # Exports before depth correction isolate the learned field.
                        mesh.apply_transform(trimesh.transformations.rotation_matrix(-np.pi/2,[1,0,0]))
                        filename=f'bo1_aya_r{resolution}_t{threshold:g}.glb'
                        mesh.export(folder/filename)
                        stats['file']=str((folder/filename).relative_to(out))
                        if engine=='v9' and resolution==128 and threshold==10:
                            corrected=mesh.copy();v=corrected.vertices.copy();cx=(v[:,0].min()+v[:,0].max())/2
                            v[:,0]=cx+factor*(v[:,0]-cx);corrected.vertices=v
                            corrected.export(folder/'bo1_aya_production_depth.glb')
                            original=trimesh.load(source.with_name('bo1_aya_model_v9n.glb'),force='mesh',process=False)
                            original.apply_transform(trimesh.transformations.rotation_matrix(-np.pi/2,[1,0,0]))
                            from scipy.spatial import cKDTree
                            stats['production_faces']=len(original.faces)
                            stats['production_symmetric_vertex_distance']=float(max(cKDTree(original.vertices).query(corrected.vertices)[0].max(),cKDTree(corrected.vertices).query(original.vertices)[0].max()))
                        report['variants'].append(stats)
                    (out/'bo1_aya_results.json').write_text(json.dumps(report,indent=2))
                    del density,field;gc.collect()
                del codes;gc.collect()
        report['checkpoints_after']={name:digest(ROOT/name) for name in hashes}
        assert report['checkpoints_after']==hashes
        assert all(digest(Path(x['path']))==x['sha256'] for x in report['conditioning'].values())
        (out/'bo1_aya_results.json').write_text(json.dumps(report,indent=2))
    finally:service.close()
    print('INFERENCE_COMPLETE',out,flush=True)


def render_run(out, category_only=None):
    from ai.bo1_aya.bo1_aya_hybrid_comparison_render import geometries,render
    report=json.loads((out/'bo1_aya_results.json').read_text())
    html=['<meta charset="utf-8"><style>body{font:16px sans-serif}img{max-width:100%}</style><h1>Density / extraction diagnostic</h1><p>Raw learned geometry, no V9 depth factor unless named production_depth. Same eight azimuths (+X front), shared framing and fixed neutral light. No texture or correction.</p>']
    for category in ['bag','lipstick']:
        if category_only and category != category_only:continue
        variants=[(f"{v['engine']} r{v['resolution']} t{v['threshold']:g}",out/v['file']) for v in report['variants'] if v['category']==category]
        variants.append(('v9 production_depth',out/category/'v9/bo1_aya_production_depth.glb'))
        parts=[geometries(p) for _,p in variants]
        bounds=np.array([np.min([m.bounds[0] for group in parts for m in group],axis=0),np.max([m.bounds[1] for group in parts for m in group],axis=0)])
        sheet=Image.new('RGB',(192*8,216*len(variants)),'white')
        for row,((label,path),group) in enumerate(zip(variants,parts)):
            print('RENDER',category,label,flush=True)
            for i in range(8):
                a=i*np.pi/4
                images,_=render(group,'front',bounds,192,camera_direction=[np.cos(a),0,np.sin(a)],light_direction=[1,2,1])
                image=images['geometry'];image.save(path.with_name(path.stem+f'_gray_{i*45:03d}.png'))
                sheet.paste(image,(i*192,row*216+24))
                ImageDraw.Draw(sheet).text((i*192+3,row*216+4),label+f' / {i*45}',fill='black')
            html.append(f'<p>{category} {label}: <a href="{path.relative_to(out).as_posix()}">GLB</a></p>')
        filename=f'bo1_aya_{category}_gray.png';sheet.save(out/filename)
        html.append(f'<h2>{category}</h2><img src="{filename}">')
    filename=f'bo1_aya_{category_only}_comparison.html' if category_only else 'bo1_aya_comparison.html'
    (out/filename).write_text('\n'.join(html),encoding='utf-8')
    print('RENDER_COMPLETE',out,flush=True)


def analyze(out):
    """Mesh-vs-grid checks and cross-resolution relief persistence, no model load."""
    import trimesh
    from scipy.ndimage import map_coordinates
    report=json.loads((out/'bo1_aya_results.json').read_text())
    radius=report['radius']
    summary={'mesh_grid_checks':[], 'comparisons':[], 'density_v5_v9':[]}
    for item in report['variants']:
        mesh=trimesh.load(out/item['file'],force='mesh',process=False)
        mesh.apply_transform(trimesh.transformations.rotation_matrix(np.pi/2,[1,0,0]))
        folder=out/item['category']/item['engine']
        field=np.load(folder/f"bo1_aya_density_r{item['resolution']}.npy",mmap_mode='r')
        if item['resolution']==128:
            rear,mask=rear_boundary(field,item['threshold'],radius)
            field_images(field,rear,folder,item['threshold'],radius)
        coordinates=(mesh.vertices+radius)/(2*radius)*(item['resolution']-1)
        values=map_coordinates(field,coordinates.T,order=1,mode='nearest')
        summary['mesh_grid_checks'].append({**item,
            'grid_interpolated_density_abs_median':float(np.median(np.abs(values-item['threshold']))),
            'grid_interpolated_density_abs_p95':float(np.quantile(np.abs(values-item['threshold']),.95))})
    def mapped(category,engine,resolution,threshold=10):
        grid=np.load(out/category/engine/f'bo1_aya_rear_r{resolution}_t{threshold}.npy')
        return np.asarray(Image.fromarray(grid.astype('float32')).resize((128,128),Image.Resampling.BILINEAR))
    for category in ['bag','lipstick']:
        fa=np.load(out/category/'v5/bo1_aya_density_r128.npy')
        fb=np.load(out/category/'v9/bo1_aya_density_r128.npy')
        occupied=(fa>=5)|(fb>=5)
        a,b=np.log1p(fa[occupied]),np.log1p(fb[occupied])
        summary['density_v5_v9'].append({'category':category,'resolution':128,
            'region':'union density >=5 (either model), identical coordinates',
            'voxel_count':int(occupied.sum()),'log1p_density_correlation':float(np.corrcoef(a,b)[0,1]),
            'log1p_density_mean_absolute_difference':float(np.mean(np.abs(a-b)))})
        del fa,fb
        pairs=[(e,128,e,256) for e in ['v5','v9']]+[('v5',256,'v9',256)]
        for ea,ra,eb,rb in pairs:
            a,b=mapped(category,ea,ra),mapped(category,eb,rb)
            roi=binary_erosion(np.isfinite(a)&np.isfinite(b),iterations=6)
            def highpass(grid):
                valid=np.isfinite(grid)
                trend=gaussian_filter(np.nan_to_num(grid),2)/np.maximum(gaussian_filter(valid.astype(float),2),1e-10)
                return grid-trend
            ha,hb=highpass(a),highpass(b)
            summary['comparisons'].append({'category':category,'a':f'{ea}/{ra}','b':f'{eb}/{rb}',
                'rear_relief_correlation':float(np.corrcoef(ha[roi],hb[roi])[0,1]),
                'a_rear_highpass_rms_over_domain':float(np.sqrt(np.mean(ha[roi]**2))/(2*radius)),
                'b_rear_highpass_rms_over_domain':float(np.sqrt(np.mean(hb[roi]**2))/(2*radius)),
                'rear_depth_rms_difference_over_domain':float(np.sqrt(np.mean((a[roi]-b[roi])**2))/(2*radius)),
                'pixels':int(roi.sum())})
        # Shared-range rear-depth map and central Z profile, calculated without mesh.
        page=Image.new('RGB',(4*384,450),'white')
        for col,(engine,resolution) in enumerate([('v5',128),('v5',256),('v9',128),('v9',256)]):
            rear=mapped(category,engine,resolution)
            byte=np.uint8(np.clip((np.nan_to_num(rear)+radius)/(2*radius),0,1)*255)
            rgb=np.repeat(byte[:,:,None],3,axis=2);rgb[~np.isfinite(rear)]=[180,60,60]
            page.paste(Image.fromarray(rgb.transpose(1,0,2)[::-1]).resize((384,384)),(col*384,28))
            draw=ImageDraw.Draw(page);draw.text((col*384+6,5),f'{engine} r{resolution}: rear depth, no mesh',fill='black')
        page.save(out/f'bo1_aya_{category}_field_comparison.png')
        residual_page=Image.new('RGB',(4*384,430),'white')
        for col,(engine,resolution) in enumerate([('v5',128),('v5',256),('v9',128),('v9',256)]):
            rear=mapped(category,engine,resolution);valid=np.isfinite(rear)
            trend=gaussian_filter(np.nan_to_num(rear),2)/np.maximum(gaussian_filter(valid.astype(float),2),1e-10)
            # Fixed signed display range, not a geometry or field modification.
            signed=np.clip((rear-trend)/(.01*2*radius),-1,1)
            rgb=np.ones((*rear.shape,3))
            rgb[:,:,0]-=np.maximum(-signed,0);rgb[:,:,2]-=np.maximum(signed,0);rgb[:,:,1]-=np.abs(signed)
            rgb[~valid]=[.7,.7,.7]
            im=Image.fromarray(np.uint8(np.clip(rgb,0,1)*255).transpose(1,0,2)[::-1]).resize((384,384))
            residual_page.paste(im,(col*384,28));ImageDraw.Draw(residual_page).text((col*384+5,5),f'{engine} r{resolution}: signed rear relief',fill='black')
        ImageDraw.Draw(residual_page).text((5,415),'White=0; red/blue= +/- 1% domain (clipped). Gaussian sigma=2/128, diagnostic only; gray=outside.',fill='black')
        residual_page.save(out/f'bo1_aya_{category}_field_relief.png')
    (out/'bo1_aya_analysis.json').write_text(json.dumps(summary,indent=2))
    print(json.dumps(summary['comparisons'],indent=2),flush=True)


if __name__=='__main__':
    parser=argparse.ArgumentParser();parser.add_argument('stage',choices=['infer','render','analyze']);parser.add_argument('--out',type=Path)
    parser.add_argument('--category',choices=['bag','lipstick'])
    args=parser.parse_args();out=(args.out or ROOT/'outputs'/('bo1_aya_density_'+uuid4().hex[:12])).resolve()
    if not out.is_relative_to((ROOT/'outputs').resolve()):raise ValueError('BO1 outputs required')
    if args.stage=='infer' and out.exists() and any(out.iterdir()):raise FileExistsError('New diagnostic directory required')
    out.mkdir(parents=True,exist_ok=True)
    print('OUTPUT',out,flush=True)
    if args.stage=='infer':infer(out)
    elif args.stage=='render':render_run(out,args.category)
    else:analyze(out)
