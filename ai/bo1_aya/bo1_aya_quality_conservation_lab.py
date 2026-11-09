"""Offline copy-only segmentation and geometry experiments. No production writes."""
from pathlib import Path
import argparse
import hashlib
import json
import uuid
import numpy as np
from PIL import Image, ImageOps, ImageDraw
from scipy.ndimage import label, distance_transform_edt, binary_propagation

ROOT=Path(__file__).resolve().parent
OLD=ROOT/'outputs/bo1_aya_photo_comparison_7f38a46eac49'
NEW=ROOT/'outputs/bo1_aya_multicategory_a40f89df392a'


def fingerprint(path):
    h=hashlib.sha256()
    with Path(path).open('rb') as stream:
        for block in iter(lambda:stream.read(4*1024*1024),b''):h.update(block)
    return h.hexdigest()


def source_records():
    records={}
    for base in [OLD,NEW]:
        rows=json.loads((base/'bo1_aya_batch_results.json').read_text(encoding='utf-8'))
        for category,r in rows.items():
            records[category]={'photo':r['image'],'photo_sha256':r['image_sha256'],
                'base':str(base/category),'v9':r['outputs']['v9']['path'],
                'v9_sha256':r['outputs']['v9']['sha256']}
    return records


def component_stats(raw,filtered):
    a=np.asarray(raw)[:,:,3];b=np.asarray(filtered)[:,:,3]
    components,n=label(a>15,structure=np.ones((3,3)))
    counts=np.bincount(components.ravel())[1:]
    return {'raw_components_alpha_gt15':int(n),
        'component_areas_sorted':sorted(counts.tolist(),reverse=True),
        'raw_foreground_pixels_alpha_gt15':int((a>15).sum()),
        'largest_only_foreground_pixels_alpha_gt15':int((b>15).sum()),
        'discarded_pixels_alpha_gt15':int(((a>15)&(b==0)).sum()),
        'preserved_main_component_alpha_exact':bool(np.array_equal(a[b>0],b[b>0])),
        'candidate':'raw U2Net alpha, no component deletion; not a verified semantic mask'}


def thin_uniform_background_copy(source,raw):
    """Photo-evidenced thin additions connected to the existing object only.

    Uniform-background guard and pixel widths are exploratory settings, not
    calibrated semantic confidence. No drawing, dilation, or invented chain.
    Every original U2Net alpha value is preserved; disconnected contrast is ignored.
    """
    rgb=np.asarray(source.convert('RGB'),dtype=float)/255.
    rgba=np.array(raw.convert('RGBA'),copy=True)
    border=np.concatenate([rgb[0],rgb[-1],rgb[:,0],rgb[:,-1]])
    background=np.median(border,axis=0)
    noise=float(np.quantile(np.linalg.norm(border-background,axis=1),.9))
    stats={'border_noise_rgb_distance_p90':noise,'thresholds_calibrated':False}
    if noise>.03:
        return raw.copy(),{**stats,'accepted':False,'reason':'nonuniform_border','added_pixels':0}
    threshold=max(.035,3*noise)
    contrast=np.linalg.norm(rgb-background,axis=2)>threshold
    half_width=max(2.,min(rgb.shape[:2])*.008)
    thin=contrast&(distance_transform_edt(contrast)<=half_width)
    support=rgba[:,:,3]>15
    connected=binary_propagation(support,structure=np.ones((3,3)),mask=thin|support)
    added=connected&~support
    # Preserve even low original alpha, and source RGB rather than generated content.
    added &= rgba[:,:,3]==0
    rgba[added,:3]=np.asarray(source.convert('RGB'))[added]
    rgba[added,3]=255
    return Image.fromarray(rgba),{**stats,'accepted':bool(added.any()),
        'reason':'candidate_requires_visual_review' if added.any() else 'no_connected_thin_additions',
        'added_pixels':int(added.sum()),'contrast_threshold':threshold,
        'max_added_half_width_pixels':half_width,
        'existing_alpha_unchanged':True,'semantic_correctness_established':False}


