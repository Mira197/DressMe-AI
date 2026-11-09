"""Explicit real V9 CPU inference on an existing authorized image; no real DB."""
import argparse
import json
import os
from pathlib import Path
from tempfile import mkdtemp


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--image', type=Path, required=True)
    args = parser.parse_args()
    os.environ.update(BO1_3D_ALLOW_CPU='1', BO1_3D_DEVICE='cpu',
                      HF_HUB_OFFLINE='1', TRANSFORMERS_OFFLINE='1')
    import torch
    torch.set_num_threads(6)
    from ai.bo1_aya.bo1_aya_v9_service import BO1AyaV9Service, BO1_ROOT
    folder = Path(mkdtemp(prefix='bo1_aya_v9_real_', dir=BO1_ROOT / '.cache'))
    service = BO1AyaV9Service()
    try:
        service.reconstruct_3d(args.image, folder / 'bo1_aya_v9.glb',
                               progress=lambda stage: print('STAGE', stage, flush=True))
        report = json.loads((folder / 'bo1_aya_v9_v9_provenance.json').read_text())
        assert report['glb_sha256'] != '2ae670db6103df16857f37ce0dbf120d6ec332f1ea837cf2e36fd4fcd5e280a4'
        print('REAL_RESULT', json.dumps(report), flush=True)
        print('OUTPUT', folder, flush=True)
    finally:
        service.close()


if __name__ == '__main__':
    main()
