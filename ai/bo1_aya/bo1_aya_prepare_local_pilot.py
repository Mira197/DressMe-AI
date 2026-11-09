"""Adapt the existing notebook to this Windows workstation without installation."""
from pathlib import Path
import ast
import hashlib
import json
import shutil
import textwrap
import uuid
from ai.bo1_aya.bo1_aya_prepare_colab_pilot import NOTEBOOK,ROOT,ASSETS


def build():
    old=json.loads(NOTEBOOK.read_text(encoding='utf-8'))
    if old['metadata'].get('bo1_runtime')!='windows-local':
        backup=ROOT/'outputs'/('bo1_aya_notebook_backup_'+uuid.uuid4().hex[:8]);backup.mkdir()
        shutil.copy2(NOTEBOOK,backup/'bo1_aya_Colab_Alternative_3D_Pilot_before_local.ipynb')
    cells=[]
    def md(s):cells.append({'cell_type':'markdown','metadata':{},'source':textwrap.dedent(s).strip().splitlines(True)})
    def code(s,phase):
        s=textwrap.dedent(s).strip()+'\n';ast.parse(s)
        cells.append({'cell_type':'code','metadata':{'bo1_local_phase':phase},'execution_count':None,'outputs':[],'source':s.splitlines(True)})
    md('''
    # BO1 AYA — pilote Windows LOCAL, sans Colab

    Nom historique conservé, contenu adapté à Windows / VS Code. Choisir le kernel
    BO1 existant pour l'orchestration ; les nouveaux modèles s'exécutent dans un
    **processus Python séparé**. Aucun paquet ajouté au kernel BO1 actuel.

    Machine auditée : RTX 2050 4 Go, 23,7 Gio RAM dont environ 6 Gio disponibles,
    Python 3.10/3.12/3.13, pas de nvcc trouvé, pilote CUDA-capable mais PyTorch BO1 CPU.
    TripoSG (environ 8 Go VRAM minimum) et SF3D (environ 6 Go aux réglages par défaut)
    sont **bloqués et non installés**. CUDA affiché par le pilote n'est pas un toolkit.
    BiRefNet : essai CPU FP32 à **512 px**, explicitement accepté, pas le protocole
    1024 px. Un gain de qualité ne doit pas être annoncé sans examen des masques.

    Aucun entraînement, service actif modifié, checkpoint V5/V7/V9/V11 modifié,
    bascule cloud ou reconstruction fictive. Les originaux sont lus sur le lecteur
    Windows G: déjà synchronisé ; rendez-les disponibles hors connexion si nécessaire.
    ''')
    code(r'''
    from pathlib import Path
    import os,sys,json,subprocess,hashlib,shutil
    REPO=next((p for p in [Path.cwd(),*Path.cwd().parents] if (p/'ai/bo1_aya/bo1_aya_local_pilot.py').is_file()),None)
    if REPO is None:raise RuntimeError('Open VS Code in the DressMe-AI repository')
    if str(REPO) not in sys.path:sys.path.insert(0,str(REPO))
    from ai.bo1_aya import bo1_aya_local_pilot as pilot
    ROOT=REPO/'ai/bo1_aya'
    PHOTO_ROOT=Path(r'G:\Mon Drive\bo1_aya_v10a_comparison')
    U2NET=Path(r'G:\Mon Drive\bo1_aya_v10_workspace\ai\bo1_aya\bo1_aya_models\bo1_aya_u2net.onnx')
    print('Isolated model Python:',pilot.PYTHON)
    ''','paths')
    archive=ASSETS/'bo1_aya_pilot_reference_assets.zip'
    code('EXPECTED_BUNDLE_SHA256 = '+repr(hashlib.sha256(archive.read_bytes()).hexdigest())+'\nassert pilot.sha(pilot.REFERENCE)==EXPECTED_BUNDLE_SHA256\n','references')
    code(r'''
    HARDWARE=pilot.audit()
    print(json.dumps(HARDWARE,indent=2))
    # No model is installed by this audit. GPU requirements are checked before loading.
    ''','audit')
    md('''
    ## Installation uniquement pour BiRefNet CPU compatible

    BiRefNet est annoncé MIT : [code et poids](https://huggingface.co/ZhengPeng7/BiRefNet).
    Il charge du code distant contrôlé par révision Hugging Face, enregistrée au résultat.
    Les recettes restent à vérifier avec les vraies inférences de cette machine.
    Aucun package CUDA, TripoSG ou SF3D n'est installé sur ce GPU 4 Go.
    Si l'environnement CPU est déjà installé, laisser le commutateur ci-dessous à False.
    Les poids BiRefNet publics manquants seront téléchargés dans le cache BO1 local,
    jamais à la place des checkpoints existants.
    ''')
    code(r'''
    ALLOW_CPU_INSTALL=False
    if not HARDWARE['models']['birefnet']['eligible']:raise RuntimeError('Free at least 3.5 GiB RAM before this CPU test')
    if HARDWARE['disk_free_bytes']<3*2**30:raise RuntimeError('Insufficient free disk')
    if ALLOW_CPU_INSTALL:
        base=Path.home()/'AppData/Local/Programs/Python/Python310/python.exe'
        if not base.is_file():raise FileNotFoundError('Configure the existing Python 3.10 path; no automatic Python download')
        if not pilot.PYTHON.is_file():subprocess.run([str(base),'-m','venv',str(pilot.ENV)],check=True)
        subprocess.run([str(pilot.PYTHON),'-m','pip','install','--no-cache-dir','--upgrade','pip'],check=True)
        packages=['typing-extensions==4.12.2','numpy==1.26.4','pillow==10.4.0','psutil==6.1.0','scipy==1.13.1','trimesh==4.4.1','transformers==4.46.3','huggingface-hub==0.28.1','timm==0.9.16','einops==0.8.0','kornia==0.7.4','rembg==2.0.61','onnxruntime==1.20.1','torch==2.5.1+cpu','torchvision==0.20.1+cpu']
        subprocess.run([str(pilot.PYTHON),'-m','pip','install','--no-cache-dir',*packages,'--extra-index-url','https://download.pytorch.org/whl/cpu'],check=True)
    if not pilot.PYTHON.is_file():raise RuntimeError('Set ALLOW_CPU_INSTALL=True to create only the isolated CPU environment')
    subprocess.run([str(pilot.PYTHON),'-m','pip','check'],check=True)
    subprocess.run([str(pilot.PYTHON),'-c','import torch,transformers,timm,rembg; print(torch.__version__,torch.cuda.is_available())'],check=True)
    ''','installation')
    code(r'''
    RUN=pilot.make_run(PHOTO_ROOT,U2NET)
    print('Local outputs:',RUN)
    print('Original photo hashes verified; seven categories, shoe profile, necklace chain cropped at source border')
    ''','inputs')
    md('''
    ## Inférence réelle BiRefNet + U2Net
    Cette cellule lance seulement le processus CPU isolé, charge BiRefNet une fois,
    traite les sept originaux avec BiRefNet et reutilise les masques U2Net verifies ; enregistre PNG alpha/RGBA, durées, RAM, versions et
    erreurs. Garde-fou : arrêt de notre seul worker si RSS >5 Gio, RAM disponible
    <0,7 Gio ou disque <1,5 Gio. Aucun abaissement silencieux de résolution.
    En cas d'arrêt, lire le log et le JSON ; ne pas déclarer les masques manquants réussis.
    Relancer avec un nouveau RUN plutôt qu'écraser une expérience.
    ''')
    code(r'''
    exit_code=pilot.run_masks(RUN)
    print('Real worker exit code:',exit_code)
    if exit_code:print('Inference failed or stopped: inspect bo1_aya_masks_run.log and bo1_aya_execution.json')
    ''','masks')
    code(r'''
    for engine in ['triposg','sf3d']:
        status=HARDWARE['models'][engine]
        print(engine,status)
        if status['eligible']:
            raise RuntimeError('Hardware changed: prepare and validate a dedicated native GPU environment before using this engine')
        print('NOT INSTALLED / NOT RUN: insufficient VRAM. No Colab fallback.')
    ''','blocked_3d')
    code(r'''
    results=pilot.local_report(RUN)
    print('Report:',RUN/'bo1_aya_local_report.html')
    from IPython.display import display,Image as DisplayImage
    display(DisplayImage(filename=str(RUN/'bo1_aya_masks_comparison.png')))
    # Historical eight-angle GLBs/renders are linked in the report, not presented
    # as new TripoSG/SF3D generations. No new GLB can be claimed on this hardware.
    ''','report')
    md('''
    ## Limites et solution locale
    Ajouter de la RAM, installer CUDA ou utiliser WSL n'augmente pas les 4 Go de VRAM.
    Pour comparer réellement les deux nouveaux moteurs 3D, prévoir un PC local avec
    GPU NVIDIA dédié d'au moins 8 Go pour TripoSG, avec marge ; 12 Go ou plus est
    une cible plus réaliste pour le pilote et les dépendances natives. Windows SF3D
    reste à vérifier avec son compilateur ; une machine Linux/WSL compatible peut
    faciliter les extensions mais ne résout pas le manque de VRAM. Aucun cloud
    n'est utilisé automatiquement. Le pipeline TripoSR CPU existant reste disponible.
    ''')
    metadata={'kernelspec':old['metadata']['kernelspec'],'language_info':{'name':'python'},
        'accelerator':'CPU','bo1_runtime':'windows-local',
        'worker_sha256':{name:hashlib.sha256((ROOT/name).read_bytes()).hexdigest() for name in ['bo1_aya_colab_pilot_worker.py','bo1_aya_colab_pilot_report.py']}}
    for i,c in enumerate(cells):c['id']='bo1-aya-local-'+str(i)
    NOTEBOOK.write_text(json.dumps({'nbformat':4,'nbformat_minor':5,'metadata':metadata,'cells':cells},indent=1,ensure_ascii=False),encoding='utf-8')
    print(NOTEBOOK,'cells',len(cells))


if __name__=='__main__':build()
