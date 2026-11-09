"""Three NEW real V9 service inferences, with Drive weights left in place."""
from pathlib import Path
import sys
sys.dont_write_bytecode = True
sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
import os
os.environ.update(HF_HUB_OFFLINE='1', TRANSFORMERS_OFFLINE='1',
                  BO1_3D_DEVICE='cpu', BO1_3D_ALLOW_CPU='1')
import json
import hashlib
import uuid
import torch
from ai.bo1_aya.bo1_aya_v9_service import BO1AyaV9Service


def digest(path):
    h=hashlib.sha256()
    with Path(path).open('rb') as stream:
        for block in iter(lambda:stream.read(4*1024*1024),b''):h.update(block)
    return h.hexdigest()


def main():
    root=Path(__file__).resolve().parent
    drive=Path(r'G:\Mon Drive')
    models=drive/'bo1_aya_v10_workspace/ai/bo1_aya/bo1_aya_models'
    v7=models/'bo1_aya_v7_best.pt'
    v9g=models/'BO1_AYA_V9X_PIPELINE_RECOVERY/checkpoints/V9G/bo1_aya_v9g_best.pt'
    full=models/'bo1_aya_triposr_v5_full_deploy'
    u2net=models/'bo1_aya_u2net.onnx'
    v11=drive/'bo1_aya_v11c_real_dataset/v11i_finetuning/v11_best_experimental.pt'
    protected=[full/'model/model.ckpt',v7,v9g,v11,u2net]
    hashes={str(path):digest(path) for path in protected}
    os.environ['BO1_3D_REMBG_MODEL']=str(u2net)
    torch.set_num_threads(6)
    output=root/'outputs'/('bo1_aya_visible_uv_real_'+uuid.uuid4().hex[:12])
    output.mkdir(exist_ok=False)
    service=BO1AyaV9Service(full_export=full,v7=v7,v9g=v9g,texture_strategy='visible_plus_x')
    records={}
    try:
        for category,name in [('bag','04_Capture_d_cran_2026-10-28_122305'),
                              ('dress','02_Capture_d_cran_2026-10-28_122404'),
                              ('lipstick','06_Capture_d_cran_2026-10-28_122058')]:
            source=drive/'bo1_aya_v10a_comparison'/name/'original.png'
            folder=output/category;folder.mkdir()
            glb=folder/'bo1_aya_model.glb'
            print('REAL SERVICE INFERENCE',category,output,flush=True)
            try:
                service.reconstruct_3d(source,glb,progress=lambda s:print(category,s,flush=True))
                records[category]=json.loads(glb.with_name(glb.stem+'_v9_provenance.json').read_text(encoding='utf-8'))
                records[category]['path']=str(glb)
            except Exception as exc:
                records[category]={'status':'failed','error':type(exc).__name__+': '+str(exc)}
            (output/'bo1_aya_results.json').write_text(json.dumps(records,indent=2),encoding='utf-8')
    finally:
        service.close()
    after={str(path):digest(path) for path in protected}
    assert hashes==after,'Protected checkpoint changed'
    (output/'bo1_aya_weights_unchanged.json').write_text(json.dumps(hashes,indent=2),encoding='utf-8')
    print('REAL_SERVICE_RESULTS',output,flush=True)
    if any(row.get('status')=='failed' for row in records.values()):raise SystemExit('An inference failed')


if __name__=='__main__':main()
