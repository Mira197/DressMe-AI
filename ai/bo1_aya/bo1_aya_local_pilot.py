"""Windows-local pilot coordinator. No Colab, server or existing-venv mutation."""
import argparse
import csv
import hashlib
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import time
import uuid
import zipfile

ROOT=Path(__file__).resolve().parent
OUTPUTS=ROOT/'outputs'
ENV=OUTPUTS/'bo1_aya_local_pilot_envs/bo1_aya_birefnet_cpu'
PYTHON=ENV/'Scripts/python.exe'
REFERENCE=OUTPUTS/'bo1_aya_colab_pilot_assets/bo1_aya_pilot_reference_assets.zip'


def sha(path):
    h=hashlib.sha256()
    with Path(path).open('rb') as f:
        for b in iter(lambda:f.read(4*1024*1024),b''):h.update(b)
    return h.hexdigest()


def eligibility(vram_mib,available_ram_gib):
    return {'birefnet':{'device':'cpu','resolution':512,'eligible':available_ram_gib>=3.5,
        'reason':'BiRefNet-only CPU 512 px test, cached U2Net, no resident ONNX model; not 1024 px validation'},
        'triposg':{'eligible':vram_mib>=8192,'reason':'Official CUDA minimum about 8 GiB VRAM; no CPU substitution'},
        'sf3d':{'eligible':vram_mib>=6144,'reason':'Official default about 6 GiB VRAM; Windows native extensions also require compatibility validation'}}


def audit():
    import psutil
    devices=[];error=None
    try:
        result=subprocess.run(['nvidia-smi','--query-gpu=name,memory.total,memory.free,driver_version','--format=csv,noheader,nounits'],capture_output=True,text=True,check=True)
        for line in result.stdout.splitlines():
            name,total,free,driver=next(csv.reader([line],skipinitialspace=True))
            devices.append({'name':name,'vram_mib':int(total),'free_vram_mib':int(free),'driver':driver})
    except (OSError,subprocess.CalledProcessError,ValueError) as exc:error=type(exc).__name__+': '+str(exc)
    ram=psutil.virtual_memory()
    return {'gpus':devices,'gpu_query_error':error,'ram_total_gib':ram.total/2**30,
        'ram_available_gib':ram.available/2**30,'disk_free_bytes':shutil.disk_usage(ROOT).free,
        'nvcc':shutil.which('nvcc'),'orchestrator_python':sys.version,
        'isolated_python':str(PYTHON),'isolated_python_present':PYTHON.is_file(),
        'driver_cuda_version_is_not_installed_toolkit':True,
        'models':eligibility(max([d['vram_mib'] for d in devices],default=0),ram.available/2**30)}


def owned_tree_rss(process):
    """Windows venv launchers can spawn the real interpreter as a child."""
    import psutil
    descendants=process.children(recursive=True)
    total=process.memory_info().rss
    for child in descendants:
        try:total+=child.memory_info().rss
        except psutil.NoSuchProcess:pass
    return total,descendants


def make_run(photo_root=Path(r'G:\Mon Drive\bo1_aya_v10a_comparison'),u2net=Path(r'G:\Mon Drive\bo1_aya_v10_workspace\ai\bo1_aya\bo1_aya_models\bo1_aya_u2net.onnx')):
    run=OUTPUTS/('bo1_aya_windows_pilot_'+uuid.uuid4().hex[:12]);run.mkdir()
    with zipfile.ZipFile(REFERENCE) as z:
        for info in z.infolist():
            target=(run/'bo1_aya_reference_assets'/info.filename).resolve()
            if not target.is_relative_to((run/'bo1_aya_reference_assets').resolve()):raise ValueError('Unsafe reference archive')
        z.extractall(run/'bo1_aya_reference_assets')
    manifest=run/'bo1_aya_reference_assets/bo1_aya_reference_manifest.json'
    items=json.loads(manifest.read_text())['items']
    for item in items:
        path=photo_root/item['photo_relative']
        if not path.is_file() or sha(path)!=item['source_sha256']:raise ValueError('Missing or changed original: '+str(path))
        for entry in item['baselines'].values():
            if sha(run/'bo1_aya_reference_assets'/entry['path'])!=entry['sha256']:raise ValueError('Baseline hash mismatch')
    if not u2net.is_file():raise FileNotFoundError(u2net)
    config={'run_root':str(run),'drive_run':str(run),'manifest':str(manifest),
        'photo_root':str(photo_root),'u2net_path':str(u2net),
        'bundle_root':str(run/'bo1_aya_reference_assets'),
        'cache_root':str(OUTPUTS/'bo1_aya_local_model_cache'),'model_revisions':{},
        'segmentation_device':'cpu','segmentation_resolution':512,'cpu_threads':4,
        'u2net_reference_root':str(OUTPUTS/'bo1_aya_conservation_afcedcd106ce'),
        'u2net_reference_model_sha256':'8d10d2f3bb75ae3b6d527c77944fc5e7dcd94b29809d47a739a7a728a912b491',
        'licenses_accepted':True,'mask_choices':{i['category']:'u2net' for i in items},
        'masks_reviewed':False,'seed':42,'render_size':192,'alignments':{},'alignment_confirmed':{}}
    (run/'bo1_aya_config.json').write_text(json.dumps(config,indent=2),encoding='utf-8')
    return run


