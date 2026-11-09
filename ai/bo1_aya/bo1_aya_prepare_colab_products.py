"""Derive a distinct GPU notebook using existing pilot generator/workers.

Offline build only. Never modifies Windows notebook, services or environments.
Inputs are the exact V9 prepared photographs, not original unsegmented uploads.
"""
import ast
import json
from pathlib import Path
import zipfile
from ai.bo1_aya import bo1_aya_prepare_colab_pilot as previous

ROOT=Path(__file__).resolve().parent
WINDOWS=ROOT/'notebooks/bo1_aya_Colab_Alternative_3D_Pilot.ipynb'
NOTEBOOK=ROOT/'notebooks/bo1_aya_Colab_GPU_Bag_Lipstick.ipynb'
ASSETS=ROOT/'outputs/bo1_aya_colab_products_assets/bo1_aya_colab_products_assets.zip'


def bundle():
    ASSETS.parent.mkdir(exist_ok=True)
    records=json.loads((ROOT/'outputs/bo1_aya_uv_integration_audit.json').read_text())
    items=[]
    with zipfile.ZipFile(ASSETS,'w',compression=zipfile.ZIP_DEFLATED) as archive:
        for row in records:
            category=row['category']
            if category not in {'bag','lipstick'}:continue
            folder=next((ROOT/'.cache/bo1_aya_dev_api/bo1_aya_3d_studio').glob('**/bo1_aya_'+row['job'].replace('-','')))
            glb=folder/'bo1_aya_model.glb'
            proof=json.loads((folder/'bo1_aya_model_v9_provenance.json').read_text())
            if previous.sha(glb)!=row['sha256'] or proof['glb_sha256']!=row['sha256']:raise ValueError('V9 artifact changed')
            photo=folder/'bo1_aya_model_segmented.png'
            relative=f'bo1_aya_inputs/{category}/bo1_aya_rgba.png'
            baseline=f'bo1_aya_baselines/{category}/bo1_aya_V9.glb'
            archive.write(photo,relative);archive.write(glb,baseline)
            items.append({'category':category,'photo_relative':relative,'source_sha256':previous.sha(photo),
                'input_kind':'actual_v9_prepared_rgba_not_original_upload','original_photo_sha256':proof['source_sha256'],
                'view':'front reference; unseen rear has no ground truth',
                'v9_texture_strategy':proof['texture_strategy'],
                'baselines':{'V9':{'path':baseline,'sha256':previous.sha(glb)}}})
        if {r['category'] for r in items}!={'bag','lipstick'}:raise ValueError('Two real references required')
        archive.writestr('bo1_aya_reference_manifest.json',json.dumps({'items':items,'training':False},indent=2))
        archive.write(ROOT/'bo1_aya_hybrid_comparison_render.py','bo1_aya_hybrid_comparison_render.py')
    return ASSETS


