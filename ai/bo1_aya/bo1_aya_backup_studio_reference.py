"""Non-destructive Studio snapshot before switching to reference-only mode."""
from pathlib import Path
from datetime import datetime, timezone
import hashlib
import json
import shutil
import subprocess


def digest(path):
    result=hashlib.sha256()
    with path.open('rb') as stream:
        for chunk in iter(lambda: stream.read(1024**2),b''):
            result.update(chunk)
    return result.hexdigest()


def main():
    root=Path(__file__).resolve().parents[2]
    folder=root/'ai/bo1_aya/.cache'/('bo1_aya_studio_before_reference_'+datetime.now(timezone.utc).strftime('%Y%m%d_%H%M%S'))
    folder.mkdir(exist_ok=False)
    files=['frontend/src/components/bo1_aya/bo1_aya_FashionStudio3D.tsx',
           'frontend/src/components/bo1_aya/bo1_aya_studio3dPolicy.ts',
           'frontend/src/components/bo1_aya/bo1_aya_studio3d.test.mjs',
           'frontend/src/components/bo1_aya/bo1_aya_StudioShowroom.tsx',
           'frontend/src/components/bo1_aya/bo1_aya_FashionStudio3D.css',
           'ai/bo1_aya/bo1_aya_3d_remote_service.py','ai/bo1_aya/bo1_aya_3d_studio_api.py']
    manifest=[]
    for relative in files:
        source=root/relative;target=folder/relative;target.parent.mkdir(parents=True,exist_ok=True)
        shutil.copy2(source,target)
        assert digest(source)==digest(target)
        manifest.append({'path':relative,'sha256':digest(source)})
    preserved=['ai/bo1_aya/bo1_aya_models/bo1_aya_v7_best.pt',
        'ai/bo1_aya/bo1_aya_models/BO1_AYA_V9X_PIPELINE_RECOVERY/checkpoints/V9G/bo1_aya_v9g_best.pt',
        'ai/bo1_aya/bo1_aya_models/BO1_AYA_TRIPOSR_V9_FULL_DEPLOY.zip',
        'ai/bo1_aya/bo1_aya_models/BO1_AYA_COMPLETE_MODEL/v9x_final.glb',
        'ai/bo1_aya/bo1_aya_models/BO1_AYA_COMPLETE_MODEL/v9x_final_atlas.png']
    package=root/'ai/bo1_aya/bo1_aya_triposr_v9_full_deploy'
    preserved.extend(p.relative_to(root).as_posix() for p in package.rglob('*') if p.is_file())
    protected={relative:digest(root/relative) for relative in preserved}
    (folder/'bo1_aya_snapshot.json').write_text(json.dumps({'files':manifest,'preserved':protected},indent=2),encoding='utf-8')
    for name,args in [('bo1_aya_git_status.txt',['status','--short','--untracked-files=all']),
                      ('bo1_aya_git_diff.patch',['diff','--binary']),
                      ('bo1_aya_studio_git_history.txt',['log','--oneline','--all','--',*files[:3]])]:
        result=subprocess.run(['git',*args],cwd=root,capture_output=True)
        (folder/name).write_bytes(result.stdout)
    print(folder,flush=True)


if __name__=='__main__':main()
