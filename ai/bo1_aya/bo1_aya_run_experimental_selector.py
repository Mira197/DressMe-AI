"""Replay the saved real diagnostic; no inference or production selection writes.

Photometry uses a common, visible photo-space region, not shaded screenshots.
It remains a bounding-box registration proxy, not calibrated camera accuracy.
"""
from pathlib import Path
import hashlib
import html
import json
import uuid
import numpy as np
import trimesh
from PIL import Image
from scipy.ndimage import binary_erosion, gaussian_filter
from ai.bo1_aya.bo1_aya_hybrid_comparison_render import geometries
from ai.bo1_aya.bo1_aya_visible_uv import photographic_faces, raster_samples
from ai.bo1_aya.bo1_aya_feathered_uv import to_linear
from ai.bo1_aya.bo1_aya_experimental_selector import CandidateEvidence, select


def appearance_proxies(paths, photo):
    with Image.open(photo) as im:
        im=im.convert('RGBA');im.thumbnail((384,384));rgba=np.asarray(im)
    h,w=rgba.shape[:2];fields={};covers={}
    for name,path in paths.items():
        mesh=geometries(path)[0].copy(include_cache=True)
        mesh.apply_transform(trimesh.transformations.rotation_matrix(np.pi/2,[1,0,0]))
        selected,uv=photographic_faces(mesh,rgba,resolution=256)
        colors=np.asarray(mesh.visual.vertex_colors)[:,:3]/255.
        points=np.column_stack([uv[:,0]*(w-1),(1-uv[:,1])*(h-1)])
        field=np.zeros((h,w,3));cover=np.zeros((h,w),bool)
        for face in np.asarray(mesh.faces)[selected]:
            samples=raster_samples(points[face],max(h,w))
            if samples is None:continue
            yy,xx,bary=samples;valid=(yy<h)&(xx<w)
            yy,xx,bary=yy[valid],xx[valid],bary[valid]
            field[yy,xx]=bary@colors[face];cover[yy,xx]=True
        fields[name]=field;covers[name]=cover
    common=np.logical_and.reduce(list(covers.values()))&(rgba[:,:,3]>127)
    interior=binary_erosion(common,iterations=3)
    photo_linear=to_linear(rgba[:,:,:3]/255.)
    weights=np.array([.2126,.7152,.0722]);reference=photo_linear@weights
    reference=reference-gaussian_filter(reference,1)
    results={}
    for name,field in fields.items():
        detail=field@weights;detail=detail-gaussian_filter(detail,1)
        a,b=reference[interior],detail[interior]
        correlation=float(np.corrcoef(a,b)[0,1]) if len(a)>1 and a.std()>1e-12 and b.std()>1e-12 else None
        results[name]={'photo_mae':float(np.abs(field[common]-photo_linear[common]).mean()) if common.any() else None,
            'detail_correlation':correlation}
    return results,int(common.sum()),int(interior.sum())


def build(root,diagnostic=None,base=None):
    diagnostic=diagnostic or root/'outputs/bo1_aya_geometry_diagnostic_d66aff0f9b2b'
    base=base or root/'outputs/bo1_aya_photo_comparison_7f38a46eac49'
    diagnostic=diagnostic.resolve()
    base=base.resolve()
    metrics=json.loads((diagnostic/'bo1_aya_metrics.json').read_text(encoding='utf-8'))
    results={}
    for category,record in metrics.items():
        photo=base/category/'segmented.png'
        source=hashlib.sha256(photo.read_bytes()).hexdigest()
        appearances,coverage,interior=appearance_proxies(
            {name:Path(m['source_glb']) for name,m in record['models'].items()},photo)
        candidates=[]
        for name,m in record['models'].items():
            path=Path(m['source_glb'])
            if hashlib.sha256(path.read_bytes()).hexdigest()!=m['sha256']:
                raise ValueError('Diagnostic GLB changed: '+name)
            bands=m['normalized_front_height_quartile_iou_top_to_bottom']
            geometry=dict(zip(['top_iou','upper_mid_iou','lower_mid_iou','bottom_iou'],bands))
            geometry.update(silhouette_iou=m['normalized_front_silhouette_iou_to_source_mask'],
                aspect_error=abs(m['width_over_height']-record['photo_mask_width_over_height']))
            candidates.append(CandidateEvidence(name,source,geometry,
                appearances[name],descriptors={
                    'source_glb':str(path),'glb_sha256':m['sha256'],
                    'depth_over_height':m['depth_over_height'],
                    'roughness_NOT_accuracy':m['mean_edge_angle_radians_NOT_accuracy'],
                    'components_NOT_defects':m['components'],
                    'appearance_scope_limitation':'Raw predicted colour, approximate bbox registration; no matched final UV composition for every engine',
                    'common_photo_pixels':coverage,'common_detail_pixels':interior,
                    'multi_angle_evidence':str(diagnostic/category/'bo1_aya_geometry_comparison.png')}))
        results[category]=select(candidates,category)
    return results,diagnostic


def main():
    import argparse
    parser=argparse.ArgumentParser()
    parser.add_argument('--diagnostic',type=Path)
    parser.add_argument('--base',type=Path)
    args=parser.parse_args()
    root=Path(__file__).resolve().parent
    results,diagnostic=build(root,args.diagnostic,args.base)
    out=root/'outputs'/('bo1_aya_selector_experiment_'+uuid.uuid4().hex[:12]);out.mkdir()
    (out/'bo1_aya_decisions.json').write_text(json.dumps(results,indent=2),encoding='utf-8')
    page='<meta charset="utf-8"><title>BO1 experimental selector</title><style>body{font:16px system-ui;max-width:1500px;margin:auto;padding:24px}img{width:100%}pre{white-space:pre-wrap}</style><h1>Experimental selector — no production changes</h1><p>Rows V5 / V9 / V11. Eight azimuths, identical camera bounds and lighting. Grey geometry and predicted appearance are separate. No backside ground truth.</p>'
    for category,result in results.items():
        page+='<h2>'+category+'</h2><pre>'+html.escape(json.dumps({k:result[k] for k in ['geometry','appearance','final']},indent=2))+'</pre>'
        for kind in ['geometry','color']:
            page+='<p>'+kind+'</p><img src="'+(diagnostic/category/f'bo1_aya_{kind}_comparison.png').as_uri()+'">'
    (out/'bo1_aya_decisions.html').write_text(page,encoding='utf-8')
    print(out)
    for category,r in results.items():print(category,r['geometry']['candidate_id'],r['final']['status'])


if __name__=='__main__':main()
