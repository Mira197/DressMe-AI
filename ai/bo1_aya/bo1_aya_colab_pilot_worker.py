"""Independent Colab worker; imports model libraries only in selected stages.

Never imported by BO1 services. No training or automatic engine fallback.
"""
import argparse
from contextlib import contextmanager
import hashlib
import importlib.metadata
import json
import os
from pathlib import Path
import shutil
import sys
import threading
import time
import traceback


def digest(path):
    h=hashlib.sha256()
    with Path(path).open('rb') as f:
        for chunk in iter(lambda:f.read(4*1024*1024),b''):h.update(chunk)
    return h.hexdigest()


def write_json(path,value):
    path=Path(path);path.parent.mkdir(parents=True,exist_ok=True)
    tmp=path.with_suffix(path.suffix+'.tmp')
    tmp.write_text(json.dumps(value,indent=2,ensure_ascii=False),encoding='utf-8')
    tmp.replace(path)


def clean_error(exc):
    result=type(exc).__name__+': '+str(exc)
    token=os.environ.get('HF_TOKEN')
    return result.replace(token,'[REDACTED]') if token else result


@contextmanager
def measure():
    import psutil
    import torch
    process=psutil.Process();stop=threading.Event()
    stats={'rss_peak_bytes':process.memory_info().rss,'host_available_min_bytes':psutil.virtual_memory().available}
    def sample():
        while not stop.wait(.1):
            stats['rss_peak_bytes']=max(stats['rss_peak_bytes'],process.memory_info().rss)
            stats['host_available_min_bytes']=min(stats['host_available_min_bytes'],psutil.virtual_memory().available)
    thread=threading.Thread(target=sample,daemon=True);thread.start()
    gpu=torch.cuda.is_available()
    if gpu:torch.cuda.synchronize();torch.cuda.reset_peak_memory_stats()
    start=time.perf_counter()
    try:yield stats
    finally:
        if gpu:
            torch.cuda.synchronize()
            stats.update(cuda_allocated_peak_bytes=torch.cuda.max_memory_allocated(),
                cuda_reserved_peak_bytes=torch.cuda.max_memory_reserved())
        stop.set();thread.join()
        stats['rss_peak_bytes']=max(stats['rss_peak_bytes'],process.memory_info().rss)
        stats['seconds']=time.perf_counter()-start
        stats['measurement_scope']='Current process RSS sampled at 100 ms; CUDA allocator peaks, not total GPU usage'