def run_masks(run):
    import psutil
    run=Path(run).resolve()
    if not run.is_relative_to(OUTPUTS.resolve()):raise ValueError('BO1 outputs run required')
    hardware=audit()
    deadline=time.monotonic()+60
    while not hardware['models']['birefnet']['eligible'] and time.monotonic()<deadline:
        time.sleep(1)
        hardware['ram_available_gib']=psutil.virtual_memory().available/2**30
        hardware['models']=eligibility(max([d['vram_mib'] for d in hardware['gpus']],default=0),hardware['ram_available_gib'])
    (run/'bo1_aya_hardware.json').write_text(json.dumps(hardware,indent=2),encoding='utf-8')
    if not hardware['models']['birefnet']['eligible']:raise RuntimeError('BiRefNet-only CPU experiment needs 3.5 GiB free RAM with verified U2Net cache; not started')
    config=json.loads((run/'bo1_aya_config.json').read_text())
    if not config.get('u2net_reference_root'):raise RuntimeError('Local reduced-memory policy requires verified cached U2Net references')
    if hardware['disk_free_bytes']<3*2**30:raise RuntimeError('Less than 3 GiB free disk; no model download')
    if not PYTHON.is_file():raise FileNotFoundError('Create only the compatible BiRefNet CPU environment first')
    for category in json.loads((run/'bo1_aya_config.json').read_text())['mask_choices']:
        for engine in ['triposg','sf3d']:
            dest=run/category/engine;dest.mkdir(parents=True,exist_ok=True)
            eligible=hardware['models'][engine]['eligible']
            (dest/'bo1_aya_result.json').write_text(json.dumps({'status':'not_run_requires_gpu_environment' if eligible else 'blocked_hardware',
                'reason':'A separate native GPU environment has not been validated' if eligible else hardware['models'][engine]['reason'],
                'actual_vram_mib':max([d['vram_mib'] for d in hardware['gpus']],default=0),
                'installed':False,'generated':False},indent=2),encoding='utf-8')
    env={**os.environ,'HF_HOME':str(OUTPUTS/'bo1_aya_local_hf_cache'),
        'HF_MODULES_CACHE':str(OUTPUTS/'bo1_aya_local_hf_modules'),'HF_HUB_DISABLE_PROGRESS_BARS':'1',
        'OMP_NUM_THREADS':'4','PYTHONIOENCODING':'utf-8','PYTHONDONTWRITEBYTECODE':'1'}
    log=run/'bo1_aya_masks_run.log'
    with log.open('w',encoding='utf-8') as stream:
        process=subprocess.Popen([str(PYTHON),'-m','ai.bo1_aya.bo1_aya_colab_pilot_worker','masks',str(run/'bo1_aya_config.json')],
            cwd=ROOT.parents[1],env=env,stdout=stream,stderr=subprocess.STDOUT)
        reason=None;peak=0
        while process.poll() is None:
            try:
                owned=psutil.Process(process.pid)
                rss,descendants=owned_tree_rss(owned)
                peak=max(peak,rss)
                if rss>5*2**30 or psutil.virtual_memory().available<.7*2**30:
                    reason='Owned worker terminated by RAM guard; no resolution/model fallback'
                if shutil.disk_usage(ROOT).free<1.5*2**30:reason='Owned worker terminated by free-disk guard'
                if reason:
                    for child in reversed(descendants):
                        try:child.terminate()
                        except psutil.NoSuchProcess:pass
                    process.terminate()
                    try:process.wait(timeout=15)
                    except subprocess.TimeoutExpired:process.kill();process.wait()
                    break
            except psutil.NoSuchProcess:pass
            time.sleep(.5)
        code=process.wait()
    summary={'worker_exit_code':code,'guard_reason':reason,'observed_peak_rss_bytes':peak,
        'memory_monitor_scope':'owned launcher plus recursive worker descendants; RSS sum may include shared pages',
        'gpu_inference_performed':False,'segmentation_resolution':512,'log':str(log)}
    (run/'bo1_aya_execution.json').write_text(json.dumps(summary,indent=2),encoding='utf-8')
    print(json.dumps(summary,indent=2))
    return code


