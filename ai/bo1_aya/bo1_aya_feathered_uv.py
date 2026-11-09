"""Visibility-preserving linear photo/V9 feathering in one diffuse PBR atlas.

Only strictly visible triangles can contain photo pixels. Hidden triangles bake
only the original predicted colors, never photo details or periodic patterns.
Photo interiors use full source resolution, with no blur or color correction.
"""
from pathlib import Path
import numpy as np
from PIL import Image
from scipy.ndimage import distance_transform_edt
import trimesh
from trimesh.visual.material import PBRMaterial
from trimesh.visual.texture import TextureVisuals
from ai.bo1_aya.bo1_aya_visible_uv import photographic_faces, raster_samples


def to_linear(rgb):
    return np.where(rgb<=.04045,rgb/12.92,((rgb+.055)/1.055)**2.4)


def to_srgb(rgb):
    rgb=np.clip(rgb,0,1)
    return np.where(rgb<=.0031308,12.92*rgb,1.055*rgb**(1/2.4)-.055)


def feather_field(coverage,feather_pixels):
    # Pixel-domain distance avoids fading a whole long triangle merely because
    # its corners lie on the boundary. Width is independent of tessellation.
    distance=distance_transform_edt(np.pad(coverage,1))[1:-1,1:-1]-1
    t=np.clip(distance/feather_pixels,0,1)
    result=t*t*(3-2*t)
    result[~coverage]=0
    return result


