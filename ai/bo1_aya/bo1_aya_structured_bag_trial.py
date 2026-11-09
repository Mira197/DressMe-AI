"""One hypothesis-driven rear panel replacement, never deployed automatically.

Not Laplacian smoothing: a single global quadratic height surface is fitted to
the bag panel. Boundaries and observed vertices remain fixed. No parameter sweep.
"""
from pathlib import Path
from hashlib import sha256
from uuid import uuid4
import json
import numpy as np
from PIL import Image,ImageDraw
from scipy.ndimage import distance_transform_edt, label
from scipy.signal import find_peaks
from scipy.sparse import coo_matrix
from scipy.sparse.csgraph import dijkstra
import trimesh
from ai.bo1_aya.bo1_aya_rear_surface_experiment import visibility
from ai.bo1_aya.bo1_aya_texture_completion import observed_front
from ai.bo1_aya.bo1_aya_hybrid_comparison_render import geometries,render

ROOT=Path(__file__).resolve().parent
SOURCE=ROOT/'outputs/bo1_aya_material_validation_11b0a36c696e/bag/bo1_aya_material_aware.glb'


def trial(parts):
    offsets=np.r_[0,np.cumsum([len(m.vertices) for m in parts])]
    original=np.concatenate([m.vertices for m in parts])
    original_faces=np.concatenate([m.faces+offsets[i] for i,m in enumerate(parts)])
    points,inverse=np.unique(original,axis=0,return_inverse=True)
    mesh=trimesh.Trimesh(points,inverse[original_faces],process=False)
    diagonal=float(np.linalg.norm(mesh.extents));size=384
    rear,mask,xy,zrear=visibility(mesh,[-1,0,0],size)
    front,_,_,zfront=visibility(mesh,[1,0,0],size)
    # Body = broadest contiguous height band in the rear silhouette. The thin
    # arch of the handle has few occupied pixels per row and is excluded.
    counts=mask.sum(axis=1);bands,n=label(counts>=.7*counts.max())
    if not n:raise ValueError('Structured panel could not be identified')
    chosen=1+np.argmax(np.bincount(bands)[1:]);rows=np.where(bands==chosen)[0]
    low,high=int(rows.min()+8),int(rows.max()-8)
    if high-low<24:raise ValueError('Panel band too narrow; abstain')
    rear_faces=rear & (mesh.face_normals[:,0]<-.55)
    eligible=np.zeros(len(points),bool);eligible[np.unique(mesh.faces[rear_faces])]=True
    protected=~eligible
    protected[np.unique(mesh.faces[observed_front(mesh)|front])]=True
    protected |= (xy[:,1]<=low)|(xy[:,1]>=high)
    # Do not pull vertices shared with the sides or the top/bottom junction.
    protected[np.unique(mesh.faces[~rear_faces])]=True
    edge_counts=np.bincount(mesh.edges_unique_inverse)
    protected[mesh.edges_unique[edge_counts!=2].ravel()]=True
    protected[mesh.face_adjacency_edges[mesh.face_adjacency_angles>np.deg2rad(40)].ravel()]=True
    # Explicit silhouette protection from all eight requested viewpoints.
    for i in range(8):
        a=i*np.pi/4
        _,outline,projected,_=visibility(mesh,[np.cos(a),0,np.sin(a)],size)
        distance=distance_transform_edt(outline)
        ij=np.clip(np.rint(projected).astype(int),0,size-1)
        protected |= distance[ij[:,1],ij[:,0]]<=3
    for axis in range(3):
        protected |= np.isclose(points[:,axis],mesh.bounds[0,axis],atol=1e-9)
        protected |= np.isclose(points[:,axis],mesh.bounds[1,axis],atol=1e-9)
    movable=~protected
    if movable.sum()<32:raise ValueError('Too few unprotected rear vertices; abstain')
    center=points[movable,1:].mean(axis=0)
    yz=(points[:,1:]-center)/diagonal;y,z=yz.T
    design=np.column_stack([np.ones(len(y)),y,z,y*y,y*z,z*z])
    fit_region=eligible & (xy[:,1]>low)&(xy[:,1]<high)
    matrix=design[fit_region];values=points[fit_region,0];weights=np.ones(len(values))
    for _ in range(6):
        coefficients=np.linalg.lstsq(matrix*np.sqrt(weights[:,None]),values*np.sqrt(weights),rcond=None)[0]
        residual=values-matrix@coefficients
        scale=max(1.4826*np.median(np.abs(residual-np.median(residual))),diagonal*1e-5)
        weights=np.minimum(1,1.5*scale/np.maximum(np.abs(residual),1e-15))
    target=design@coefficients
    edges=mesh.edges_unique;length=np.linalg.norm(points[edges[:,0]]-points[edges[:,1]],axis=1)
    graph=coo_matrix((np.r_[length,length],(np.r_[edges[:,0],edges[:,1]],np.r_[edges[:,1],edges[:,0]])),shape=(len(points),)*2).tocsr()
    distance=dijkstra(graph,directed=False,indices=np.flatnonzero(protected),min_only=True)
    t=np.clip(distance/(.08*diagonal),0,1);blend=t*t*(3-2*t)
    delta=(target-points[:,0])*blend;delta[protected]=0
    new=points.copy();new[:,0]+=delta
    repaired=mesh.copy();repaired.vertices=new
    dot=np.einsum('ij,ij->i',mesh.face_normals,repaired.face_normals)
    ij=np.clip(np.rint(xy).astype(int),0,size-1)
    front_x=zfront[ij[:,1],size-1-ij[:,0]]+mesh.bounds.mean(axis=0)[0]
    thickness=front_x-new[:,0]
    changed_faces=np.any(np.abs(delta[mesh.faces])>1e-12,axis=1)
    border=np.any(protected[mesh.faces],axis=1)&changed_faces
    angles=np.arccos(np.clip(dot,-1,1))
    stats={'hypothesis':'structured bag, broad rear body approximated by one quadratic graph',
        'category_scope':'this bag only; not an automatic category rule',
        'movable_vertices':int(movable.sum()),'moved_vertices':int((np.abs(delta)>1e-12).sum()),
        'protected_vertices':int(protected.sum()),'panel_rows':[low,high],
        'quadratic_coefficients':coefficients.tolist(), 'transition_width_over_diagonal':.08,
        'protected_max_displacement':float(np.abs(new[protected]-points[protected]).max()),
        'handle_and_upper_boundary_max_displacement':float(np.abs(new[xy[:,1]<=low]-points[xy[:,1]<=low]).max()),
        'lateral_coordinates_max_displacement':float(np.abs(new[:,1:]-points[:,1:]).max()),
        'max_displacement_over_diagonal':float(np.abs(delta).max()/diagonal),
        'bounds_max_delta':float(np.abs(repaired.bounds-mesh.bounds).max()),
        'flipped_triangles':int((dot[changed_faces]<=0).sum()),
        'max_boundary_triangle_rotation_degrees':float(np.rad2deg(angles[border]).max()) if border.any() else 0,
        'thin_or_crossed_front_vertices':int((movable & ((thickness<.02*diagonal)|~np.isfinite(thickness))).sum()),
        'fit_rms_before':float(np.sqrt(np.mean((points[movable,0]-target[movable])**2))),
        'fit_rms_after':float(np.sqrt(np.mean((new[movable,0]-target[movable])**2))),
        'fit_is_shape_prior_not_ground_truth':True,
        'intersection_certification':'not_performed; candidate cannot be accepted without it'}
    # Oscillation diagnostic on rear-depth scanlines; not a semantic defect detector.
    oscillations=[]
    for row in np.linspace(low+4,high-4,5).astype(int):
        signal=zrear[row];valid=np.isfinite(signal)
        if valid.sum()<16:continue
        data=signal[valid]
        peaks,_=find_peaks(data,prominence=diagonal*.001)
        troughs,_=find_peaks(-data,prominence=diagonal*.001)
        oscillations.append({'row':int(row),'peaks':len(peaks),'troughs':len(troughs)})
    stats['rear_depth_oscillations']=oscillations
    results=[]
    new_normals=repaired.vertex_normals
    normal_delta=new_normals-mesh.vertex_normals
    for i,part in enumerate(parts):
        result=part.copy(include_cache=True);ids=inverse[offsets[i]:offsets[i+1]]
        positions=part.vertices.copy();positions[:,0]+=delta[ids];result.vertices=positions
        normals=part.vertex_normals.copy()+normal_delta[ids]
        normals/=np.maximum(np.linalg.norm(normals,axis=1,keepdims=True),1e-12)
        normals[protected[ids]]=part.vertex_normals[protected[ids]]
        result.vertex_normals=normals
        results.append(result)
    return results,stats


