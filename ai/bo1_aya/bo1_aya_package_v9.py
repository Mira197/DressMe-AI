"""Build a portable V9 bundle only from a verified real-inference result."""
import argparse
from hashlib import sha256
from importlib.metadata import version
from importlib.util import find_spec
import json
from pathlib import Path
import shutil
import zipfile
import zlib

from ai.bo1_aya.bo1_aya_3d_studio_service import BO1_ROOT, FULL_EXPORT_DIR, validate_glb
from ai.bo1_aya.bo1_aya_v9_service import V7, V9G, V7_SHA, V9G_SHA


def digest(path):
    result = sha256()
    with path.open('rb') as stream:
        for chunk in iter(lambda: stream.read(1024*1024), b''):
            result.update(chunk)
    return result.hexdigest()


def add_native_dependency(target):
    """Bundle the already-built CPU extension, never build/install/download it."""
    native = target / 'dependencies/bo1_aya_native_cpu'
    native.mkdir(parents=True, exist_ok=True)
    wrapper = Path(find_spec('torchmcubes').origin).parent
    shutil.copytree(wrapper, native / 'torchmcubes', dirs_exist_ok=True,
                    ignore=shutil.ignore_patterns('__pycache__', '*.pyc'))
    shutil.copy2(find_spec('torchmcubes_module').origin, native)
    license_path = BO1_ROOT / '.cache/bo1_aya_cpu_setup/bo1_aya_torchmcubes_source/LICENSE'
    shutil.copy2(license_path, native / 'LICENSE')


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--validation', type=Path, required=True)
    args = parser.parse_args()
    validation = args.validation.resolve()
    if not validation.is_relative_to(BO1_ROOT):
        parser.error('Validation must be inside BO1')
    report = json.loads(validation.read_text(encoding='utf-8'))
    glb = validation.with_name(validation.name.removesuffix('_v9_provenance.json') + '.glb')
    validate_glb(glb)
    if not (report.get('real_inference') is True and report.get('model') == 'triposr-v9'
            and report.get('v7_sha256') == V7_SHA and report.get('v9g_sha256') == V9G_SHA
            and report.get('glb_sha256') == digest(glb)
            and report['glb_sha256'] != '2ae670db6103df16857f37ce0dbf120d6ec332f1ea837cf2e36fd4fcd5e280a4'):
        parser.error('No verified real V9 inference evidence')
    if digest(V7) != V7_SHA or digest(V9G) != V9G_SHA:
        parser.error('Original checkpoints no longer match the validation')
    import trimesh
    scene = trimesh.load(glb, force='scene', process=False)
    if not all(getattr(g.visual, 'uv', None) is not None and
               getattr(g.visual.material, 'baseColorTexture', None) is not None for g in scene.geometry.values()):
        parser.error('Validated output has no embedded UV texture')
    target = BO1_ROOT / 'bo1_aya_triposr_v9_full_deploy'
    archive = BO1_ROOT / 'bo1_aya_models/BO1_AYA_TRIPOSR_V9_FULL_DEPLOY.zip'
    if target.exists() or archive.exists():
        parser.error('Never overwrite an existing deployment or archive')
    # Disk is limited on this PC. Measure actual compression without creating
    # an archive, rather than assuming enough space or deleting user outputs.
    originals = [p for p in FULL_EXPORT_DIR.rglob('*') if p.is_file() and '__pycache__' not in p.parts]
    originals += [V7, V9G, BO1_ROOT / 'bo1_aya_models/bo1_aya_u2net.onnx']
    raw_bytes = sum(p.stat().st_size for p in originals)
    compressed_bytes = 0
    for path in originals:
        compressor = zlib.compressobj(1, zlib.DEFLATED, -15)
        with path.open('rb') as stream:
            for block in iter(lambda: stream.read(1024*1024), b''):
                compressed_bytes += len(compressor.compress(block))
        compressed_bytes += len(compressor.flush())
    needed = raw_bytes + compressed_bytes + 256 * 1024**2 + 10 * 1024**2
    print(f'Disk budget: raw={raw_bytes}, compressed={compressed_bytes}, required with reserve={needed}', flush=True)
    if shutil.disk_usage(BO1_ROOT).free < needed:
        parser.error('Insufficient disk space for both verified bundle and ZIP plus 256 MiB reserve; free space without deleting model/data files')
    local = target / 'ai/bo1_aya'
    local.mkdir(parents=True)
    for name in ['bo1_aya_v9_service.py', 'bo1_aya_v9_texturing.py',
                 'bo1_aya_3d_studio_service.py', 'bo1_aya_triposr_compat.py']:
        shutil.copy2(BO1_ROOT / name, local / name)
    base = local / 'bo1_aya_models/bo1_aya_triposr_v5_full_deploy'
    shutil.copytree(FULL_EXPORT_DIR, base, ignore=shutil.ignore_patterns('__pycache__', '*.pyc'))
    for original, relative in [(V7, 'bo1_aya_models/bo1_aya_v7_best.pt'),
        (V9G, 'bo1_aya_models/BO1_AYA_V9X_PIPELINE_RECOVERY/checkpoints/V9G/bo1_aya_v9g_best.pt'),
        (BO1_ROOT / 'bo1_aya_models/bo1_aya_u2net.onnx', 'bo1_aya_models/bo1_aya_u2net.onnx')]:
        destination = local / relative
        destination.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(original, destination)
    entry = '''"""Local V9 inference; no downloads, training or demo fallback."""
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
'''
    (target / 'inference.py').write_text(entry, encoding='utf-8')
    requirements = ['torch', 'torchvision', 'transformers', 'huggingface-hub', 'numpy', 'Pillow',
                    'scipy', 'trimesh', 'rembg', 'onnxruntime', 'omegaconf', 'einops',
                    'imageio', 'torchmcubes']
    (target / 'requirements.txt').write_text('\n'.join(f'{name}=={version(name)}' for name in requirements)+'\n')
    wheel_files = list((BO1_ROOT / '.cache/bo1_aya_cpu_setup').rglob('torchmcubes*.whl'))
    if wheel_files:
        wheels = target / 'dependencies'; wheels.mkdir()
        for wheel in wheel_files:
            shutil.copy2(wheel, wheels / wheel.name)
    add_native_dependency(target)
    (target / 'bo1_aya_verified_inference.json').write_text(json.dumps(report, indent=2), encoding='utf-8')
    config = {'engine': 'V7 + V9-G + V9-L/V9-N/V9-X', 'foreground_ratio': .85,
              'connectivity': 8, 'resolution': 128, 'density_threshold': 10,
              'depth_factor': report['depth_factor'], 'atlas_size': 2048,
              'front_sign': -1, 'side_threshold': .35, 'rear_texture': 'synthetic repeated photo patch',
              'base_note': 'V5 full state supplies original frozen TSR modules; block15 and every V5-trained post_processor/decoder tensor replaced strictly by V7 then V9-G.'}
    (target / 'bo1_aya_config.json').write_text(json.dumps(config, indent=2), encoding='utf-8')
    (target / 'README.md').write_text('''# BO1 Aya — real V9 full deployment

Verified on Windows, Python 3.12.10 / PyTorch 2.8.0 CPU / Transformers 5.19.0.
No inference downloads. No retraining. V7 and V9-G bytes are hash-pinned.

Run from this folder using the BO1 interpreter with existing dependencies:

    python inference.py --image C:/photos/shirt.png --output C:/outputs/new-shirt.glb --device cpu

The output must not exist. Original mesh, segmented photo, processed input,
UV atlas and provenance remain beside the output. Do not put private inputs
or generated GLBs in Git. No SQLite, Qdrant, LangGraph or Groq is required.

The model/ folder inside the historical V5 export is a local carrier of the
original frozen TSR components, not a V7 replacement. Before inference the
loader replaces block15, post_processor and decoder with exact V7 tensors,
then replaces decoder with V9-G, all strict=True. The unchanged export also
supplies architecture and DINO configuration. Its V5 README/metadata describes
that historical carrier, not the final V9 engine.

The UV algorithm is extracted from notebook cell 112. The visible front is
photographic; sides and rear repeat a synthetic patch. This is not recovered
back-view truth or physically correct cloth. Segmentation keeps only the
largest connected component: disconnected accessories may be lost. Projection
and orientation constants are garment-specific and need visual checking.

requirements.txt records tested versions, not an automatic installation step.
torchmcubes is native. The existing compiled Windows CPython 3.12 CPU extension
and its Python wrapper are included in dependencies/bo1_aya_native_cpu, not a
wheel. Use only with compatible Windows/PyTorch 2.8.0 ABI. Other OS/Python
environments must build the original torchmcubes dependency, not download a
different V9 checkpoint. GPU execution has not been verified in this package.
Do not replace global dependencies blindly. Keep the original TSR license.

The validation report is from a new white-shirt photograph, not the floral
reference. It establishes functional reconstruction/export, not general
geometric accuracy. No reference GLB or photograph is included as a fallback.
''', encoding='utf-8')
    files = sorted(path for path in target.rglob('*') if path.is_file())
    manifest = [{'path': p.relative_to(target).as_posix(), 'bytes': p.stat().st_size, 'sha256': digest(p)} for p in files]
    (target / 'bo1_aya_manifest.json').write_text(json.dumps(manifest, indent=2), encoding='utf-8')
    with zipfile.ZipFile(archive, 'x', compression=zipfile.ZIP_DEFLATED, compresslevel=1, allowZip64=True) as bundle:
        for path in sorted(target.rglob('*')):
            if path.is_file():
                bundle.write(path, target.name + '/' + path.relative_to(target).as_posix())
    with zipfile.ZipFile(archive) as bundle:
        bad = bundle.testzip()
        if bad:
            raise ValueError('Archive CRC verification failed: ' + bad)
    print(json.dumps({'directory': str(target), 'zip': str(archive), 'zip_bytes': archive.stat().st_size,
                      'zip_sha256': digest(archive), 'file_count': len(manifest)+1}), flush=True)


if __name__ == '__main__':
    main()