def common_rgba(image,ratio=.85,size=512):
    """Isotropic crop/padding shared by engines; no alpha component deletion."""
    import numpy as np
    from PIL import Image
    image=image.convert('RGBA');alpha=np.asarray(image)[:,:,3]
    y,x=np.where(alpha>15)
    if not len(x):raise ValueError('Empty mask: no reconstruction allowed')
    box=(int(x.min()),int(y.min()),int(x.max())+1,int(y.max())+1)
    cropped=image.crop(box)
    scale=size*ratio/max(cropped.size)
    dims=tuple(max(1,round(n*scale)) for n in cropped.size)
    resized=cropped.resize(dims,Image.Resampling.LANCZOS)
    result=Image.new('RGBA',(size,size),(0,0,0,0))
    offset=((size-dims[0])//2,(size-dims[1])//2)
    result.paste(resized,offset) # Do not apply alpha twice.
    return result,{'crop_xyxy':box,'scale':scale,'offset_xy':offset,'ratio':ratio,'size':size}


def source_photo(config,item):
    from PIL import Image,ImageOps
    path=Path(config['photo_root'])/item['photo_relative']
    if not path.is_file():raise FileNotFoundError('Reference photo absent: '+str(path))
    if digest(path)!=item['source_sha256']:raise ValueError('Reference photo SHA-256 mismatch: '+item['category'])
    with Image.open(path) as im:return ImageOps.exif_transpose(im).convert('RGBA')


def snapshot(config,repo):
    from huggingface_hub import HfApi,snapshot_download
    # Record resolved immutable revision before running remotely supplied model code.
    revision=config['model_revisions'].get(repo) or HfApi().model_info(repo).sha
    path=snapshot_download(repo,revision=revision,cache_dir=config['cache_root'],token=os.environ.get('HF_TOKEN'))
    return path,revision


def versions():
    import torch
    names=['torch','torchvision','transformers','diffusers','huggingface-hub','numpy','trimesh','rembg','onnxruntime','timm']
    result={'python':sys.version,'cuda_runtime':torch.version.cuda,
        'gpu':torch.cuda.get_device_name(0) if torch.cuda.is_available() else None}
    for name in names:
        try:result[name]=importlib.metadata.version(name)
        except importlib.metadata.PackageNotFoundError:pass
    return result


def sync(config,category=None):
    src=Path(config['run_root']);dst=Path(config['drive_run'])
    if src.resolve()==dst.resolve():return # Local-only run; no cloud backup or self-copy.
    if category:src=src/category;dst=dst/category
    dst.mkdir(parents=True,exist_ok=True)
    shutil.copytree(src,dst,dirs_exist_ok=True)


def masks(config,manifest):
    import numpy as np
    import torch
    from PIL import Image
    import torchvision.transforms as T
    from rembg import new_session,remove
    from transformers import AutoModelForImageSegmentation
    if (Path(config['run_root'])/'bo1_aya_preparation.json').exists():
        raise ValueError('Prepared inputs already frozen. Use a new RUN_ID for new segmentation.')
    background=Path(config['u2net_path'])
    if not background.is_file():raise FileNotFoundError('Existing BO1 U2Net missing; no implicit download')
    original_digest=digest(background)
    os.environ['U2NET_HOME']=str(background.parent)
    cached_root=Path(config['u2net_reference_root']) if config.get('u2net_reference_root') else None
    if cached_root:
        if original_digest!=config['u2net_reference_model_sha256']:raise ValueError('Cached U2Net model provenance differs')
        cached_meta=json.loads((cached_root/'bo1_aya_segmentation.json').read_text())
        u2net=None
    else:u2net=new_session('u2net_custom',model_path=str(background),providers=['CPUExecutionProvider'])
    path,revision=snapshot(config,'ZhengPeng7/BiRefNet')
    device=config.get('segmentation_device','cuda')
    resolution=int(config.get('segmentation_resolution',1024))
    if device not in ['cpu','cuda'] or resolution not in [512,1024]:raise ValueError('Unsupported explicit segmentation configuration')
    torch.set_num_threads(int(config.get('cpu_threads',4)))
    with measure() as load_stats:
        model=AutoModelForImageSegmentation.from_pretrained(path,trust_remote_code=True,local_files_only=True).eval().to(device)
    transform=T.Compose([T.Resize((resolution,resolution)),T.ToTensor(),T.Normalize([.485,.456,.406],[.229,.224,.225])])
    root=Path(config['run_root'])
    write_json(root/'bo1_aya_masks_environment.json',{'versions':versions(),'model_revision':revision,'u2net_sha256':original_digest,'load_metrics':load_stats,'device':device,'resolution':resolution,'comparable_to_1024_protocol':resolution==1024})
    for item in manifest['items']:
        category=item['category'];dest=root/category/'masks';dest.mkdir(parents=True,exist_ok=True)
        for engine in ['u2net','birefnet']:
            result={'engine':engine,'category':category,'source_sha256':item['source_sha256'],'status':'error'}
            try:
                source=source_photo(config,item)
                with measure() as stats:
                    if engine=='u2net':
                        if cached_root:
                            if cached_meta[category]['source_sha256']!=item['source_sha256']:raise ValueError('Cached mask photograph differs')
                            with Image.open(cached_root/category/'bo1_aya_raw_u2net.png') as stored:image=stored.convert('RGBA')
                            if image.size!=source.size:raise ValueError('Cached mask dimensions differ')
                        else:image=remove(source,session=u2net)
                    else:
                        tensor=transform(source.convert('RGB')).unsqueeze(0).to(device)
                        with torch.inference_mode():prediction=model(tensor)[-1].sigmoid()[0,0].float().cpu().numpy()
                        alpha=Image.fromarray(np.uint8(np.clip(prediction*255,0,255))).resize(source.size,Image.Resampling.BILINEAR)
                        image=source.copy();image.putalpha(alpha)
                        del tensor,prediction
                    image.save(dest/f'bo1_aya_{engine}_rgba.png')
                    image.getchannel('A').save(dest/f'bo1_aya_{engine}_alpha.png')
                result.update(status='mask_pending_human_review',metrics=stats,
                    foreground_pixels_alpha_gt15=int((np.asarray(image)[:,:,3]>15).sum()),
                    alpha_is_probability=False,small_components_removed=False,
                    device='cpu' if engine=='u2net' else device,resolution=320 if engine=='u2net' else resolution,
                    inference_performed=engine!='u2net' or cached_root is None,
                    reused_verified_u2net_reference=bool(engine=='u2net' and cached_root),
                    u2net_cuda_metrics_note='BiRefNet resident; CUDA usage not attributable to U2Net' if engine=='u2net' else None)
            except Exception as exc:result.update(error=clean_error(exc))
            write_json(dest/f'bo1_aya_{engine}_result.json',result)
            sync(config,category)
        print(category,'masks saved; human inspection required',flush=True)
    assert digest(background)==original_digest
    sync(config)


def prepare(config,manifest):
    from PIL import Image
    root=Path(config['run_root']);records={}
    frozen=root/'bo1_aya_preparation.json'
    if frozen.exists():
        previous=json.loads(frozen.read_text())
        for category,row in previous.items():
            if row['mask']!=config['mask_choices'][category]:raise ValueError('Mask changed: new RUN_ID required')
            if digest(root/category/'input/bo1_aya_common_rgba.png')!=row['input_sha256']:raise ValueError('Prepared input changed')
        return
    frozen=root/'bo1_aya_preparation.json'
    if frozen.exists():
        previous=json.loads(frozen.read_text())
        for category,row in previous.items():
            if row['mask']!=config['mask_choices'][category]:raise ValueError('Mask changed: new RUN_ID required')
            if digest(root/category/'input/bo1_aya_common_rgba.png')!=row['input_sha256']:raise ValueError('Prepared input changed')
        return
    for item in manifest['items']:
        category=item['category'];choice=config['mask_choices'][category]
        if choice not in ['u2net','birefnet']:raise ValueError('Explicit mask choice required')
        dest=root/category/'input';dest.mkdir(parents=True,exist_ok=True)
        with Image.open(root/category/'masks'/f'bo1_aya_{choice}_rgba.png') as im:
            prepared,transform=common_rgba(im)
        target=dest/'bo1_aya_common_rgba.png';prepared.save(target)
        records[category]={'mask':choice,'input_sha256':digest(target),'source_sha256':item['source_sha256'],
            'transform':transform,'human_mask_reviewed':config['masks_reviewed'],
            'baseline_mask_changed':choice!='u2net'}
    write_json(root/'bo1_aya_preparation.json',records);sync(config)


def export_check(mesh,path):
    import numpy as np
    import trimesh
    mesh.export(path,include_normals=True)
    scene=trimesh.load(path,force='scene',process=False)
    parts=list(scene.geometry.values())
    if not parts or not sum(len(m.faces) for m in parts):raise ValueError('No mesh faces in exported GLB')
    if any(not np.isfinite(m.vertices).all() for m in parts):raise ValueError('Nonfinite mesh')
    textures=[]
    for i,m in enumerate(parts):
        mat=getattr(m.visual,'material',None)
        for field in ['baseColorTexture','normalTexture','metallicRoughnessTexture']:
            image=getattr(mat,field,None)
            if image is not None:
                target=path.parent/f'bo1_aya_{i}_{field}.png';image.save(target);textures.append(target.name)
    return {'path':str(path),'sha256':digest(path),'bytes':path.stat().st_size,
        'vertices':sum(len(m.vertices) for m in parts),'faces':sum(len(m.faces) for m in parts),
        'visual_kinds':[m.visual.kind for m in parts],'textures':textures}


def reconstruct(config,manifest,engine):
    import numpy as np
    import torch
    import trimesh
    from PIL import Image
    root=Path(config['run_root'])
    assert config['masks_reviewed'],'Inspect and approve mask choices first'
    prep=json.loads((root/'bo1_aya_preparation.json').read_text())
    repository='VAST-AI/TripoSG' if engine=='triposg' else 'stabilityai/stable-fast-3d'
    path,revision=snapshot(config,repository)
    sys.path.insert(0,config['repos'][engine])
    with measure() as load_stats:
        if engine=='triposg':
            from triposg.pipelines.pipeline_triposg import TripoSGPipeline
            model=TripoSGPipeline.from_pretrained(path).to('cuda',torch.float16)
        else:
            from sf3d.system import SF3D
            model=SF3D.from_pretrained(path,config_name='config.yaml',weight_name='model.safetensors').to('cuda').eval()
    write_json(root/f'bo1_aya_{engine}_environment.json',{'versions':versions(),'revision':revision,'load_metrics':load_stats,
        'source_commit':config['source_commits'][engine]})
    for item in manifest['items']:
        category=item['category'];dest=root/category/engine;dest.mkdir(parents=True,exist_ok=True)
        result_path=dest/'bo1_aya_result.json';image_path=root/category/'input/bo1_aya_common_rgba.png'
        signature={'input_sha256':digest(image_path),'model_revision':revision,'source_commit':config['source_commits'][engine],
            'seed':config['seed'],'texture_resolution':config['texture_resolution'],'steps':50}
        if result_path.exists():
            previous=json.loads(result_path.read_text())
            if previous.get('signature')!=signature:raise ValueError('Existing job has different inputs; create a new RUN_ID')
            if previous.get('status')=='generated_pending_visual_review':
                if digest(dest/'bo1_aya_model.glb')!=previous['artifact']['sha256']:raise ValueError('Saved GLB changed')
                print('Verified completed job; no overwrite:',category,engine,flush=True);continue
            raise RuntimeError('Failed job preserved. Use a new RUN_ID or explicitly inspect its error; no silent retry.')
        result={'category':category,'engine':engine,'status':'error','signature':signature,
            'preparation':prep[category],'texture_available':engine=='sf3d','training_performed':False}
        try:
            with Image.open(image_path) as im:image=im.convert('RGBA')
            with measure() as stats:
                with torch.inference_mode():
                    if engine=='triposg':
                        # Direct geometry API: no BRIA, extra background model or duplicated segmentation.
                        a=np.asarray(image,dtype=np.float32)/255.
                        rgb=a[:,:,:3]*a[:,:,3:]+1-a[:,:,3:]
                        image_rgb=Image.fromarray(np.uint8(np.clip(rgb*255,0,255)))
                        output=model(image=image_rgb,generator=torch.Generator(device='cuda').manual_seed(config['seed']),
                            num_inference_steps=50,guidance_scale=7.0).samples[0]
                        mesh=trimesh.Trimesh(output[0],output[1],process=False)
                        result['native_background']='white as upstream TripoSG example; SF3D uses native configured background'
                    else:
                        torch.manual_seed(config['seed'])
                        # No autocast BF16: unsupported on T4. FP32 native model, no guessed mixed-precision substitution.
                        mesh,_=model.run_image(image,bake_resolution=config['texture_resolution'],remesh='none',vertex_count=-1)
                    artifact=export_check(mesh,dest/'bo1_aya_model.glb')
                result.update(status='generated_pending_visual_review',metrics=stats,artifact=artifact)
        except Exception as exc:
            result.update(error=clean_error(exc))
            torch.cuda.empty_cache()
        write_json(result_path,result);sync(config,category)
        print(category,engine,result['status'],flush=True)
    sync(config)


def main():
    parser=argparse.ArgumentParser()
    parser.add_argument('stage',choices=['masks','prepare','triposg','sf3d'])
    parser.add_argument('config',type=Path)
    args=parser.parse_args();config=json.loads(args.config.read_text())
    manifest=json.loads(Path(config['manifest']).read_text())
    if args.stage=='prepare':prepare(config,manifest);return
    if not config.get('licenses_accepted'):raise RuntimeError('Licence acknowledgement required before model loading/download')
    import torch
    explicit_cpu_masks=args.stage=='masks' and config.get('segmentation_device')=='cpu'
    if not explicit_cpu_masks and not torch.cuda.is_available():raise RuntimeError('CUDA GPU required; no CPU or mock fallback')
    if args.stage in ['triposg','sf3d']:
        required_gib=8 if args.stage=='triposg' else 6
        total=torch.cuda.get_device_properties(0).total_memory/1024**3
        if total<required_gib:raise RuntimeError(f'{args.stage}: GPU VRAM {total:.1f} GiB below {required_gib} GiB; not loaded')
    if args.stage=='masks':masks(config,manifest)
    else:reconstruct(config,manifest,args.stage)


if __name__=='__main__':main()