def build():
    before=previous.sha(WINDOWS)
    old_notebook,old_bundle=previous.NOTEBOOK,previous.bundle
    try:
        previous.NOTEBOOK=NOTEBOOK;previous.bundle=bundle
        previous.build()
    finally:previous.NOTEBOOK=old_notebook;previous.bundle=old_bundle
    notebook=json.loads(NOTEBOOK.read_text(encoding='utf-8'));cells=[]
    for cell in notebook['cells']:
        s=''.join(cell['source'])
        if cell['cell_type']=='markdown':
            if s.startswith('# BO1'):
                s='''# BO1 — TripoSG / Stable Fast 3D : pilote Colab GPU

**Préparé statiquement, aucune inférence GPU exécutée ici.** Version indépendante
du notebook Windows `bo1_aya_Colab_Alternative_3D_Pilot.ipynb`, qui reste inchangé.
Runtime Colab NVIDIA T4 16 Go ou supérieur, GPU dédié à ce notebook.

Téléverser `bo1_aya_colab_products_assets.zip` dans `MyDrive/bo1_aya_gpu_pilot/`.
Cette archive contient les mêmes photographies **déjà détourées et cadrées par V9**
du sac et du rouge à lèvres, leurs SHA et les GLB V9 actuels `visible_harmonized`.
Elle ne contient ni nouvelle photo, ni checkpoint, ni image rendue depuis un GLB.
Les originaux non détourés ne sont pas présentés comme inclus.

Maximum quatre reconstructions : deux produits × deux moteurs. Pas de nouveau
détourage, entraînement, remplacement de service ou génération de texture TripoSG.
Trois environnements Python 3.10 isolés : TripoSG, SF3D et rapport CPU.
Les recettes doivent encore réussir compilation CUDA, imports et inférences dans
votre session Colab. Aucun succès n'est supposé à partir du seul contrôle statique.
'''
            elif 'Détourage puis inspection' in s:
                s='## Vérifier les deux photographies préparées\nInspecter les aperçus : ce sont les entrées RGBA conservées de V9. Aucun second détourage ou recadrage ne sera appliqué.'
            elif 'Quatorze' in s:
                s='''## Quatre générations maximum
Les deux moteurs reçoivent la même RGBA vérifiée. TripoSG compose sur blanc selon
son interface native ; SF3D utilise son fond natif. Cette adaptation est enregistrée.
TripoSG exporte ici une géométrie sans texture ; SF3D exporte ses textures UV.
Pas de remeshing ni de décimation silencieuse. Erreurs/OOM conservées séparément,
aucun fallback. Un échec n'est pas retenté automatiquement ; créer un nouveau run
après diagnostic. Les résultats terminés et vérifiés ne sont pas recalculés.
'''
            elif 'Prérequis et licences' in s:
                s='''## Licences et prérequis, à lire avant installation
Consulter les licences actuelles TripoSG et Stable Fast 3D ci-dessous ainsi que
les model cards. SF3D exige l'accès autorisé sur Hugging Face et un jeton READ.
Ne pas contourner cet accès. Aucun modèle BRIA/BiRefNet/U2Net n'est téléchargé ici.
Sources officielles : https://github.com/VAST-AI-Research/TripoSG et
https://github.com/Stability-AI/stable-fast-3d .
Model cards : https://huggingface.co/VAST-AI/TripoSG et
https://huggingface.co/stabilityai/stable-fast-3d (accès à accepter avant le jeton).
Vérifier CUDA, nvcc, compilateur, disque et RAM. T4 n'a pas BF16 natif : TripoSG
FP16 et SF3D FP32, comme le worker existant. Les minima VRAM ne garantissent pas
l'absence d'OOM. Aucun changement du noyau Colab ou du venv local DressMe.
'''
            else:
                s=s.replace('V5/V9/V11 et V9 visible','V9 visible_harmonized').replace('Les sept','Les deux').replace('sept images','deux images')
        elif s.startswith('from pathlib import Path'):
            s=s.replace("ASSET_ZIP = DRIVE/'bo1_aya_gpu_pilot/bo1_aya_pilot_reference_assets.zip'","ASSET_ZIP = DRIVE/'bo1_aya_gpu_pilot/bo1_aya_colab_products_assets.zip'")
            s=s.replace("CATEGORIES = ['bag','dress','lipstick','shoe','perfume','glasses','necklace']","CATEGORIES = ['bag','lipstick']")
            s=s.replace("MASK_CHOICES = {category:'u2net' for category in CATEGORIES}","MASK_CHOICES = {category:'frozen_v9' for category in CATEGORIES}")
            s='\n'.join(line for line in s.splitlines() if not line.startswith(('PHOTO_ROOT =','U2NET =')))
            s=s.replace('visually inspecting all fourteen masks','visually inspecting both prepared inputs')
            s=s.replace('# No automatic preference for BiRefNet.', '# Inputs are frozen V9 photographs.')
        elif s.startswith('EXPECTED_BUNDLE_SHA256'):
            cut=s.index('    photo=PHOTO_ROOT')
            s=s[:cut]+s[cut:].replace('photo=PHOTO_ROOT', 'photo=BUNDLE',1)
            s='\n'.join(line for line in s.splitlines() if 'if not U2NET.is_file()' not in line and "print('Seven original" not in line)+'\nPHOTO_ROOT=BUNDLE\nprint("Two prepared-photo hashes and current V9 GLBs checked")\n'
        elif s.startswith('LICENSE_URLS='):
            s='\n'.join(line for line in s.splitlines() if "'birefnet':" not in line)
            s+=r'''
import re
nvcc=subprocess.check_output(['nvcc','--version'],text=True)
match=re.search(r'release (\d+)\.',nvcc)
if not match or int(match.group(1))!=12:
    raise RuntimeError('This recipe uses CUDA 12.4 Torch wheels; select a Colab runtime with CUDA 12 toolkit. No incompatible native build attempted.')
'''
        elif 'def command(' in s:
            s=s.replace("['triposg','birefnet','sf3d']","['triposg','sf3d']").replace("['masks','triposg','sf3d','report']","['triposg','sf3d','report']")
            s='\n'.join(line for line in s.splitlines() if "command([ENVS['masks']" not in line)
            # Constraints prohibit accidental resolver changes to the selected CUDA Torch.
            # Per-process PATH/VIRTUAL_ENV from the original generator are retained.
            s=s.replace("'PIP_CACHE_DIR':str(TOOLS/'pip_cache'),'MAX_JOBS':'2'", "'PIP_CACHE_DIR':str(TOOLS/'pip_cache'),'MAX_JOBS':'2','TORCH_CUDA_ARCH_LIST':'7.5;8.0;8.6;8.9;9.0'")
            s=s.replace("'MAX_JOBS':'2','TORCH_CUDA_ARCH_LIST':'7.5;8.0;8.6;8.9;9.0'", "'MAX_JOBS':'2','TORCH_CUDA_ARCH_LIST':subprocess.check_output(['nvidia-smi','--query-gpu=compute_cap','--format=csv,noheader'],text=True).strip().splitlines()[0]")
            s=s.replace("        process_env['VIRTUAL_ENV']=str(executable.parent.parent)", "        process_env['VIRTUAL_ENV']=str(executable.parent.parent)\n        process_env['PIP_CONSTRAINT']=str(CONSTRAINTS)")
            s=s.replace("command([UV,'python','install','3.10']", "CONSTRAINTS=TOOLS/'bo1_aya_constraints.txt'\nCONSTRAINTS.write_text('torch==2.5.1\\ntorchvision==0.20.1\\nnumpy==1.26.4\\n')\ncommand([UV,'python','install','3.10']")
        elif 'def save_config' in s:
            s=s.replace("for name in ['masks','triposg','sf3d']:","for name in ['triposg','sf3d']:")
            s=s.replace("ENVS['masks' if stage=='prepare' else stage]","ENVS[stage]")
            s=s.replace("'u2net_path':str(U2NET),",'')
        elif s.strip()=="worker('masks',strict=True)":
            continue
        elif s.startswith('from IPython.display import display, HTML'):
            s='''from IPython.display import display, HTML
cards=[]
for item in manifest['items']:
    encoded=base64.b64encode((BUNDLE/item['photo_relative']).read_bytes()).decode()
    cards.append('<h3>'+item['category']+'</h3><img width="320" style="background:#888" src="data:image/png;base64,'+encoded+'">')
display(HTML(''.join(cards)))
'''
        elif 'worker(\'prepare\',strict=True)' in s:
            s='''# Explicit input review only; never a reconstruction/quality approval.
MASKS_REVIEWED=False
if not MASKS_REVIEWED:raise RuntimeError('Inspect the two photos, then set MASKS_REVIEWED=True')
prep={}
for item in manifest['items']:
    category=item['category'];src=BUNDLE/item['photo_relative']
    dest=RUN/category/'input';dest.mkdir(parents=True,exist_ok=True)
    target=dest/'bo1_aya_common_rgba.png'
    if target.exists() and file_sha(target)!=item['source_sha256']:raise RuntimeError('Input changed; new RUN_ID required')
    shutil.copy2(src,target)
    prep[category]={'mask':'frozen_v9','input_sha256':file_sha(target),'source_sha256':item['source_sha256'],
        'original_photo_sha256':item['original_photo_sha256'],'transform':'existing V9 segmentation/.85 framing; no new transform',
        'human_mask_reviewed':True,'baseline_mask_changed':False}
(RUN/'bo1_aya_preparation.json').write_text(json.dumps(prep,indent=2))
CFG['masks_reviewed']=True;save_config();backup()
'''
        cell['source']=(s.rstrip()+'\n').splitlines(True)
        if cell['cell_type']=='code':ast.parse(s,feature_version=(3,10))
        cells.append(cell)
    notebook['cells']=cells
    notebook['metadata'].update(bo1_runtime='colab-gpu-products',bo1_gpu_executed=False,
        bo1_windows_notebook_sha256=before,bo1_prepared_inputs=True)
    notebook['metadata']['colab']['name']=NOTEBOOK.name
    NOTEBOOK.write_text(json.dumps(notebook,indent=1,ensure_ascii=False),encoding='utf-8')
    assert previous.sha(WINDOWS)==before
    print('Distinct Colab notebook:',NOTEBOOK,'cells:',len(cells),'Windows unchanged:',before)


if __name__=='__main__':build()
