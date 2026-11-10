"""Local V9 inference; no downloads, training or demo fallback."""
import argparse
import os
from pathlib import Path

if __name__ == '__main__':
    parser = argparse.ArgumentParser()
    parser.add_argument('--image', type=Path, required=True)
    parser.add_argument('--output', type=Path, required=True)
    parser.add_argument('--device', choices=['cpu', 'cuda'], default='cpu')
    args = parser.parse_args()
    os.environ.update(BO1_3D_DEVICE=args.device, BO1_3D_ALLOW_CPU='1',
                      HF_HUB_OFFLINE='1', TRANSFORMERS_OFFLINE='1')
    import sys
    from importlib.util import find_spec
    if find_spec('torchmcubes') is None and sys.platform == 'win32' and sys.version_info[:2] == (3, 12):
        sys.path.insert(0, str(Path(__file__).resolve().parent / 'dependencies/bo1_aya_native_cpu'))
    import torch
    torch.set_num_threads(6)
    from ai.bo1_aya.bo1_aya_v9_service import BO1AyaV9Service
    args.output.parent.mkdir(parents=True, exist_ok=True)
    service = BO1AyaV9Service()
    try:
        service.reconstruct_3d(args.image, args.output, progress=lambda s: print(s, flush=True))
    finally:
        service.close()
