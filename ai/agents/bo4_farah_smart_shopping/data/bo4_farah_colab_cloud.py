"""Opt-in Colab preparation and safe epoch-boundary recovery; no import side effects.

No credentials are persisted. Dataset/model bytes stay below /content. Checkpoints
use safetensors + typed JSON, never pickle. Drive quota is a user-declared budget,
not a claim that the mounted filesystem reports Google account quota accurately.
"""
from pathlib import Path
import hashlib
import json
import os
import random
import shutil
import uuid

DATA_REVISION = '22cc0c748c293a598e1df561a76abe96273cb76a'
CLIP_REVISION = '3d74acf9a28c67741b2f4f2ea7635f0aaf6f0268'
DATA_PATHS = {'categories.csv', 'polyvore_item_metadata.json',
              'data/disjoint/train.parquet', 'data/disjoint/validation.parquet', 'data/disjoint/test.parquet'} | {
    'disjoint/'+stem+suffix for stem in ('train','valid','test')
    for suffix in ('.json',)
} | {'disjoint/'+prefix+split+suffix for split in ('train','valid','test')
     for prefix,suffix in (('fill_in_blank_','.json'),('compatibility_','.txt'))}
CLIP_PATHS = {'config.json','preprocessor_config.json','pytorch_model.bin','merges.txt',
              'special_tokens_map.json','tokenizer.json','tokenizer_config.json','vocab.json'}


def digest(path):
    with Path(path).open('rb') as stream:
        return hashlib.file_digest(stream, 'sha256').hexdigest()


def fingerprint(value):
    return hashlib.sha256(json.dumps(value, sort_keys=True, separators=(',', ':')).encode()).hexdigest()


def content_path(path):
    path = Path(path).resolve()
    if not path.is_relative_to(Path('/content')) or path.is_relative_to(Path('/content/drive')):
        raise ValueError('Downloads must remain on temporary /content storage, outside Drive')
    return path


def download_files(root, manifest, *, approved=False, token_getter=None, downloader=None):
    """One explicit stage: exact allowlist, size/hash validation, cache reuse.

    The downloader gets the credential only as an explicit SDK argument. Errors
    are replaced by bounded codes, never printed with request/credential details.
    """
    if not approved:
        raise ValueError('Explicit download stage approval required')
    root = content_path(root)
    if manifest['dataset_revision'] != DATA_REVISION or manifest['clip_revision'] != CLIP_REVISION:
        raise ValueError('Unapproved revision')
    if len(manifest['dataset_files']) != 14 or len(manifest['clip_files']) != 8:
        raise ValueError('Unexpected audited file count')
    if {e['source_path'] for e in manifest['dataset_files']} != DATA_PATHS or {e['source_path'] for e in manifest['clip_files']} != CLIP_PATHS:
        raise ValueError('Unapproved download file list')
    root.mkdir(parents=True, exist_ok=True)
    required_bytes = sum(e['bytes'] for group in ('dataset_files','clip_files') for e in manifest[group])
    # Conservative disk requirement includes a spare download/feature-work margin.
    if shutil.disk_usage(root).free < required_bytes + 1_000_000_000:
        raise ValueError('Insufficient temporary /content disk space')
    if downloader is None:
        from huggingface_hub import hf_hub_download
        downloader = hf_hub_download
    # Read secret only when the stage is explicitly invoked. Never login/save it.
    try:
        token = token_getter() if token_getter else None
    except Exception:
        raise ValueError('HF_TOKEN secret missing or inaccessible') from None
    if not isinstance(token, str) or not token.strip():
        raise ValueError('HF_TOKEN secret missing or inaccessible')
    try:
        for group, repo, kind, revision, destination in (
            ('dataset_files', 'mvasil/polyvore-outfits', 'dataset', DATA_REVISION, root/'data/bo4_farah_polyvore'),
            ('clip_files', 'openai/clip-vit-base-patch32', 'model', CLIP_REVISION, root/'bo4_farah_models/bo4_farah_clip_snapshot'),
        ):
            destination.mkdir(parents=True, exist_ok=True)
            for entry in manifest[group]:
                name = entry['local_name']
                if Path(name).name != name or '/' in name or '\\' in name:
                    raise ValueError('Invalid destination filename')
                target = destination/name
                if target.exists():
                    if target.stat().st_size != entry['bytes'] or digest(target) != entry['sha256']:
                        raise ValueError('Existing local file integrity mismatch; refusing overwrite')
                    continue
                try:
                    source = Path(downloader(repo_id=repo, repo_type=kind, filename=entry['source_path'],
                        revision=revision, token=token, cache_dir=str(root/'bo4_farah_hf_cache'))).resolve()
                except Exception as error:
                    status = getattr(getattr(error, 'response', None), 'status_code', None)
                    code = {401:'HF_AUTHENTICATION_FAILED',403:'HF_ACCESS_NOT_GRANTED',404:'HF_PINNED_FILE_NOT_FOUND',429:'HF_RATE_LIMIT'}.get(status, 'HF_DOWNLOAD_FAILED')
                    raise RuntimeError(code) from None
                if not source.is_relative_to(root) or source.stat().st_size != entry['bytes'] or digest(source) != entry['sha256']:
                    raise ValueError('Downloaded file integrity mismatch')
                # Hard link retains original cache bytes and avoids a second large copy.
                os.link(source, target)
    finally:
        token = None
    return root/'data/bo4_farah_polyvore', root/'bo4_farah_models/bo4_farah_clip_snapshot'


def require_gpu():
    import torch
    if not torch.cuda.is_available():
        raise RuntimeError('GPU unavailable: select a Colab T4 GPU runtime and reconnect')
    return torch.device('cuda')


