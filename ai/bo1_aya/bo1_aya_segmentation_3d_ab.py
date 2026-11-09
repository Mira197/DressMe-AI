"""Controlled mask-only A/B on existing TripoSR V9; no training/download/default change."""
import argparse
import gc
import hashlib
import json
import os
from pathlib import Path
import sys
import time
import uuid

ROOT=Path(__file__).resolve().parent
MASK_RUN=ROOT/'outputs/bo1_aya_windows_pilot_27597af8c9f1'


def sha(path):
    h=hashlib.sha256()
    with Path(path).open('rb') as f:
        for block in iter(lambda:f.read(4*1024*1024),b''):h.update(block)
    return h.hexdigest()


def paired_inputs(source,masks,ratio=.85,size=512):
    """Identical RGB, shared union bounding box, isotropic scale and padding.

    Only alpha differs. Per-mask auto-cropping is deliberately excluded as a
    confound; this is an experiment, not a change to production preprocessing.
    """
    import numpy as np
    from PIL import Image
    if any(m.size!=source.size for m in masks.values()):raise ValueError('Mask/source dimensions differ')
    union=np.logical_or.reduce([np.asarray(m.convert('L'))>15 for m in masks.values()])
    yy,xx=np.where(union)
    if not len(xx):raise ValueError('Empty union mask')
    box=(int(xx.min()),int(yy.min()),int(xx.max())+1,int(yy.max())+1)
    scale=size*ratio/max(box[2]-box[0],box[3]-box[1])
    dims=(max(1,round((box[2]-box[0])*scale)),max(1,round((box[3]-box[1])*scale)))
    offset=((size-dims[0])//2,(size-dims[1])//2)
    rgb=source.convert('RGB').crop(box).resize(dims,Image.Resampling.LANCZOS)
    result={}
    for name,mask in masks.items():
        alpha=mask.convert('L').crop(box).resize(dims,Image.Resampling.LANCZOS)
        canvas=Image.new('RGBA',(size,size),(0,0,0,0))
        # RGB resampled independently of alpha: no premultiplication/color confound.
        rgba=rgb.convert('RGBA');rgba.putalpha(alpha);canvas.paste(rgba,offset)
        result[name]=canvas
    assert np.array_equal(np.asarray(result['u2net'])[:,:,:3],np.asarray(result['birefnet'])[:,:,:3])
    return result,{'common_bbox_xyxy':box,'scale':scale,'offset_xy':offset,'ratio':ratio,'size':size,
                   'same_rgb_exact':True,'per_mask_recrop':False}


def infer(out,category):
    import numpy as np
    from PIL import Image,ImageOps
    manifest=json.loads((MASK_RUN/'bo1_aya_reference_assets/bo1_aya_reference_manifest.json').read_text())
    config=json.loads((MASK_RUN/'bo1_aya_config.json').read_text())
    item=next(i for i in manifest['items'] if i['category']==category)
    photo=Path(config['photo_root'])/item['photo_relative']
    if sha(photo)!=item['source_sha256']:raise ValueError('Original photo hash differs')
    with Image.open(photo) as image:source=ImageOps.exif_transpose(image).convert('RGB')
    masks={}
    for name in ['u2net','birefnet']:
        p=MASK_RUN/category/'masks'/f'bo1_aya_{name}_rgba.png'
        with Image.open(p) as image:masks[name]=image.convert('RGBA').getchannel('A')
    prepared,framing=paired_inputs(source,masks)
    dest=out/category;dest.mkdir(exist_ok=False)
    mask_hashes={n:sha(MASK_RUN/category/'masks'/f'bo1_aya_{n}_rgba.png') for n in masks}
    os.environ.update(BO1_V9_TEXTURE_STRATEGY='visible_feathered',HF_HUB_OFFLINE='1',TRANSFORMERS_OFFLINE='1',BO1_3D_DEVICE='cpu',BO1_3D_ALLOW_CPU='1')
    sys.path.insert(0,str(ROOT.parents[1]))
    import torch,trimesh
    from ai.bo1_aya.bo1_aya_v9_service import BO1AyaV9Service
    from ai.bo1_aya.bo1_aya_3d_studio_service import validate_glb
    from ai.bo1_aya.bo1_aya_feathered_uv import texture_feathered_front
    torch.set_num_threads(min(6,torch.get_num_threads()))
    paths=[ROOT/'bo1_aya_models/bo1_aya_triposr_v5_full_deploy/model/model.ckpt',
        ROOT/'bo1_aya_models/bo1_aya_v7_best.pt',
        ROOT/'bo1_aya_models/BO1_AYA_V9X_PIPELINE_RECOVERY/checkpoints/V9G/bo1_aya_v9g_best.pt']
    historical=json.loads((ROOT/'outputs/bo1_aya_multicategory_a40f89df392a/necklace/report.json').read_text())['checkpoint_sha256_before']
    hashes={}
    for path in paths:
        if not path.is_file():raise FileNotFoundError('Existing local checkpoint required: '+str(path))
        digest=sha(path)
        expected=next(value for name,value in historical.items() if name.replace('\\','/').endswith('/'+path.name))
        if digest!=expected:raise ValueError('Local weights differ from previous comparison: '+path.name)
        hashes[str(path)]=digest
        print('Identical local checkpoint verified',path.name,flush=True)
    from bo1_aya_colab_pilot_worker import measure
    service=BO1AyaV9Service()
    status=service.status()
    if not status.available:raise RuntimeError('Existing local V9 service unavailable: '+repr(status.missing))
    records={'category':category,'source_photo':str(photo),'source_sha256':item['source_sha256'],
        'framing':framing,'mask_sha256':mask_hashes,'engine':'V9: frozen base + V7 + V9-G',
        'parameters':{'device':'cpu','seed':42,'resolution':128,'density_threshold':10.,'background_rgb':.5},
        'checkpoint_sha256_before':hashes,'variants':{},'training':False,'promoted':False}
    try:
        with measure() as load:model=service._load_model('cpu')
        model.eval();records['load_metrics']=load
        records['depth_factor']=service.depth_factor
        records['conditioning_size']=model.cfg.cond_image_size
        rotation=trimesh.transformations.rotation_matrix(-np.pi/2,[1,0,0])
        for name,rgba in prepared.items():
            directory=dest/name;directory.mkdir()
            segmented=directory/'bo1_aya_common_rgba.png';rgba.save(segmented)
            a=np.asarray(rgba,dtype=np.float32)/255.
            rgb=a[:,:,:3]*a[:,:,3:]+.5*(1-a[:,:,3:])
            processed=Image.fromarray(np.uint8(np.clip(rgb*255,0,255)))
            processed.save(directory/'bo1_aya_conditioning.png')
            print('REAL INFERENCE',category,name,flush=True)
            torch.manual_seed(42);np.random.seed(42)
            with measure() as stats:
                with torch.inference_mode():
                    codes=model(processed,device='cpu')
                    raw=model.extract_mesh(codes,has_vertex_color=True,resolution=128,threshold=10.)[0]
                if not len(raw.faces) or not np.isfinite(raw.vertices).all():raise ValueError('Invalid inferred mesh')
                vertices=np.asarray(raw.vertices).copy();cx=(vertices[:,0].min()+vertices[:,0].max())/2
                vertices[:,0]=cx+service.depth_factor*(vertices[:,0]-cx);raw.vertices=vertices
                raw.export(directory/'bo1_aya_raw_v9.glb')
                upright=raw.copy(include_cache=True);upright.apply_transform(rotation)
                glb=directory/'bo1_aya_v9.glb';upright.export(glb)
                texture=directory/'bo1_aya_v9_visible.glb'
                texture_stats=texture_feathered_front(raw,segmented,texture)
                validate_glb(glb);validate_glb(texture)
            records['variants'][name]={'glb':str(glb),'sha256':sha(glb),'texture_glb':str(texture),
                'texture_sha256':sha(texture),'rgba_sha256':sha(segmented),'metrics':stats,'texture_metrics':texture_stats,
                'faces':len(raw.faces),'vertices':len(raw.vertices),'status':'generated_pending_visual_review'}
            (dest/'bo1_aya_results.json').write_text(json.dumps(records,indent=2),encoding='utf-8')
            del raw,upright,codes;gc.collect()
    finally:service.close();gc.collect()
    records['checkpoint_sha256_after']={path:sha(path) for path in hashes}
    assert records['checkpoint_sha256_after']==hashes
    assert all(sha(MASK_RUN/category/'masks'/f'bo1_aya_{name}_rgba.png')==value for name,value in mask_hashes.items())
    (dest/'bo1_aya_results.json').write_text(json.dumps(records,indent=2),encoding='utf-8')
    print('INFERENCE_COMPLETE',dest,flush=True)


def render_run(out):
    import numpy as np
    from PIL import Image,ImageDraw
    sys.path.insert(0,str(ROOT.parents[1]))
    from ai.bo1_aya.bo1_aya_hybrid_comparison_render import geometries,render
    from ai.bo1_aya.bo1_aya_geometry_diagnostic import shape_metrics
    all_metrics={}
    page='<meta charset="utf-8"><title>BO1 mask-only V9 A/B</title><style>body{font:16px system-ui;max-width:1700px;margin:auto;padding:20px}img{width:100%}pre{white-space:pre-wrap}</style><h1>Same photo / same V9 / alpha-only A/B</h1><p>Shared RGB, union framing, camera and light. Rows U2Net, BiRefNet, U2Net UV, BiRefNet UV. Eight azimuths. No default change, no training.</p>'
    for result_path in out.glob('*/bo1_aya_results.json'):
        category=result_path.parent.name;records=json.loads(result_path.read_text());dest=result_path.parent
        groups={}
        for name,row in records['variants'].items():
            if sha(row['glb'])!=row['sha256'] or sha(row['texture_glb'])!=row['texture_sha256']:raise ValueError('Generated GLB changed')
            groups[name]=geometries(row['glb'])
        for name,row in records['variants'].items():groups[name+'_uv']=geometries(row['texture_glb'])
        bounds=np.array([np.min([m.bounds[0] for parts in groups.values() for m in parts],axis=0),np.max([m.bounds[1] for parts in groups.values() for m in parts],axis=0)])
        size=256;sheets={kind:Image.new('RGB',(size*8,284*len(groups)),'white') for kind in ['geometry','color']}
        metrics={}
        for index,(name,parts) in enumerate(groups.items()):
            print('Render',category,name,flush=True)
            if not name.endswith('_uv'):metrics[name]=shape_metrics(parts[0])
            for step in range(8):
                angle=np.pi*step/4
                frames,_=render(parts,'front',bounds,size,camera_direction=[np.cos(angle),0,np.sin(angle)],light_direction=[1,2,1])
                for kind,sheet in sheets.items():
                    frames[kind].save(dest/f'bo1_aya_{name}_{kind}_{step*45:03d}.png')
                    sheet.paste(frames[kind],(step*size,index*284+28))
                    ImageDraw.Draw(sheet).text((step*size+4,index*284+6),name+' '+str(step*45)+' deg',fill='black')
        for kind,sheet in sheets.items():sheet.save(dest/f'bo1_aya_{kind}_comparison.png')
        page+='<h2>'+category+'</h2>'
        for kind in sheets:page+='<p>'+kind+'</p><img src="'+category+'/bo1_aya_'+kind+'_comparison.png">'
        for name in records['variants']:
            for file in ['bo1_aya_v9.glb','bo1_aya_v9_visible.glb']:page+='<p><a download href="'+category+'/'+name+'/'+file+'">'+name+' '+file+'</a></p>'
        all_metrics[category]=metrics
    (out/'bo1_aya_metrics.json').write_text(json.dumps(all_metrics,indent=2),encoding='utf-8')
    (out/'bo1_aya_comparison.html').write_text(page,encoding='utf-8')
    print('RENDER_COMPLETE',out,flush=True)


if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('stage',choices=['infer','render']);p.add_argument('--out',type=Path)
    p.add_argument('--category',choices=['necklace','dress','glasses','bag'],default='necklace');args=p.parse_args()
    out=(args.out or ROOT/'outputs'/('bo1_aya_mask_3d_ab_'+uuid.uuid4().hex[:12])).resolve()
    if not out.is_relative_to((ROOT/'outputs').resolve()) or out==(ROOT/'outputs').resolve():raise ValueError('BO1 output subdirectory required')
    out.mkdir(exist_ok=True)
    print('AB_ROOT',out,flush=True)
    if args.stage=='infer':infer(out,args.category)
    else:render_run(out)
