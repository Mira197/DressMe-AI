"""BO1 startup configuration for restored Windows CPU assets; no model fallback."""
import os
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
os.chdir(ROOT)
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / 'ai/bo1_aya/bo1_aya_triposr_v9_full_deploy/dependencies/bo1_aya_native_cpu'))

from ai.bo1_aya.bo1_aya_env import load_bo1_root_env
load_bo1_root_env()
os.environ.update(BO1_ENABLE_DEV_API='1', BO1_3D_ENGINE='v9', BO1_3D_MODE='local',
                  BO1_3D_DEVICE='cpu', BO1_3D_ALLOW_CPU='1',
                  HF_HUB_OFFLINE='1', TRANSFORMERS_OFFLINE='1')
os.environ.setdefault('BO1_V9_TEXTURE_STRATEGY', 'material_aware')

if __name__ == '__main__':
    from copy import deepcopy
    from dotenv import dotenv_values
    import torch
    import uvicorn
    from uvicorn.config import LOGGING_CONFIG
    from ai.bo1_aya.bo1_aya_api import create_app
    from ai.bo1_aya.bo1_aya_config import BO1Settings
    from ai.bo1_aya.bo1_aya_env import REPOSITORY_ENV

    torch.set_num_threads(6)
    # Separate new-PC storage: never migrate or import an original wardrobe.
    storage = ROOT / 'ai/bo1_aya/.cache/bo1_aya_new_pc_verified_20261110'
    print(f'BO1 CPU/V9; separate new-PC storage: {storage}', flush=True)
    values = dotenv_values(REPOSITORY_ENV, interpolate=False)
    key = os.environ.get('BO1_GROQ_API_KEY') or os.environ.get('GROQ_API_KEY')
    print(f'BO1 env={REPOSITORY_ENV}; Groq model={BO1Settings().groq_model}; '
          f'key_present={bool(key)}; key_matches_root_env='
          f'{bool(key) and key in (values.get("BO1_GROQ_API_KEY"), values.get("GROQ_API_KEY"))}', flush=True)
    log_config = deepcopy(LOGGING_CONFIG)
    log_config['loggers']['ai.bo1_aya.bo1_aya_agent'] = {
        'handlers': ['default'], 'level': 'INFO', 'propagate': False,
    }
    uvicorn.run(create_app(root=storage), host='127.0.0.1', port=8761, workers=1,
                access_log=False, log_config=log_config)