def run():
    out=ROOT/'outputs'/('bo1_aya_structured_bag_'+uuid4().hex[:12]);out.mkdir()
    before_hash=sha256(SOURCE.read_bytes()).hexdigest()
    original=geometries(SOURCE)
    candidate,stats=trial(original)
    (out/'bo1_aya_before.glb').write_bytes(SOURCE.read_bytes())
    scene=trimesh.Scene()
    for i,mesh in enumerate(candidate):scene.add_geometry(mesh,node_name=f'bo1_aya_part_{i}')
    def sampler(tree):
        tree['samplers']=[{'magFilter':9729,'minFilter':9729,'wrapS':33071,'wrapT':33071}]
        for texture in tree.get('textures',[]):texture['sampler']=0
    (out/'bo1_aya_after_REVIEW_ONLY.glb').write_bytes(trimesh.exchange.gltf.export_glb(scene,tree_postprocessor=sampler))
    stats.update(source=str(SOURCE.relative_to(ROOT)),source_sha256=before_hash,
        source_strategy='material_aware over visible_harmonized',one_candidate_only=True,training=False)
    sheets={k:Image.new('RGB',(8*256,2*280),'white') for k in ['geometry','shaded']}
    bounds=np.array([np.min([m.bounds[0] for m in original],axis=0),np.max([m.bounds[1] for m in original],axis=0)])
    errors=[];baseline={};front_error=None
    for row,(name,parts) in enumerate([('before',original),('after',candidate)]):
        print('RENDER',name,flush=True)
        for i in range(8):
            angle=i*np.pi/4
            images,mask=render(parts,'front',bounds,256,camera_direction=[np.cos(angle),0,np.sin(angle)],light_direction=[1,2,1])
            if row==0:baseline[i]=(images,mask)
            else:
                errors.append(int(np.count_nonzero(mask!=baseline[i][1])))
                if i==0:front_error=int(np.abs(np.asarray(images['shaded']).astype(int)-np.asarray(baseline[i][0]['shaded']).astype(int)).max())
            for key,sheet in sheets.items():
                images[key].save(out/f'bo1_aya_{name}_{key}_{i*45:03d}.png')
                sheet.paste(images[key],(i*256,row*280+24));ImageDraw.Draw(sheet).text((i*256+3,row*280+4),f'{name} {i*45}',fill='black')
    for key,sheet in sheets.items():sheet.save(out/f'bo1_aya_{key}_comparison.png')
    rejection=[]
    if stats['flipped_triangles']:rejection.append('inverted_triangles')
    if stats['max_displacement_over_diagonal']>.03:rejection.append('excessive_depth_change')
    if stats['thin_or_crossed_front_vertices']:rejection.append('insufficient_front_separation')
    if stats['bounds_max_delta']>1e-8:rejection.append('bounds_changed')
    if front_error:rejection.append('front_render_changed')
    if any(errors):rejection.append('silhouette_not_strictly_preserved')
    if stats['max_boundary_triangle_rotation_degrees']>10:rejection.append('boundary_continuity_not_satisfactory')
    # In the absence of a robust triangle-intersection certification, never mark
    # this experimental replacement safe merely because the visible views pass.
    rejection.append('self_intersections_not_certified')
    stats.update(front_max_rgb_error=front_error,silhouette_changes=errors,
                 rejection_reasons=rejection,decision='REJECTED',deployed=False)
    stats['textures_and_uv_preserved']=all(np.array_equal(a.visual.uv,b.visual.uv) and np.array_equal(np.asarray(a.visual.material.baseColorTexture),np.asarray(b.visual.material.baseColorTexture)) for a,b in zip(original,candidate))
    assert sha256(SOURCE.read_bytes()).hexdigest()==before_hash
    (out/'bo1_aya_results.json').write_text(json.dumps(stats,indent=2))
    html='<meta charset="utf-8"><style>img{max-width:100%}body{font:16px sans-serif}</style><h1>Single structured-bag hypothesis — REJECTED</h1><p>Diagnostic only. Existing textures; no remeshing. Same eight cameras/light. No further variants.</p><a href="bo1_aya_before.glb">Before GLB</a> | <a href="bo1_aya_after_REVIEW_ONLY.glb">Rejected candidate GLB</a>'
    html+=''.join(f'<h2>{key}</h2><img src="bo1_aya_{key}_comparison.png">' for key in sheets)
    (out/'bo1_aya_comparison.html').write_text(html)
    print('RESULT',out,json.dumps(stats),flush=True)


if __name__=='__main__':run()