def check_budget(root, incoming_bytes=0, *, budget=2_920_000_000):
    root = Path(root)
    used = sum(p.stat().st_size for p in root.rglob('*') if p.is_file()) if root.exists() else 0
    if incoming_bytes < 0 or used + incoming_bytes > budget:
        raise ValueError('Declared private Drive storage budget exceeded; stop before writing')
    return {'used_bytes': used, 'planned_bytes': incoming_bytes, 'declared_budget_bytes': budget}


def persist_file(source, destination, *, run_root, budget=2_920_000_000):
    source, destination, run_root = Path(source), Path(destination), Path(run_root).resolve()
    if not destination.resolve().is_relative_to(run_root):
        raise ValueError('Output escapes private run directory')
    if not destination.name.startswith('bo4_farah_'):
        raise ValueError('Unapproved output name')
    if destination.is_file() and digest(source) == digest(destination):
        return
    check_budget(run_root, source.stat().st_size, budget=budget)
    destination.parent.mkdir(parents=True, exist_ok=True)
    temporary = destination.with_name(destination.name+'.'+uuid.uuid4().hex+'.tmp')
    shutil.copyfile(source, temporary)
    if digest(temporary) != digest(source):
        raise ValueError('Persistent output integrity mismatch')
    os.replace(temporary, destination)


def save_checkpoint(root, state, signature, *, budget=2_920_000_000):
    """Commit immutable tensor+JSON generation then latest pointer last.

    Recovery uses completed epochs. No loading executable pickle objects.
    """
    import numpy as np
    import torch
    from safetensors.torch import save_file
    tensors = {}

    def pack(value):
        if isinstance(value, torch.Tensor):
            key = 'tensor_'+str(len(tensors)); tensors[key] = value.detach().cpu().contiguous().clone()
            return {'tensor': key}
        if isinstance(value, np.ndarray):
            return {'array': pack(torch.from_numpy(value.copy())), 'dtype': str(value.dtype)}
        if isinstance(value, dict): return {'dict': [[pack(k), pack(v)] for k,v in value.items()]}
        if isinstance(value, tuple): return {'tuple': [pack(v) for v in value]}
        if isinstance(value, list): return {'list': [pack(v) for v in value]}
        if value is None or type(value) in (str, int, float, bool): return value
        raise ValueError('Unsupported checkpoint field')

    complete = {**state, 'python_rng': random.getstate(), 'numpy_rng': np.random.get_state(),
                'torch_rng': torch.get_rng_state(),
                'cuda_rng': torch.cuda.get_rng_state_all() if torch.cuda.is_available() else []}
    payload = pack(complete)
    root = Path(root); check_budget(root, sum(t.numel()*t.element_size() for t in tensors.values())+2_000_000, budget=budget)
    root.mkdir(parents=True, exist_ok=True)
    generation = 'bo4_farah_checkpoint_'+uuid.uuid4().hex
    weights = root/(generation+'.safetensors')
    save_file(tensors, str(weights))
    record = {'schema':'bo4_safe_checkpoint_v1','signature':signature,'weights':weights.name,
              'sha256':digest(weights),'state':payload}
    metadata = root/(generation+'.json'); metadata.write_text(json.dumps(record), encoding='utf-8')
    pointer = root/'bo4_farah_latest.json'
    temporary = root/('bo4_farah_latest_'+uuid.uuid4().hex+'.tmp')
    temporary.write_text(json.dumps({'metadata':metadata.name,'sha256':digest(metadata)}), encoding='utf-8')
    os.replace(temporary, pointer)
    return pointer


def load_checkpoint(root, signature):
    import numpy as np
    import torch
    from safetensors.torch import load_file
    root = Path(root); pointer = root/'bo4_farah_latest.json'
    if not pointer.exists(): return None
    link = json.loads(pointer.read_text(encoding='utf-8'))
    def child(name):
        if Path(name).name != name or not name.startswith('bo4_farah_'):raise ValueError('Invalid checkpoint reference')
        return root/name
    metadata = child(link['metadata'])
    if digest(metadata) != link['sha256']:raise ValueError('Checkpoint metadata corrupt')
    record = json.loads(metadata.read_text(encoding='utf-8'))
    if record['schema'] != 'bo4_safe_checkpoint_v1' or record['signature'] != signature:
        raise ValueError('Checkpoint configuration/environment/data mismatch; use a new run ID')
    weights = child(record['weights'])
    if digest(weights) != record['sha256']:raise ValueError('Checkpoint tensor file corrupt')
    # Detach from the memory-mapped file so checkpoint handles are not retained.
    tensors = {key:value.clone() for key,value in load_file(str(weights), device='cpu').items()}
    def unpack(value):
        if not isinstance(value, dict):return value
        if 'tensor' in value:return tensors[value['tensor']]
        if 'array' in value:return unpack(value['array']).numpy().astype(value['dtype'])
        if 'dict' in value:return {unpack(k):unpack(v) for k,v in value['dict']}
        if 'tuple' in value:return tuple(unpack(v) for v in value['tuple'])
        if 'list' in value:return [unpack(v) for v in value['list']]
        raise ValueError('Invalid checkpoint structure')
    state = unpack(record['state'])
    random.setstate(state.pop('python_rng')); np.random.set_state(state.pop('numpy_rng'))
    torch.set_rng_state(state.pop('torch_rng'))
    cuda = state.pop('cuda_rng')
    if cuda:
        if not torch.cuda.is_available() or len(cuda) != torch.cuda.device_count():
            raise ValueError('Resume GPU device configuration mismatch')
        torch.cuda.set_rng_state_all(cuda)
    return state