def segmentation(out,background):
    import os
    os.environ['BO1_3D_REMBG_MODEL']=str(background)
    from rembg import remove
    from ai.bo1_aya.bo1_aya_3d_studio_service import BO1AyaTripoSRV5Service
    from ai.bo1_aya.bo1_aya_v9_service import largest_component_rgba
    service=BO1AyaTripoSRV5Service()
    session=service._local_background_session()
    records={};canvas=Image.new('RGB',(1200,7*260),'#dddddd')
    for index,(category,r) in enumerate(source_records().items()):
        path=Path(r['photo'])
        if fingerprint(path)!=r['photo_sha256']:raise ValueError('Photo changed: '+category)
        with Image.open(path) as im:source=ImageOps.exif_transpose(im).convert('RGBA')
        raw=remove(source,session=session)
        current=largest_component_rgba(raw)
        dest=out/category;dest.mkdir()
        raw.save(dest/'bo1_aya_raw_u2net.png')
        current.save(dest/'bo1_aya_largest_only.png')
        raw.save(dest/'bo1_aya_candidate_preserve_components.png')
        candidate,thin_stats=thin_uniform_background_copy(source,raw)
        candidate.save(dest/'bo1_aya_candidate_thin.png')
        stats=component_stats(raw,current)
        stats.update(photo=str(path),source_sha256=r['photo_sha256'],thin_complement=thin_stats)
        records[category]=stats
        for col,(name,image) in enumerate([('source',source),('largest',current),('all U2Net',raw),('thin candidate',candidate)]):
            card=Image.new('RGB',(300,230),'#777777');image=image.copy();image.thumbnail((290,220))
            card.paste(image,((300-image.width)//2,(230-image.height)//2),image)
            canvas.paste(card,(col*300,index*260+30))
            ImageDraw.Draw(canvas).text((col*300+5,index*260+5),category+' '+name,fill='black')
        (out/'bo1_aya_segmentation.json').write_text(json.dumps(records,indent=2),encoding='utf-8')
        print(category,stats['discarded_pixels_alpha_gt15'],'pixels deleted by component filter',flush=True)
    canvas.save(out/'bo1_aya_segmentation_comparison.png')
    service.close()


def protected_smooth(mesh,photo):
    """Existing bounded smoother, with all photographically visible vertices fixed.

    No changes to topology, vertex colors or captured front geometry. No assertion
    of true rear shape. Thin parts also retain the existing local edge cap.
    """
    import trimesh
    from ai.bo1_aya.bo1_aya_visible_uv import photographic_faces
    from ai.bo1_aya.bo1_aya_mesh_refinement import conservative_smooth_copy
    raw=mesh.copy(include_cache=True)
    raw.apply_transform(trimesh.transformations.rotation_matrix(np.pi/2,[1,0,0]))
    with Image.open(photo) as im:rgba=np.asarray(im.convert('RGBA'))
    visible,_=photographic_faces(raw,rgba,resolution=256)
    protected=np.unique(np.asarray(mesh.faces)[visible])
    try:
        candidate,stats=conservative_smooth_copy(mesh)
    except ValueError as exc:
        if 'orientation changed' not in str(exc):raise
        return mesh.copy(include_cache=True),{'status':'rejected_unchanged_copy',
            'reason':str(exc),'actual_max_displacement':0.,'accuracy_improvement_established':False}
    candidate.vertices[protected]=np.asarray(mesh.vertices)[protected]
    # Explicit reassignment invalidates cached normals after restoring protected points.
    candidate.vertices=np.array(candidate.vertices,copy=True)
    valid=np.asarray(mesh.area_faces)>1e-15
    dot=np.einsum('ij,ij->i',mesh.face_normals[valid],candidate.face_normals[valid])
    if (dot<=0).any():
        return mesh.copy(include_cache=True),{'status':'rejected_unchanged_copy',
            'reason':'Candidate orientation regression after front protection',
            'actual_max_displacement':0.,'accuracy_improvement_established':False}
    stats.update(status='candidate_pending_visual_review',protected_photographic_vertices=len(protected),
        front_vertex_max_displacement=float(np.max(np.linalg.norm(candidate.vertices[protected]-mesh.vertices[protected],axis=1))) if len(protected) else None,
        minimum_face_normal_dot=float(dot.min()),
        actual_max_displacement=float(np.linalg.norm(candidate.vertices-mesh.vertices,axis=1).max()),
        note='roughness_before/after inherited from first smoothing stage, not the final front-pinned composition')
    return candidate,stats


def geometry(out):
    import trimesh
    from ai.bo1_aya.bo1_aya_hybrid_comparison_render import geometries,render,uv_diagnostics
    from ai.bo1_aya.bo1_aya_geometry_diagnostic import shape_metrics,iou
    from ai.bo1_aya.bo1_aya_feathered_uv import texture_feathered_front
    report_path=out/'bo1_aya_geometry.json'
    records=json.loads(report_path.read_text(encoding='utf-8')) if report_path.is_file() else {}
    for category,r in source_records().items():
        if category in records:
            assert fingerprint(r['v9'])==records[category]['original_sha256']
            assert fingerprint(records[category]['candidate_glb'])==records[category]['candidate_sha256']
            print('Verified completed product, no overwrite:',category,flush=True)
            continue
        print('Copy/refine/render',category,flush=True)
        dest=out/category;dest.mkdir(exist_ok=True)
        if list(dest.iterdir()):raise FileExistsError('Incomplete artifacts kept; use a new output directory: '+str(dest))
        path=Path(r['v9']);assert fingerprint(path)==r['v9_sha256']
        original=geometries(path)[0]
        photo=Path(r['base'])/'segmented.png'
        candidate,smooth=protected_smooth(original,photo)
        candidate_path=dest/'bo1_aya_candidate_v9.glb';candidate.export(candidate_path)
        before_raw=original.copy(include_cache=True);after_raw=candidate.copy(include_cache=True)
        rotation=trimesh.transformations.rotation_matrix(np.pi/2,[1,0,0])
        before_raw.apply_transform(rotation);after_raw.apply_transform(rotation)
        texture_feathered_front(before_raw,photo,dest/'bo1_aya_before_uv.glb')
        texture_feathered_front(after_raw,photo,dest/'bo1_aya_after_uv.glb')
        groups={'before':[original],'after':[candidate],
            'before_uv':geometries(dest/'bo1_aya_before_uv.glb'),
            'after_uv':geometries(dest/'bo1_aya_after_uv.glb')}
        bounds=np.array([original.bounds[0],original.bounds[1]])
        sheets={kind:Image.new('RGB',(8*192,4*220),'white') for kind in ['geometry','color']}
        masks={};pixel_changes={}
        for row,(name,parts) in enumerate(groups.items()):
            masks[name]=[]
            for step in range(8):
                a=step*np.pi/4
                frames,mask=render(parts,'front',bounds,192,camera_direction=[np.cos(a),0,np.sin(a)],light_direction=[1,2,1])
                masks[name].append(mask)
                for kind in sheets:
                    image=frames[kind];image.save(dest/f'bo1_aya_{name}_{kind}_{step*45:03d}.png')
                    sheets[kind].paste(image,(step*192,row*220+28))
                    ImageDraw.Draw(sheets[kind]).text((step*192+4,row*220+6),name+' '+str(step*45)+' deg',fill='black')
        for kind,sheet in sheets.items():sheet.save(dest/f'bo1_aya_{kind}_comparison.png')
        before_stats=shape_metrics(original);after_stats=shape_metrics(candidate)
        ious=[iou(a,b) for a,b in zip(masks['before'],masks['after'])]
        for step in range(8):
            with Image.open(dest/f'bo1_aya_before_uv_color_{step*45:03d}.png') as a,Image.open(dest/f'bo1_aya_after_uv_color_{step*45:03d}.png') as b:
                pixel_changes[str(step*45)]=float(np.abs(np.asarray(a,dtype=float)-np.asarray(b,dtype=float)).mean())
        records[category]={'original_glb':str(path),'original_sha256':r['v9_sha256'],
            'candidate_glb':str(candidate_path),'candidate_sha256':fingerprint(candidate_path),
            'smoothing':smooth,'before':before_stats,'after':after_stats,
            'eight_angle_silhouette_iou_before_after_NOT_accuracy':ious,
            'eight_angle_uv_render_mae_byte_NOT_accuracy':pixel_changes,
            'uv':uv_diagnostics(groups['after_uv']),
            'deployed':False,'physical_geometry_accuracy_improvement_established':False}
        assert fingerprint(path)==r['v9_sha256']
        assert np.array_equal(original.faces,candidate.faces)
        assert np.array_equal(original.visual.vertex_colors,candidate.visual.vertex_colors)
        (out/'bo1_aya_geometry.json').write_text(json.dumps(records,indent=2),encoding='utf-8')
    page='<meta charset="utf-8"><title>BO1 conservative quality lab</title><style>body{font:16px system-ui;max-width:1600px;margin:auto;padding:24px}img{width:100%}</style><h1>Before / after — seven categories</h1><p>Same camera, bounds and light. Rows: before, candidate, before UV, candidate UV. No deployment, no 3D ground truth.</p>'
    for category in records:
        page+='<h2>'+category+'</h2>'
        status=records[category]['smoothing'].get('status','candidate_pending_visual_review')
        page+='<p>Status: '+status+' — not deployed. Rejected means unchanged geometry, not a correction.</p>'
        for kind in ['geometry','color']:page+='<p>'+kind+'</p><img src="'+category+'/bo1_aya_'+kind+'_comparison.png">'
        for name in ['candidate_v9','before_uv','after_uv']:page+='<p><a download href="'+category+'/bo1_aya_'+name+'.glb">'+name+' GLB</a></p>'
    (out/'bo1_aya_before_after.html').write_text(page,encoding='utf-8')


def main():
    parser=argparse.ArgumentParser()
    parser.add_argument('stage',choices=['segmentation','geometry'])
    parser.add_argument('--out',type=Path)
    parser.add_argument('--background',type=Path)
    parser.add_argument('--resume',action='store_true')
    args=parser.parse_args()
    out=args.out or ROOT/'outputs'/('bo1_aya_conservation_'+uuid.uuid4().hex[:12])
    out=out.resolve()
    if not out.is_relative_to((ROOT/'outputs').resolve()) or out==(ROOT/'outputs').resolve():raise ValueError('BO1 outputs subdirectory required')
    if args.resume and args.stage!='geometry':raise ValueError('Only completed geometry records can be resumed')
    if args.resume and not out.is_dir():raise ValueError('Resume directory missing')
    out.mkdir(exist_ok=args.resume)
    print('OUTPUT',out,flush=True)
    if args.stage=='segmentation':
        if not args.background or not args.background.is_file():raise ValueError('Existing U2Net path required')
        before=fingerprint(args.background);segmentation(out,args.background)
        assert fingerprint(args.background)==before
    else:geometry(out)
    print('COMPLETE',out,flush=True)


if __name__=='__main__':main()