def texture_feathered_front(mesh,image_path,output_glb,*,resolution=1024,feather_pixels=2.,tile_size=8,blend=True,harmonize=False):
    output=Path(output_glb)
    if output.exists():raise FileExistsError(output)
    if not 0<feather_pixels<=16:raise ValueError('Feather width must be in (0,16] source pixels')
    if tile_size<6:raise ValueError('Predicted-color tiles need a gutter')
    if mesh.visual.kind!='vertex':raise ValueError('Predicted V9 vertex colors required')
    with Image.open(image_path) as image:rgba=np.asarray(image.convert('RGBA'))
    selected,photo_uv=photographic_faces(mesh,rgba,resolution)
    if not selected.any():raise ValueError('No photographically visible triangles')
    vertices=np.asarray(mesh.vertices);faces=np.asarray(mesh.faces);h,w=rgba.shape[:2]
    predicted=np.asarray(mesh.visual.vertex_colors)[:,:3]/255. # glTF COLOR_0 is linear
    photo_linear=to_linear(rgba[:,:,:3]/255.)
    predicted_bake=np.zeros((h,w,3));coverage=np.zeros((h,w),bool)
    pixel_points=np.column_stack([photo_uv[:,0]*(w-1),(1-photo_uv[:,1])*(h-1)])
    # raster_samples works on square grids; clip final coordinates to the image.
    core_error=0
    for face in faces[selected]:
        samples=raster_samples(pixel_points[face],max(h,w))
        if samples is None:continue
        yy,xx,bary=samples;valid=(yy<h)&(xx<w);yy,xx,bary=yy[valid],xx[valid],bary[valid]
        if not len(xx):continue
        predicted_bake[yy,xx]=bary@predicted[face]
        coverage[yy,xx]=True
    if not coverage.any():raise ValueError('Empty photographic bake')
    alpha=feather_field(coverage,feather_pixels) if blend else coverage.astype(float)
    response={'accepted':False,'reason':'disabled'}
    if harmonize:
        from ai.bo1_aya.bo1_aya_prediction_color import estimate_response
        gain,response=estimate_response(predicted_bake,photo_linear,coverage&(alpha>=1-1e-8),predicted)
        predicted=predicted*gain
        predicted_bake=predicted_bake*gain
    baked=photo_linear*alpha[:,:,None]+predicted_bake*(1-alpha[:,:,None])
    encoded=np.uint8(np.rint(to_srgb(baked)*255))
    core=coverage&(alpha>=1-1e-8)
    if core.any():core_error=int(np.abs(encoded[core].astype(int)-rgba[core,:3].astype(int)).max())
    # A gutter derived from already mixed visible pixels, not the original photo,
    # prevents unblended photographic pixels leaking into boundary filtering.
    _,nearest=distance_transform_edt(~coverage,return_indices=True)
    encoded=encoded[nearest[0],nearest[1]]
    hidden_ids=np.flatnonzero(~selected)
    columns=max(1,int(np.ceil(np.sqrt(max(len(hidden_ids),1)))))
    rows=max(1,int(np.ceil(max(len(hidden_ids),1)/columns)))
    gutter=2;left_width=w+2*gutter;atlas_w=left_width+columns*tile_size
    atlas_h=max(h+2*gutter,rows*tile_size)
    atlas=np.zeros((atlas_h,atlas_w,3),np.uint8)
    atlas[:h+2*gutter,:left_width]=np.pad(encoded,((gutter,gutter),(gutter,gutter),(0,0)),mode='edge')
    new_uv=np.empty((len(faces),3,2))
    new_uv[selected,:,0]=(gutter+pixel_points[faces[selected],0]+.5)/atlas_w
    new_uv[selected,:,1]=1-(gutter+pixel_points[faces[selected],1]+.5)/atlas_h
    # Small independent nonperiodic triangles encode the predicted linear field.
    # Explicit gutters make adjacent atlas tiles unable to bleed into a face.
    xx,yy=np.meshgrid(np.arange(tile_size),np.arange(tile_size))
    a=(xx-1)/(tile_size-3);b=(yy-1)/(tile_size-3)
    bary=np.stack([1-a-b,a,b],axis=-1)
    for index,fi in enumerate(hidden_ids):
        col=left_width+(index%columns)*tile_size;row=(index//columns)*tile_size
        linear=np.clip(bary@predicted[faces[fi]],0,1)
        atlas[row:row+tile_size,col:col+tile_size]=np.uint8(np.rint(to_srgb(linear)*255))
        coords=np.array([[col+1,row+1],[col+tile_size-2,row+1],[col+1,row+tile_size-2]])+.5
        new_uv[fi]=np.column_stack([coords[:,0]/atlas_w,1-coords[:,1]/atlas_h])
    ids=faces.reshape(-1)
    result=trimesh.Trimesh(vertices=vertices[ids],faces=np.arange(len(ids)).reshape(-1,3),process=False)
    result.vertex_normals=np.asarray(mesh.vertex_normals)[ids].copy()
    result.visual=TextureVisuals(uv=new_uv.reshape(-1,2),material=PBRMaterial(
        baseColorTexture=Image.fromarray(atlas),baseColorFactor=[255]*4,
        metallicFactor=0.,roughnessFactor=.95,doubleSided=True))
    result.apply_transform(trimesh.transformations.rotation_matrix(-np.pi/2,[1,0,0]))
    # Mip levels would average unrelated small prediction tiles together.
    # Explicit bilinear/clamped sampling also forbids periodic texture wrapping.
    def sampler(tree):
        tree['samplers']=[{'magFilter':9729,'minFilter':9729,'wrapS':33071,'wrapT':33071}]
        for texture in tree.get('textures',[]):texture['sampler']=0
    output.parent.mkdir(parents=True,exist_ok=True)
    output.write_bytes(trimesh.exchange.gltf.export_glb(trimesh.Scene(result),tree_postprocessor=sampler))
    return {'texture_strategy':('visible_harmonized' if harmonize else 'visible_feathered') if blend else 'shared_material_control','front_axis':'+X raw TSR',
        'photo_faces':int(selected.sum()),'predicted_faces':int((~selected).sum()),
        'feather_pixels':feather_pixels,'geometry_modified':False,'faces':len(faces),
        'atlas_size':[atlas_w,atlas_h],'source_image_size':[w,h],
        'photo_core_pixels':int(core.sum()),'core_max_rgb_byte_error':core_error,
        'feather_covered_pixels':int((coverage&~core).sum()),
        'visibility_resolution':resolution,'rear_texture':('globally_response_corrected_V9_no_photo_details'
            if harmonize else 'V9_only_baked_no_photographic_repeat'),
        'material':'shared_diffuse_metallic0_roughness0.95','feather_domain':'visible_source_pixels_only',
        'sampler':'bilinear_clamped_no_mip_tile_bleeding','prediction_response':response}


def texture_harmonized_front(mesh,image_path,output_glb,**kwargs):
    return texture_feathered_front(mesh,image_path,output_glb,harmonize=True,**kwargs)
