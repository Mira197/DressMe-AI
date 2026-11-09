"""Nonperiodic color completion of verified V9 hidden atlas tiles only."""
import numpy as np
from scipy.sparse import coo_matrix
from scipy.sparse.csgraph import dijkstra
from ai.bo1_aya.bo1_aya_feathered_uv import to_linear,to_srgb
from ai.bo1_aya.bo1_aya_visible_uv import raster_samples


def observed_front(mesh):
    """Conservative +X visibility, including partially visible non-photo faces."""
    observed=mesh.face_normals[:,0]>=-.05
    vertices=mesh.vertices-mesh.bounds.mean(axis=0)
    for size in [192,512]:
        points=np.column_stack([-vertices[:,2],-vertices[:,1]])*((size-1)/(mesh.extents.max()*1.16))+(size-1)/2
        buffer=np.full((size,size),-np.inf);owner=np.full((size,size),-1,int)
        for i,face in enumerate(mesh.faces):
            samples=raster_samples(points[face],size)
            if samples is None:continue
            y,x,bary=samples;depth=bary@vertices[face,0];take=depth>buffer[y,x]
            buffer[y[take],x[take]]=depth[take];owner[y[take],x[take]]=i
        observed[np.unique(owner[owner>=0])]=True
    return observed


def complete_hidden_atlas(mesh, atlas, metrics, profile, *, strength=.25):
    if not 0<=strength<=.25:raise ValueError('Conservative strength must be in [0,.25]')
    if metrics.get('texture_strategy')!='visible_harmonized' or metrics.get('front_axis')!='+X raw TSR':
        raise ValueError('Verified visible_harmonized layout required; legacy UV is not inferred')
    h,w=metrics['source_image_size'];left=w+4
    a=np.array(atlas,copy=True);height,width=a.shape[:2]
    uv=mesh.visual.uv[mesh.faces]
    photo=(uv[:,:,0]*width<left).all(axis=1)
    hidden=(uv[:,:,0]*width>=left).all(axis=1)
    if not (photo|hidden).all() or int(hidden.sum())!=metrics['predicted_faces']:
        raise ValueError('Atlas layout does not match provenance')
    provenance={'applied':False,'method':'nonperiodic_palette_mix','geometry_modified':False,
                'front':'unchanged_original_photo_material_and_texture','hidden':'original_V9_harmonized_prediction',
                'strength':strength,'patch_repeated':False,'unseen_accuracy_measured':False}
    if not profile['fill_eligible']:
        return a,photo,hidden,{**provenance,'fallback':'ambiguous_color_pattern_material_or_mask'}
    # Geodesic feather: no color discontinuity at photographically mapped edges.
    positions,inverse=np.unique(mesh.vertices,axis=0,return_inverse=True)
    faces=inverse[mesh.faces]
    edges=np.unique(np.sort(np.concatenate([faces[:,[0,1]],faces[:,[1,2]],faces[:,[2,0]]]),axis=1),axis=0)
    length=np.linalg.norm(positions[edges[:,0]]-positions[edges[:,1]],axis=1)
    graph=coo_matrix((np.r_[length,length],(np.r_[edges[:,0],edges[:,1]],np.r_[edges[:,1],edges[:,0]])),shape=(len(positions),)*2).tocsr()
    protected=photo|observed_front(mesh)
    seeds=np.unique(faces[protected])
    distance=dijkstra(graph,directed=False,indices=seeds,min_only=True)
    t=np.clip(distance/(np.linalg.norm(mesh.extents)*.15),0,1)
    weight=t*t*(3-2*t)*strength
    target=to_linear(np.asarray(profile['dominant_color_rgb'])/255.)
    tile=8;columns=max(1,int(np.ceil(np.sqrt(max(int(hidden.sum()),1)))))
    # Existing exporter fixes tile size to eight. Refuse an unknown layout.
    if metrics['atlas_size']!=[left+columns*tile,max(h+4,int(np.ceil(hidden.sum()/columns))*tile)]:
        raise ValueError('Unsupported tile layout')
    xx,yy=np.meshgrid(np.arange(tile),np.arange(tile));u=(xx-1)/(tile-3);v=(yy-1)/(tile-3)
    bary=np.stack([1-u-v,u,v],axis=-1)
    for index,fi in enumerate(np.flatnonzero(hidden)):
        x=left+(index%columns)*tile;y=(index//columns)*tile
        blend=np.clip(bary@weight[faces[fi]],0,strength)[:,:,None]
        old=to_linear(a[y:y+tile,x:x+tile,:3]/255.)
        a[y:y+tile,x:x+tile,:3]=np.uint8(np.rint(to_srgb(old*(1-blend)+target*blend)*255))
    assert np.array_equal(a[:,:left],np.asarray(atlas)[:,:left])
    return a,protected,~protected,{**provenance,'applied':True,'hidden':'synthesized_statistical_color_mix_with_V9_prediction',
                          'front_protected_faces':int(protected.sum()),'front_visibility_resolutions':[192,512],
                          'fallback':None,'photographic_details_copied_to_hidden':False}
