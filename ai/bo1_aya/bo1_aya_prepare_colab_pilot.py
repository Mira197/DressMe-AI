"""Build a self-contained Colab notebook and a reference GLB bundle, offline.

No installation, GPU inference or checkpoint copy is performed by this builder.
"""
import ast
import base64
import hashlib
import json
from pathlib import Path
import textwrap
import zipfile

ROOT=Path(__file__).resolve().parent
NOTEBOOK=ROOT/'notebooks/bo1_aya_Colab_Alternative_3D_Pilot.ipynb'
ASSETS=ROOT/'outputs/bo1_aya_colab_pilot_assets'


def sha(path):return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def bundle():
    ASSETS.mkdir(exist_ok=True)
    path=ASSETS/'bo1_aya_pilot_reference_assets.zip'
    items=[]
    batches=[ROOT/'outputs/bo1_aya_photo_comparison_7f38a46eac49',ROOT/'outputs/bo1_aya_multicategory_a40f89df392a']
    with zipfile.ZipFile(path,'w',compression=zipfile.ZIP_DEFLATED) as z:
        for batch in batches:
            records=json.loads((batch/'bo1_aya_batch_results.json').read_text(encoding='utf-8'))
            for category,record in records.items():
                image=Path(record['image'])
                item={'category':category,'photo_relative':image.parent.name+'/original.png',
                    'source_sha256':record['image_sha256'],'view':record.get('input_view','front'),
                    'baselines':{},'historical_baselines_not_recomputed':True}
                for engine,key in [('V5','v5'),('V9','v9'),('V11','v11_experimental')]:
                    asset=record['outputs'][key];src=Path(asset['path'])
                    if sha(src)!=asset['sha256']:raise ValueError('Historical asset changed: '+str(src))
                    name=f'bo1_aya_baselines/{category}/bo1_aya_{engine}.glb'
                    z.write(src,name);item['baselines'][engine]={'path':name,'sha256':sha(src)}
                textured=(ROOT/'outputs/bo1_aya_feathered_uv_75520aeb6442'/category/'bo1_aya_visible_feathered_final.glb') if batch==batches[0] else batch/category/'bo1_aya_v9_visible.glb'
                if textured.is_file():
                    name=f'bo1_aya_baselines/{category}/bo1_aya_V9_visible.glb'
                    z.write(textured,name);item['baselines']['V9_visible']={'path':name,'sha256':sha(textured)}
                items.append(item)
        z.writestr('bo1_aya_reference_manifest.json',json.dumps({'items':items,'training':False,'source':'existing BO1 user-authorized reference photographs and predictions'},indent=2))
        z.write(ROOT/'bo1_aya_hybrid_comparison_render.py','bo1_aya_hybrid_comparison_render.py')
    return path