def local_report(run):
    import html
    from PIL import Image,ImageDraw
    run=Path(run);cfg=json.loads((run/'bo1_aya_config.json').read_text())
    canvas=Image.new('RGB',(600,7*250),'#dddddd');records={}
    for row,category in enumerate(cfg['mask_choices']):
        records[category]={}
        for col,engine in enumerate(['u2net','birefnet']):
            result=run/category/'masks'/f'bo1_aya_{engine}_result.json'
            records[category][engine]=json.loads(result.read_text()) if result.is_file() else {'status':'not_run'}
            path=run/category/'masks'/f'bo1_aya_{engine}_rgba.png'
            if path.is_file():
                with Image.open(path) as im:
                    im=im.convert('RGBA');im.thumbnail((290,215))
                    bg=Image.new('RGB',(300,220),'#777777');bg.paste(im,((300-im.width)//2,(220-im.height)//2),im)
                    canvas.paste(bg,(col*300,row*250+30))
            ImageDraw.Draw(canvas).text((col*300+5,row*250+5),category+' '+engine,fill='black')
    canvas.save(run/'bo1_aya_masks_comparison.png')
    page='<meta charset="utf-8"><title>BO1 local CPU pilot</title><style>body{font:16px system-ui;max-width:1100px;margin:auto;padding:20px}img{max-width:100%}pre{white-space:pre-wrap}</style><h1>Windows — essai réel BiRefNet CPU 512 px</h1><p>TripoSG et SF3D non installés : VRAM insuffisante. Aucun nouveau GLB. Les références 3D ci-dessous sont historiques. Ce test à 512 px ne valide pas le protocole 1024 px.</p><img src="bo1_aya_masks_comparison.png"><pre>'+html.escape(json.dumps(records,indent=2,ensure_ascii=False))+'</pre>'
    for folder,name in [('bo1_aya_geometry_diagnostic_d66aff0f9b2b','bo1_aya_geometry_comparison.html'),('bo1_aya_geometry_diagnostic_2d2830428231','bo1_aya_geometry_comparison.html')]:
        target=OUTPUTS/folder/name
        page+='<p><a href="'+target.as_uri()+'">Comparaisons historiques huit angles — '+folder+'</a></p>'
    for name in ['bo1_aya_hardware.json','bo1_aya_execution.json','bo1_aya_masks_environment.json','bo1_aya_birefnet_cpu_freeze.txt']:
        if (run/name).is_file():page+='<p><a href="'+name+'">'+name+'</a></p>'
    (run/'bo1_aya_local_report.html').write_text(page,encoding='utf-8')
    (run/'bo1_aya_local_results.json').write_text(json.dumps(records,indent=2),encoding='utf-8')
    return records


def main():
    p=argparse.ArgumentParser();p.add_argument('stage',choices=['audit','run','report']);p.add_argument('--out',type=Path)
    args=p.parse_args()
    if args.stage=='audit':print(json.dumps(audit(),indent=2));return
    run=args.out or make_run()
    print('LOCAL_RUN',run,flush=True)
    code=run_masks(run) if args.stage=='run' else 0
    local_report(run)
    if code:raise SystemExit(code)


if __name__=='__main__':main()
