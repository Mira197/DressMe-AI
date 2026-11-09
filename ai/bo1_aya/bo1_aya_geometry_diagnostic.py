"""Read-only geometric diagnosis of saved real V5/V9/V11 outputs.

No corrections, ranking policy, model load or training. Metrics below describe
predictions; absent reference 3D/cameras, they are not geometric accuracy scores.
"""
from pathlib import Path
import sys
sys.path.insert(0,str(Path(__file__).resolve().parents[2]))
import json,hashlib,uuid
import numpy as np
from PIL import Image,ImageOps,ImageDraw
import trimesh
from scipy.spatial import cKDTree
from ai.bo1_aya.bo1_aya_hybrid_comparison_render import geometries,render


def fingerprint(path):return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def normalize_mask(mask,size=256):
    """Center and isotropically fit binary masks, without anisotropic warping."""
    ys,xs=np.where(mask)
    if not len(xs):raise ValueError('Empty silhouette')
    crop=Image.fromarray(np.uint8(mask[ys.min():ys.max()+1,xs.min():xs.max()+1])*255)
    fitted=ImageOps.contain(crop,(size-8,size-8),Image.Resampling.NEAREST)
    canvas=Image.new('L',(size,size));canvas.paste(fitted,((size-fitted.width)//2,(size-fitted.height)//2))
    return np.asarray(canvas)>0


def iou(a,b):
    union=np.logical_or(a,b).sum()
    return float(np.logical_and(a,b).sum()/union) if union else None


def shape_metrics(mesh):
    vertices=np.asarray(mesh.vertices);faces=np.asarray(mesh.faces)
    if not len(faces) or not np.isfinite(vertices).all():raise ValueError('Invalid geometry')
    ext=np.ptp(vertices,axis=0)
    diagonal=float(np.linalg.norm(ext))
    edges=np.sort(np.vstack([faces[:,[0,1]],faces[:,[1,2]],faces[:,[2,0]]]),axis=1)
    unique,counts=np.unique(edges,axis=0,return_counts=True)
    components=trimesh.graph.connected_components(mesh.face_adjacency,nodes=np.arange(len(faces)),min_len=1)
    areas=mesh.area_faces
    component_areas=sorted([float(areas[ids].sum()) for ids in components],reverse=True)
    # Attribute/export seams can split equal-position vertices. Check this on a
    # read-only diagnostic copy; never label index boundaries as physical holes.
    positions,inverse=np.unique(vertices,axis=0,return_inverse=True)
    welded=trimesh.Trimesh(vertices=positions,faces=inverse[faces],process=False)
    weld_edges=np.sort(np.vstack([welded.faces[:,[0,1]],welded.faces[:,[1,2]],welded.faces[:,[2,0]]]),axis=1)
    _,weld_counts=np.unique(weld_edges,axis=0,return_counts=True)
    weld_components=trimesh.graph.connected_components(welded.face_adjacency,nodes=np.arange(len(faces)),min_len=1)
    epsilon=max(float(np.linalg.norm(ext))*1e-7,1e-12)
    _,near_ids,near_inverse=np.unique(np.rint(vertices/epsilon).astype(np.int64),axis=0,return_index=True,return_inverse=True)
    near_faces=near_inverse[faces]
    near_faces=near_faces[(near_faces[:,0]!=near_faces[:,1])&(near_faces[:,1]!=near_faces[:,2])&(near_faces[:,0]!=near_faces[:,2])]
    near_edges=np.sort(np.vstack([near_faces[:,[0,1]],near_faces[:,[1,2]],near_faces[:,[2,0]]]),axis=1)
    _,near_counts=np.unique(near_edges,axis=0,return_counts=True)
    # Edge-angle proxy depends on sampling; folds can be legitimate high values.
    angles=mesh.face_adjacency_angles
    lengths=np.linalg.norm(vertices[mesh.face_adjacency_edges[:,1]]-vertices[mesh.face_adjacency_edges[:,0]],axis=1)
    normal_turn=float(np.average(angles,weights=np.maximum(lengths,1e-12))) if len(angles) else None
    sums=np.zeros_like(vertices);degree=np.zeros(len(vertices))
    for source,target in [(unique[:,0],unique[:,1]),(unique[:,1],unique[:,0])]:
        np.add.at(sums,source,vertices[target]);np.add.at(degree,source,1)
    lap=np.linalg.norm(vertices-sums/np.maximum(degree[:,None],1),axis=1)/max(diagonal,1e-12)
    height=(vertices[:,1]-vertices[:,1].min())/max(ext[1],1e-12)
    slices=[];centers=[]
    for index in range(20):
        keep=(height>=index/20)&(height<(index+1)/20 if index<19 else height<=1)
        if keep.sum()<8:continue
        points=vertices[keep]
        center_y=float(np.median(points[:,1]));center_x=float(np.median(points[:,0]))
        span_x=float(np.percentile(points[:,0],95)-np.percentile(points[:,0],5))
        centers.append([center_y,center_x]);slices.append({'normalized_height':[(index)/20,(index+1)/20],
            'x_median':center_x,'x_p95_minus_p05_over_height':span_x/max(ext[1],1e-12)})
    slope=float(np.polyfit(np.asarray(centers)[:,0],np.asarray(centers)[:,1],1)[0]) if len(centers)>=3 else None
    quartiles=[]
    for lower in [0,.25,.5,.75]:
        selected=(height>=lower)&(height<lower+.25 if lower<.75 else height<=1)
        quartiles.append({'height_range':[lower,lower+.25],
            'uniform_laplacian_median_over_bbox_diagonal':float(np.median(lap[selected])) if selected.any() else None,
            'vertices':int(selected.sum())})
    return {'vertices':len(vertices),'faces':len(faces),'extent_xyz':ext.tolist(),
        'depth_over_height':float(ext[0]/max(ext[1],1e-12)),
        'width_over_height':float(ext[2]/max(ext[1],1e-12)),
        'surface_area_native_units':float(mesh.area),'watertight':bool(mesh.is_watertight),
        'winding_consistent':bool(mesh.is_winding_consistent),'euler_number':int(mesh.euler_number),
        'boundary_edges':int(np.count_nonzero(counts==1)),
        'nonmanifold_edges':int(np.count_nonzero(counts>2)),
        'components':len(components),'largest_component_area_fraction':component_areas[0]/max(float(mesh.area),1e-12),
        'indexed_component_area_fractions':[area/max(float(mesh.area),1e-12) for area in component_areas],
        'exact_position_weld_diagnostic_only':{'vertices':len(positions),'components':len(weld_components),
            'boundary_edges':int(np.count_nonzero(weld_counts==1)),
            'nonmanifold_edges':int(np.count_nonzero(weld_counts>2)),
            'watertight':bool(welded.is_watertight),
            'note':'Copy-only indexing check, no production welding or assumption that every opening is an error.'},
        'near_position_grid_sensitivity_only':{'grid_cell_native_units':epsilon,'merged_vertex_indices':len(vertices)-len(near_ids),
            'remaining_boundary_edges':int(np.count_nonzero(near_counts==1)),
            'note':'Quantized-grid sensitivity, not an exact distance weld, correction, or proof of a physical hole.'},
        'mean_edge_angle_radians_NOT_accuracy':normal_turn,
        'uniform_laplacian_median_over_bbox_diagonal_NOT_accuracy':float(np.median(lap)),
        'uniform_laplacian_p95_over_bbox_diagonal_NOT_accuracy':float(np.percentile(lap,95)),
        'height_quartiles_bottom_to_top':quartiles,
        'height_slices':slices,
        'x_centerline_trend_angle_degrees_NOT_pose_ground_truth':float(np.degrees(np.arctan(slope))) if slope is not None else None,
        'median_slice_x_span_over_height_NOT_physical_thickness':float(np.median([s['x_p95_minus_p05_over_height'] for s in slices])) if slices else None,
        'limitations':'No metric establishes true thickness, correct rear shape, or semantic preservation of straps/closures.'}


def comparison_metrics(reference,candidate):
    a,b=np.asarray(reference.vertices),np.asarray(candidate.vertices)
    ab=cKDTree(b).query(a)[0];ba=cKDTree(a).query(b)[0]
    return {'symmetric_nearest_vertex_rmse_native_units':float(np.sqrt((np.mean(ab**2)+np.mean(ba**2))/2)),
            'bbox_extent_change_percent':((np.ptp(b,axis=0)/np.maximum(np.ptp(a,axis=0),1e-12)-1)*100).tolist(),
            'reference_is_v5_prediction_NOT_ground_truth':True,
            'vertex_correspondence_assumed':False}


def main():
    import argparse
    parser=argparse.ArgumentParser()
    parser.add_argument('--base',type=Path)
    args=parser.parse_args()
    root=Path(__file__).resolve().parent
    base=args.base or root/'outputs/bo1_aya_photo_comparison_7f38a46eac49'
    records=json.loads((base/'bo1_aya_batch_results.json').read_text(encoding='utf-8'))
    output=root/'outputs'/('bo1_aya_geometry_diagnostic_'+uuid.uuid4().hex[:12]);output.mkdir(exist_ok=False)
    print('DIAGNOSTIC',output,flush=True)
    report={}
    for category,record in records.items():
        if not all(key in record.get('outputs',{}) for key in ['v5','v9','v11_experimental']):
            print('Incomplete triplet, skipped:',category,flush=True)
            continue
        out=output/category;out.mkdir()
        paths={name:Path(record['outputs'][key]['path']) for name,key in [('V5','v5'),('V9','v9'),('V11','v11_experimental')]}
        hashes={str(p):fingerprint(p) for p in paths.values()}
        meshes={name:geometries(path) for name,path in paths.items()}
        assert all(len(parts)==1 for parts in meshes.values())
        bounds=np.array([np.min([parts[0].bounds[0] for parts in meshes.values()],axis=0),
                         np.max([parts[0].bounds[1] for parts in meshes.values()],axis=0)])
        with Image.open(base/category/'segmented.png') as image:source_mask=np.asarray(image.convert('RGBA'))[:,:,3]>127
        source_fit=normalize_mask(source_mask);ys,xs=np.where(source_mask)
        source_aspect=(xs.max()-xs.min()+1)/(ys.max()-ys.min()+1)
        report[category]={'photo_mask_width_over_height':source_aspect,'models':{}}
        sheets={kind:Image.new('RGB',(8*256,3*284),'white') for kind in ['geometry','color']}
        for row,(name,parts) in enumerate(meshes.items()):
            mesh=parts[0];print('Analyze/render',category,name,flush=True)
            stats=shape_metrics(mesh)
            _,frontmask=render(parts,'front',bounds,256,light_direction=[1,2,1])
            fit=normalize_mask(frontmask)
            stats['normalized_front_silhouette_iou_to_source_mask']=iou(source_fit,fit)
            stats['normalized_front_height_quartile_iou_top_to_bottom']=[iou(source_fit[i*64:(i+1)*64],fit[i*64:(i+1)*64]) for i in range(4)]
            stats['difference_to_v5']=comparison_metrics(meshes['V5'][0],mesh)
            stats['source_glb']=str(paths[name]);stats['sha256']=hashes[str(paths[name])]
            report[category]['models'][name]=stats
            silhouette=Image.new('RGB',(256,256),'white');arr=np.asarray(silhouette).copy()
            arr[source_fit]=[60,160,60];arr[fit&~source_fit]=[200,70,70];arr[fit&source_fit]=[50,50,50]
            Image.fromarray(arr).save(out/f'bo1_aya_{name}_source_silhouette.png')
            front_gray=None
            for step in range(8):
                angle=step*np.pi/4
                frames,_=render(parts,'front',bounds,256,camera_direction=[np.cos(angle),0,np.sin(angle)],light_direction=[1,2,1])
                for kind in sheets:
                    frames[kind].save(out/f'bo1_aya_{name}_{kind}_{step*45:03d}.png')
                    sheets[kind].paste(frames[kind],(step*256,row*284+28))
                    ImageDraw.Draw(sheets[kind]).text((step*256+4,row*284+6),name+' '+str(step*45)+' deg',fill='black')
                if step==0:front_gray=frames['geometry']
            # Shared pixel windows, not candidate-specific zoom/registration.
            front_gray.crop((0,0,256,128)).resize((512,256)).save(out/f'bo1_aya_{name}_upper_half_zoom.png')
        for kind,canvas in sheets.items():canvas.save(out/f'bo1_aya_{kind}_comparison.png')
        if 'v9_visible' in record['outputs']:
            from ai.bo1_aya.bo1_aya_hybrid_comparison_render import uv_diagnostics
            textured_path=Path(record['outputs']['v9_visible']['path'])
            before=fingerprint(textured_path)
            parts=geometries(textured_path)
            canvas=Image.new('RGB',(8*256,284),'white')
            for step in range(8):
                angle=step*np.pi/4
                frames,_=render(parts,'front',bounds,256,camera_direction=[np.cos(angle),0,np.sin(angle)],light_direction=[1,2,1])
                frames['color'].save(out/f'bo1_aya_V9_visible_color_{step*45:03d}.png')
                canvas.paste(frames['color'],(step*256,28))
                ImageDraw.Draw(canvas).text((step*256+4,6),'V9 visible '+str(step*45)+' deg',fill='black')
            canvas.save(out/'bo1_aya_textured_comparison.png')
            report[category]['textured_variant']={'source_glb':str(textured_path),'sha256':before,
                'uv':uv_diagnostics(parts),'scope':'V9 visible_feathered only; not a geometry improvement'}
            assert fingerprint(textured_path)==before
        assert all(fingerprint(Path(p))==value for p,value in hashes.items())
        (output/'bo1_aya_metrics.json').write_text(json.dumps(report,indent=2),encoding='utf-8')
    html='<!doctype html><meta charset="utf-8"><title>BO1 diagnostic géométrique</title><style>body{font-family:system-ui;max-width:1600px;margin:auto;padding:20px}img{max-width:100%}.zoom{display:flex;flex-wrap:wrap}.zoom img{width:32%}</style><h1>V5 / V9 / V11 : géométrie</h1><p>Huit azimuts 0–315°, mêmes cadres, lumière monde fixe. Gris : géométrie sans texture. Couleur : couleurs prédites, pas les modes UV. Les métriques ne sont pas une mesure de vérité 3D.</p>'
    for category in report:
        html+='<h2>'+category+'</h2><img src="'+category+'/bo1_aya_geometry_comparison.png"><details><summary>Couleurs prédites</summary><img src="'+category+'/bo1_aya_color_comparison.png"></details><div class="zoom">'
        for name in ['V5','V9','V11']:html+='<img title="'+name+'" src="'+category+'/bo1_aya_'+name+'_upper_half_zoom.png">'
        html+='</div><details><summary>Silhouettes : noir commun, vert source seule, rouge modèle seul</summary>'
        for name in ['V5','V9','V11']:html+='<img width="256" src="'+category+'/bo1_aya_'+name+'_source_silhouette.png">'
        html+='</details>'
        if 'textured_variant' in report[category]:
            html+='<p>V9 visible_feathered, mêmes angles (photo visible seulement ; dos prédit)</p><img src="'+category+'/bo1_aya_textured_comparison.png">'
    (output/'bo1_aya_geometry_comparison.html').write_text(html,encoding='utf-8')
    print('COMPLETE',output,flush=True)


if __name__=='__main__':main()