def build():
    if NOTEBOOK.is_file() and json.loads(NOTEBOOK.read_text(encoding='utf-8'))['metadata'].get('bo1_runtime')=='windows-local':
        raise RuntimeError('Notebook migrated to Windows; use bo1_aya_prepare_local_pilot, not the historical Colab generator')
    asset=bundle();cells=[]
    def md(source):cells.append({'cell_type':'markdown','metadata':{},'source':textwrap.dedent(source).strip().splitlines(True)})
    def code(source):
        source=textwrap.dedent(source).strip()+'\n';ast.parse(source)
        cells.append({'cell_type':'code','metadata':{},'execution_count':None,'outputs':[],'source':source.splitlines(True)})
    md('''
    # BO1 AYA — pilote GPU BiRefNet / TripoSG / Stable Fast 3D

    **Préparé et contrôlé statiquement, NON validé sur GPU.** Exécuter de haut en bas dans
    Google Colab, runtime **GPU T4 ou supérieur**. Aucun entraînement, aucun service local,
    aucun remplacement de V5/V9/V11. Le notebook est autonome ; les workers sont embarqués.

    Téléverser `bo1_aya_pilot_reference_assets.zip` dans `Mon Drive/bo1_aya_gpu_pilot/`.
    Les sept originaux doivent déjà être dans `Mon Drive/bo1_aya_v10a_comparison/`.
    L'archive contient les GLB historiques et le renderer, **aucun checkpoint**.
    Ne jamais remplacer une photo manquante par un rendu ou une capture du GLB.

    Les installations suivantes se font exclusivement sous `/content/bo1_aya_pilot_tools` :
    quatre venv Python 3.10 (segmentation, TripoSG, SF3D, rapport). Pas de modification
    du venv Windows ni de paquets du kernel Colab. Les versions proposées restent
    à vérifier par les imports, `pip check` et les premières inférences GPU réelles.
    ''')
    code(r'''
    from google.colab import drive
    drive.mount('/content/drive')
    ''')
    code(r'''
    from pathlib import Path
    import os, sys, json, subprocess, shutil, hashlib, zipfile, urllib.request, base64, datetime, uuid
    DRIVE = Path('/content/drive/MyDrive')
    PHOTO_ROOT = DRIVE/'bo1_aya_v10a_comparison'
    U2NET = DRIVE/'bo1_aya_v10_workspace/ai/bo1_aya/bo1_aya_models/bo1_aya_u2net.onnx'
    ASSET_ZIP = DRIVE/'bo1_aya_gpu_pilot/bo1_aya_pilot_reference_assets.zip'
    RUN_ID = 'bo1_aya_pilot_'+datetime.datetime.now(datetime.timezone.utc).strftime('%Y%m%dT%H%M%S')+'_'+uuid.uuid4().hex[:8]
    TOOLS = Path('/content/bo1_aya_pilot_tools')
    RUN = Path('/content')/RUN_ID
    DRIVE_RUN = DRIVE/'bo1_aya_gpu_pilot/results'/RUN_ID
    RUN.mkdir(exist_ok=False);TOOLS.mkdir(exist_ok=True)
    DRIVE_RUN.mkdir(parents=True,exist_ok=False)
    I_HAVE_REVIEWED_LICENSES = False  # Set True only after reading the licence cell.
    ALLOW_INSTALL_AND_DOWNLOAD = False  # Explicit Colab-only installation/download switch.
    MASKS_REVIEWED = False  # Only after visually inspecting all fourteen masks.
    CATEGORIES = ['bag','dress','lipstick','shoe','perfume','glasses','necklace']
    MASK_CHOICES = {category:'u2net' for category in CATEGORIES}
    # No automatic preference for BiRefNet. New RUN_ID required if frozen inputs change.
    SOURCE_REFS = {'triposg':'main','sf3d':'main'}  # Replace with saved commit SHAs for exact replay.
    MODEL_REVISIONS = {}  # Replace with saved Hugging Face revisions for exact replay.
    print('Run:',RUN_ID,'Drive output:',DRIVE_RUN)
    ''')
    embedded={name:base64.b64encode((ROOT/name).read_bytes()).decode('ascii') for name in ['bo1_aya_colab_pilot_worker.py','bo1_aya_colab_pilot_report.py']}
    code('EMBEDDED = '+repr(embedded)+'''\nfor name, encoded in EMBEDDED.items():
    (RUN/name).write_bytes(base64.b64decode(encoded))
''')
    code('EXPECTED_BUNDLE_SHA256 = '+repr(sha(asset))+'\n'+textwrap.dedent('''
    def file_sha(path):
        h=hashlib.sha256()
        with Path(path).open('rb') as f:
            for chunk in iter(lambda:f.read(4*1024*1024),b''):h.update(chunk)
        return h.hexdigest()
    if not ASSET_ZIP.is_file():raise FileNotFoundError('Upload the supplied reference ZIP to '+str(ASSET_ZIP))
    if file_sha(ASSET_ZIP)!=EXPECTED_BUNDLE_SHA256:raise ValueError('Wrong reference archive SHA-256')
    BUNDLE=RUN/'bo1_aya_reference_assets';BUNDLE.mkdir(exist_ok=True)
    with zipfile.ZipFile(ASSET_ZIP) as archive:
        if sum(m.file_size for m in archive.infolist())>512*1024**2:raise ValueError('Archive too large')
        for member in archive.infolist():
            target=(BUNDLE/member.filename).resolve()
            if not target.is_relative_to(BUNDLE.resolve()) or member.filename.startswith('/') or '\\\\' in member.filename:
                raise ValueError('Unsafe archive member')
            if ((member.external_attr>>16)&0o170000)==0o120000:raise ValueError('Symlink rejected')
        archive.extractall(BUNDLE)
    MANIFEST=BUNDLE/'bo1_aya_reference_manifest.json'
    manifest=json.loads(MANIFEST.read_text())
    assert {r['category'] for r in manifest['items']}==set(CATEGORIES)
    for item in manifest['items']:
        photo=PHOTO_ROOT/item['photo_relative']
        if not photo.is_file():raise FileNotFoundError('Missing ORIGINAL: '+str(photo))
        if file_sha(photo)!=item['source_sha256']:raise ValueError('Photo changed: '+item['category'])
        for baseline in item['baselines'].values():
            if file_sha(BUNDLE/baseline['path'])!=baseline['sha256']:raise ValueError('Baseline changed')
    if not U2NET.is_file():raise FileNotFoundError('Existing U2Net required: '+str(U2NET))
    print('Seven original hashes and historical GLBs checked. Shoe = profile; necklace chain cropped in source.')
    '''))
    md('''
    ## Prérequis et licences AVANT installation

    Lire les textes récupérés ci-dessous : TripoSG code/poids MIT, BiRefNet code/poids MIT,
    SF3D **Stability AI Community License**, pas MIT. Pour l'usage commercial SF3D,
    vérifier inscription et conditions, notamment le seuil de revenus du texte applicable.
    L'accès Hugging Face SF3D peut exiger l'acceptation préalable sur sa page officielle.
    Les dépendances ont leurs propres licences. BiRefNet exécute du code de modèle
    distant (`trust_remote_code`) : révision enregistrée, à examiner avant utilisation.

    Les scripts d'exemple TripoSG téléchargent BRIA RMBG : ce notebook ne les lance pas.
    Il appelle directement le pipeline avec le masque choisi. Aucun détourage automatique
    additionnel dans SF3D (`run_image` sur RGBA préparée).

    Sources : [TripoSG](https://github.com/VAST-AI-Research/TripoSG),
    [SF3D](https://github.com/Stability-AI/stable-fast-3d),
    [BiRefNet](https://huggingface.co/ZhengPeng7/BiRefNet).
    GPU visé : T4 16 Go ou supérieur ; charge un seul modèle à la fois. SF3D est lancé
    en FP32 pour ne pas imposer BF16 sur T4 ; son pic VRAM peut dépasser le chiffre
    amont mesuré dans une autre configuration. En cas d'OOM : erreur conservée,
    aucune réduction silencieuse ou substitution de moteur.
    ''')
    code(r'''
    LICENSE_URLS={
      'triposg':'https://raw.githubusercontent.com/VAST-AI-Research/TripoSG/main/LICENSE',
      'birefnet':'https://raw.githubusercontent.com/ZhengPeng7/BiRefNet/main/LICENSE',
      'sf3d':'https://raw.githubusercontent.com/Stability-AI/stable-fast-3d/main/LICENSE.md'}
    for name,url in LICENSE_URLS.items():
        text=urllib.request.urlopen(url,timeout=30).read().decode()
        (RUN/f'bo1_aya_{name}_LICENSE.txt').write_text(text)
        print('\nLICENCE',name,url,'\n',text)
    preflight={'python_kernel':sys.version,'commands':{}}
    for command in [['nvidia-smi'],['git','--version'],['gcc','--version'],['nvcc','--version']]:
        completed=subprocess.run(command,text=True,capture_output=True)
        preflight['commands'][' '.join(command)]={'stdout':completed.stdout,'stderr':completed.stderr,'exit_code':completed.returncode}
        print(' '.join(command),completed.stdout[:1500],completed.stderr[:500])
        if completed.returncode:raise RuntimeError('Missing prerequisite: '+command[0])
    preflight['disk_free_bytes']=shutil.disk_usage('/content').free
    preflight['host_ram_available']=next(line.strip() for line in Path('/proc/meminfo').read_text().splitlines() if line.startswith('MemAvailable:'))
    (RUN/'bo1_aya_preflight.json').write_text(json.dumps(preflight,indent=2))
    shutil.copy2(RUN/'bo1_aya_preflight.json',DRIVE_RUN/'bo1_aya_preflight.json')
    print('Free disk GB:',round(preflight['disk_free_bytes']/10**9,1))
    print('Host RAM:',preflight['host_ram_available'])
    # Host RAM/disk are recorded, not falsely presented as validated model minima.
    ''')
    code(r'''
    # Edit these TWO values only after reading the licences and prerequisites above.
    I_HAVE_REVIEWED_LICENSES = False
    ALLOW_INSTALL_AND_DOWNLOAD = False
    if not (I_HAVE_REVIEWED_LICENSES and ALLOW_INSTALL_AND_DOWNLOAD):
        raise RuntimeError('Installation stopped: explicitly acknowledge licences and enable Colab downloads.')
    ''')
    code(r'''
    if not (I_HAVE_REVIEWED_LICENSES and ALLOW_INSTALL_AND_DOWNLOAD):
        raise RuntimeError('Licence/install acknowledgement required, even if earlier cells were skipped')
    if not all((RUN/f'bo1_aya_{name}_LICENSE.txt').is_file() for name in ['triposg','birefnet','sf3d']):
        raise RuntimeError('Read licence and prerequisite cell before installing')
    def safe_text(text):
        token=os.environ.get('HF_TOKEN')
        return text.replace(token,'[REDACTED]') if token else text
    def command(args,cwd=None,name='setup',env=None):
        process_env=dict(os.environ if env is None else env)
        executable=Path(str(args[0]))
        if str(executable).startswith(str(TOOLS)) and executable.name=='python':
            process_env['PATH']=str(executable.parent)+os.pathsep+process_env.get('PATH','')
            process_env['VIRTUAL_ENV']=str(executable.parent.parent)
        completed=subprocess.run([str(a) for a in args],cwd=cwd,env=process_env,text=True,stdout=subprocess.PIPE,stderr=subprocess.STDOUT)
        log=safe_text(completed.stdout)
        with (RUN/f'bo1_aya_{name}.log').open('a') as f:f.write(log+'\n')
        shutil.copy2(RUN/f'bo1_aya_{name}.log',DRIVE_RUN/f'bo1_aya_{name}.log')
        print(log[-2500:])
        if completed.returncode:raise RuntimeError('Command failed; inspect saved '+name+' log (exit '+str(completed.returncode)+')')
        return log
    command([sys.executable,'-m','pip','install','--target',str(TOOLS/'bootstrap'),'uv'],name='bootstrap')
    UV=TOOLS/'bootstrap/bin/uv'
    if not UV.is_file():raise FileNotFoundError('uv executable not found')
    INSTALL_ENV={**os.environ,'UV_PYTHON_INSTALL_DIR':str(TOOLS/'python'),'UV_CACHE_DIR':str(TOOLS/'uv_cache'),
                 'PIP_CACHE_DIR':str(TOOLS/'pip_cache'),'MAX_JOBS':'2'}
    command([UV,'python','install','3.10'],env=INSTALL_ENV,name='bootstrap')
    ENVS={}
    for name in ['masks','triposg','sf3d','report']:
        folder=TOOLS/('bo1_aya_env_'+name)
        if not folder.exists():command([UV,'venv','--python','3.10','--seed',folder],env=INSTALL_ENV,name=name+'_install')
        ENVS[name]=str(folder/'bin/python')
        command([ENVS[name],'-m','pip','install','wheel','setuptools==69.5.1','ninja'],env=INSTALL_ENV,name=name+'_install')
        if name!='report':
            command([ENVS[name],'-m','pip','install','torch==2.5.1','torchvision==0.20.1','--index-url','https://download.pytorch.org/whl/cu124'],env=INSTALL_ENV,name=name+'_install')
    REPOS={};COMMITS={}
    for engine,url in {'triposg':'https://github.com/VAST-AI-Research/TripoSG.git','sf3d':'https://github.com/Stability-AI/stable-fast-3d.git'}.items():
        repo=TOOLS/('bo1_aya_source_'+engine)
        if not repo.exists():command(['git','clone','--recursive',url,repo],name=engine+'_install')
        command(['git','checkout',SOURCE_REFS[engine]],cwd=repo,name=engine+'_install')
        command(['git','submodule','update','--init','--recursive'],cwd=repo,name=engine+'_install')
        REPOS[engine]=str(repo)
        COMMITS[engine]=subprocess.check_output(['git','rev-parse','HEAD'],cwd=repo,text=True).strip()
    shared=['numpy==1.26.4','Pillow==10.4.0','psutil==6.1.0','scipy==1.13.1','trimesh==4.4.1']
    command([ENVS['report'],'-m','pip','install',*shared],name='report_install')
    command([ENVS['masks'],'-m','pip','install',*shared,'transformers==4.46.3','huggingface_hub==0.28.1','timm==0.9.16','einops==0.8.0','kornia==0.7.4','rembg==2.0.61','onnxruntime==1.20.1'],name='masks_install')
    # Upstream TripoSG numpy==1.22.3 is not blindly applied. This recipe is provisional,
    # isolated in Python 3.10, and must pass imports/GPU smoke tests before any quality claim.
    command([ENVS['triposg'],'-m','pip','install',*shared,'diffusers==0.32.2','transformers==4.46.3','accelerate==1.2.1','peft==0.14.0','huggingface_hub==0.28.1','einops==0.8.0','omegaconf==2.3.0','jaxtyping==0.2.36','typeguard==2.13.3','opencv-python==4.10.0.84','scikit-image==0.24.0'],name='triposg_install')
    command([ENVS['triposg'],'-m','pip','install','--no-build-isolation','diso'],env=INSTALL_ENV,name='triposg_install')
    command([ENVS['sf3d'],'-m','pip','install',*shared],name='sf3d_install')
    command([ENVS['sf3d'],'-m','pip','install','--no-build-isolation','-r','requirements.txt'],cwd=REPOS['sf3d'],env=INSTALL_ENV,name='sf3d_install')
    for name,python in ENVS.items():
        command([python,'-m','pip','check'],name=name+'_check')
        freeze=subprocess.check_output([python,'-m','pip','freeze'],text=True)
        (RUN/f'bo1_aya_{name}_freeze.txt').write_text(freeze)
    ''')
    code(r'''
    import math
    identity=[[1,0,0,0],[0,1,0,0],[0,0,1,0],[0,0,0,1]]
    # SF3D upstream export adds +90 degrees around Y after Y-up conversion.
    # TripoSG identity is PROVISIONAL: inspect raw views, then fix ONE rigid transform
    # per engine, never a different best-looking rotation for each photograph.
    sf_inverse_y=[[0,0,-1,0],[0,1,0,0],[1,0,0,0],[0,0,0,1]]
    CONFIG=RUN/'bo1_aya_config.json'
    CFG={'run_root':str(RUN),'drive_run':str(DRIVE_RUN),'photo_root':str(PHOTO_ROOT),
         'u2net_path':str(U2NET),'manifest':str(MANIFEST),'bundle_root':str(BUNDLE),
         'cache_root':str(TOOLS/'model_cache'),'repos':REPOS,'source_commits':COMMITS,
         'model_revisions':MODEL_REVISIONS,'mask_choices':MASK_CHOICES,'masks_reviewed':False,
         'seed':42,'texture_resolution':1024,'render_size':192,'licenses_accepted':I_HAVE_REVIEWED_LICENSES,
         'alignments':{'triposg':identity,'sf3d':sf_inverse_y},
         'alignment_confirmed':{'triposg':False,'sf3d':False}}
    def save_config():CONFIG.write_text(json.dumps(CFG,indent=2))
    def backup():shutil.copytree(RUN,DRIVE_RUN,dirs_exist_ok=True)
    def worker(stage,strict=False):
        save_config();environment={**os.environ,'PYTHONPATH':REPOS.get(stage,''),'HF_HUB_DISABLE_PROGRESS_BARS':'1','OMP_NUM_THREADS':'2'}
        environment.update(HF_HOME=str(TOOLS/'hf_cache'),HF_MODULES_CACHE=str(TOOLS/'hf_modules'))
        try:command([ENVS['masks' if stage=='prepare' else stage],RUN/'bo1_aya_colab_pilot_worker.py',stage,CONFIG],env=environment,name=stage+'_run')
        except Exception as exc:
            (RUN/f'bo1_aya_{stage}_failure.json').write_text(json.dumps({'status':'failed','error':safe_text(str(exc))}))
            if strict:raise
        finally:backup()
    for name in ['masks','triposg','sf3d']:
        test='import torch; assert torch.cuda.is_available(); print(torch.__version__, torch.cuda.get_device_name(0), torch.cuda.mem_get_info()); '
        test+=('from transformers import AutoModelForImageSegmentation' if name=='masks' else 'from triposg.pipelines.pipeline_triposg import TripoSGPipeline' if name=='triposg' else 'from sf3d.system import SF3D')
        command([ENVS[name],'-c',test],env={**os.environ,'PYTHONPATH':REPOS.get(name,'')},name=name+'_smoke')
    save_config();backup()
    ''')
    md('''
    ## Détourage puis inspection humaine
    Le worker charge uniquement U2Net existant et BiRefNet. Les alphas sont enregistrés
    sans supprimer de composantes ; aucun score n'est présenté comme une probabilité.
    Comparer particulièrement la chaîne, les branches, les bretelles et les ombres.
    Conserver U2Net si BiRefNet régresse. Les masques historiques n'étaient pas annotés :
    ne pas annoncer de précision sans référence humaine.
    ''')
    code("worker('masks',strict=True)")
    code(r'''
    from IPython.display import display, HTML
    cards=[]
    for category in CATEGORIES:
        cards.append('<h3>'+category+'</h3>')
        for engine in ['u2net','birefnet']:
            path=RUN/category/'masks'/f'bo1_aya_{engine}_rgba.png'
            if path.exists():
                encoded=base64.b64encode(path.read_bytes()).decode()
                cards.append('<span>'+engine+'</span><img style="width:300px;background:#777" src="data:image/png;base64,'+encoded+'">')
            else:cards.append('<p>Missing mask: '+engine+' — inspect error JSON.</p>')
    display(HTML(''.join(cards)))
    ''')
    code(r'''
    # EDIT after inspecting all masks. This is not an automatic model selection.
    MASKS_REVIEWED = False
    MASK_CHOICES = {category:'u2net' for category in CATEGORIES}
    if not MASKS_REVIEWED:raise RuntimeError('Inspect masks and explicitly set MASKS_REVIEWED=True')
    CFG['mask_choices']=MASK_CHOICES;CFG['masks_reviewed']=True
    worker('prepare',strict=True)
    ''')
    md('''
    ## Quatorze générations maximum pour ce premier passage
    Un résultat par moteur et produit, graine fixe. Un seul moteur est chargé par
    processus et libéré à sa sortie. Les sept catégories utilisent le même RGBA
    cadré à 0,85 sur 512×512 ; aucun second détourage.
    TripoSG compose ce RGBA sur blanc conformément à son exemple ; SF3D utilise son
    fond natif configuré. Cette différence d'adaptation est enregistrée, pas cachée.
    TripoSG fournit un maillage sans texture : ses aperçus gris ne sont pas une
    « mauvaise texture ». SF3D exporte GLB, albédo et cartes disponibles, sans remesh.
    Les métriques incluent durées, RSS échantillonnée et pics allocateur CUDA ; les
    chargements sont mesurés séparément. Les erreurs sont sauvegardées, jamais
    converties en succès ou en GLB de démonstration.
    ''')
    code("worker('triposg')")
    code(r'''
    # Accept the SF3D model terms on Hugging Face first. Token is never saved in CFG.
    import getpass
    secret=getpass.getpass('Hugging Face READ token for gated SF3D (hidden): ')
    if not secret:raise RuntimeError('Token absent; SF3D not started')
    os.environ['HF_TOKEN']=secret
    try:worker('sf3d')
    finally:os.environ.pop('HF_TOKEN',None);del secret
    ''')
    md('''
    ## Comparaison, repères et sauvegarde
    Les huit angles sont des azimuts réguliers, pas des vues arrière de vérité terrain.
    Les orientations nouvelles restent provisoires jusqu'à contrôle visuel. Modifier
    si nécessaire `CFG['alignments']` (rotation rigide par moteur) puis confirmer dans
    `CFG['alignment_confirmed']`. Relancer uniquement la cellule de rapport, pas les
    inférences. Aucun recadrage anisotrope ni choix d'angle avantageux par produit.

    Les GLB historiques V5/V9/V11 et V9 visible sont inclus lorsqu'ils existent. Ils
    n'ont pas été régénérés avec le nouveau masque : toute différence de préparation
    doit être considérée comme facteur confondant. Une meilleure silhouette n'est
    pas une preuve de meilleur dos. Le renderer commun compare géométrie et base
    color diffuse ; il ne valide ni réfraction ni normal maps et matériaux PBR.
    Examiner aussi les GLB natifs avant tout jugement sur le verre ou le métal.
    Le renderer logiciel commun tourne sur CPU et peut être lent avec les maillages
    denses de TripoSG. Il ne décime pas silencieusement les détails ni les UV.
    ''')
    code(r'''
    save_config()
    try:command([ENVS['report'],RUN/'bo1_aya_colab_pilot_report.py',CONFIG],name='report')
    finally:backup()
    result_zip=Path(shutil.make_archive(str(Path('/content')/(RUN_ID+'_results')),'zip',RUN))
    shutil.copy2(result_zip,DRIVE_RUN.parent/result_zip.name)
    print('Report:',DRIVE_RUN/'bo1_aya_report.html')
    print('Results ZIP:',DRIVE_RUN.parent/result_zip.name)
    print('Complete bo1_aya_human_review.csv: improvements, regressions, ties or abstention.')
    ''')
    md('''
    ## Statut de validation à renseigner après exécution

    - Préparation locale : syntaxe, archive et tests synthétiques seulement.
    - Installation GPU : non vérifiée avant votre exécution des cellules.
    - Inférences et qualité : non vérifiées avant production et examen des vrais GLB.
    - Aucune supériorité de BiRefNet, TripoSG ou SF3D annoncée automatiquement.

    En cas d'échec, conserver logs/JSON et versions Drive. Ne pas adapter silencieusement
    les résolutions, le masque, la précision ou les graines pour favoriser un moteur.
    Une nouvelle recette utilise un nouveau RUN_ID. Les révisions exactes sont dans
    les fichiers environment/config et les dépendances dans les fichiers freeze.
    Le jeu de sept images reste un pilote ; il ne valide pas la généralisation.
    ''')
    notebook={'nbformat':4,'nbformat_minor':5,'metadata':{'kernelspec':{'display_name':'Python 3','language':'python','name':'python3'},
        'language_info':{'name':'python'},'colab':{'name':NOTEBOOK.name,'provenance':[]},'accelerator':'GPU'},'cells':cells}
    for i,cell in enumerate(cells):cell['id']='bo1-aya-pilot-'+str(i)
    NOTEBOOK.parent.mkdir(exist_ok=True)
    NOTEBOOK.write_text(json.dumps(notebook,indent=1,ensure_ascii=False),encoding='utf-8')
    print(NOTEBOOK,'cells',len(cells),'bytes',NOTEBOOK.stat().st_size)
    print(asset,'bytes',asset.stat().st_size,'SHA256',sha(asset))
    return NOTEBOOK,asset


if __name__=='__main__':build()
