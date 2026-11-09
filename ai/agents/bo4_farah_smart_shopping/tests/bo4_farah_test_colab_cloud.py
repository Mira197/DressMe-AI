"""Synthetic, offline Colab orchestration tests. No real downloads or GPU runs."""
import copy
import json
import random
from pathlib import Path
import numpy as np
import pytest
import torch
from ai.agents.bo4_farah_smart_shopping.data import bo4_farah_colab_cloud as cloud
ROOT=Path(__file__).resolve().parents[1]

@pytest.fixture
def tmp_path():
    # Keep generated synthetic state inside BO4; do not depend on shared Windows temp.
    import uuid
    path=ROOT/'bo4_farah_tmp'/uuid.uuid4().hex[:8]
    path.mkdir(parents=True)
    return path

def manifest():
    value=json.loads((ROOT/'evaluation/bo4_farah_colab_download_manifest.json').read_text())
    for entry in value['dataset_files']+value['clip_files']:
        entry.update(bytes=1,sha256=__import__('hashlib').sha256(b'x').hexdigest())
    return value

def test_download_requires_explicit_consent_and_content_scope(tmp_path):
    with pytest.raises(ValueError,match='approval'):cloud.download_files(tmp_path,manifest())
    with pytest.raises(ValueError,match='/content'):cloud.content_path(tmp_path)
    with pytest.raises(ValueError):cloud.content_path('/content/drive/MyDrive/bo4_farah_data')

def test_only_pinned_allowlist_and_no_credential_persistence(tmp_path,monkeypatch):
    monkeypatch.setattr(cloud,'content_path',lambda p:Path(p))
    calls=[];cache=tmp_path/'bo4_farah_cached';cache.write_bytes(b'x')
    def fake(**kwargs):calls.append(kwargs);return str(cache)
    m=manifest()
    cloud.download_files(tmp_path,m,approved=True,token_getter=lambda:'SYNTHETIC_TEST_SECRET',downloader=fake)
    assert len(calls)==22 and all(c['revision'] in (cloud.DATA_REVISION,cloud.CLIP_REVISION) for c in calls)
    cloud.download_files(tmp_path,m,approved=True,token_getter=lambda:'SYNTHETIC_TEST_SECRET',downloader=fake)
    assert len(calls)==22
    assert all(b'SYNTHETIC_TEST_SECRET' not in p.read_bytes() for p in tmp_path.rglob('*') if p.is_file())
    m['dataset_files'][0]['source_path']='unapproved.json'
    with pytest.raises(ValueError,match='file list'):cloud.download_files(tmp_path,m,approved=True,token_getter=lambda:'secret',downloader=fake)

def test_download_errors_redacted_and_corruption_rejected(tmp_path,monkeypatch):
    monkeypatch.setattr(cloud,'content_path',lambda p:Path(p))
    def failure(**kwargs):raise RuntimeError('SYNTHETIC_TEST_SECRET')
    with pytest.raises(RuntimeError,match='HF_DOWNLOAD_FAILED') as error:
        cloud.download_files(tmp_path,manifest(),approved=True,token_getter=lambda:'SYNTHETIC_TEST_SECRET',downloader=failure)
    assert 'SYNTHETIC_TEST_SECRET' not in str(error.value)
    cache=tmp_path/'bo4_farah_bad';cache.write_bytes(b'y')
    with pytest.raises(ValueError,match='integrity'):
        cloud.download_files(tmp_path,manifest(),approved=True,token_getter=lambda:'secret',downloader=lambda **kwargs:cache)

def test_budget_and_output_confinement(tmp_path):
    source=tmp_path/'bo4_farah_source';source.write_bytes(b'abc')
    run=tmp_path/'bo4_farah_run'
    with pytest.raises(ValueError,match='budget'):cloud.persist_file(source,run/'bo4_farah_result',run_root=run,budget=2)
    with pytest.raises(ValueError,match='escapes'):cloud.persist_file(source,tmp_path/'bo4_farah_escape',run_root=run)
    cloud.persist_file(source,run/'bo4_farah_result',run_root=run)
    cloud.persist_file(source,run/'bo4_farah_result',run_root=run)
    assert (run/'bo4_farah_result').read_bytes()==b'abc'

def test_safe_checkpoint_rng_optimizer_resume_and_tamper(tmp_path):
    random.seed(7);np.random.seed(7);torch.manual_seed(7)
    model=torch.nn.Linear(2,1);optimizer=torch.optim.AdamW(model.parameters(),lr=0.01)
    def step(m,o):
        o.zero_grad();loss=m(torch.ones(1,2)).square().sum();loss.backward();o.step()
    step(model,optimizer)
    state={'model':model.state_dict(),'optimizer':optimizer.state_dict(),'next_epoch':1,'config':{'seed':7},'history':[1.0]}
    cloud.save_checkpoint(tmp_path,state,'synthetic_signature')
    expected=(random.random(),np.random.rand(),torch.rand(2))
    step(model,optimizer);expected_weights=copy.deepcopy(model.state_dict())
    restored=cloud.load_checkpoint(tmp_path,'synthetic_signature')
    actual=(random.random(),np.random.rand(),torch.rand(2))
    assert expected[0]==actual[0] and expected[1]==actual[1] and torch.equal(expected[2],actual[2])
    other=torch.nn.Linear(2,1);other.load_state_dict(restored['model'])
    other_optimizer=torch.optim.AdamW(other.parameters(),lr=0.01);other_optimizer.load_state_dict(restored['optimizer'])
    step(other,other_optimizer)
    assert all(torch.equal(expected_weights[k],other.state_dict()[k]) for k in expected_weights)
    assert restored['next_epoch']==1
    with pytest.raises(ValueError,match='mismatch'):cloud.load_checkpoint(tmp_path,'changed_signature')
    for p in tmp_path.glob('*.safetensors'):p.write_bytes(b'corrupt')
    with pytest.raises(ValueError,match='corrupt'):cloud.load_checkpoint(tmp_path,'synthetic_signature')

def test_gpu_required_without_silent_cpu(monkeypatch):
    monkeypatch.setattr(torch.cuda,'is_available',lambda:False)
    with pytest.raises(RuntimeError,match='T4'):cloud.require_gpu()

def test_download_manifest_matches_available_local_sources():
    m=json.loads((ROOT/'evaluation/bo4_farah_colab_download_manifest.json').read_text())
    assert len(m['dataset_files'])==14 and len(m['clip_files'])==8
    assert sum(e['bytes'] for e in m['dataset_files'])==1613721350
    for entry in m['dataset_files']:
        source=ROOT/'data/bo4_farah_polyvore'/entry['local_name']
        assert source.stat().st_size==entry['bytes']
        assert cloud.digest(source)==entry['sha256']

def test_notebook_explicit_stages_and_persistent_test_boundary():
    n=json.loads((ROOT/'bo4_farah_colab_compatibility.ipynb').read_text(encoding='utf-8'))
    text='\n'.join(''.join(c['source']) for c in n['cells'])
    for flag in ['RUN_DOWNLOADS=False','RUN_EXTRACTION=False','RUN_TRAINING=False','RUN_VALIDATION=False','RUN_HELD_OUT_TEST=False']:
        assert flag in text
    assert "userdata.get('HF_TOKEN')" in text and 'login(' not in text
    assert 'load_checkpoint(checkpoint_root,signature)' in text
    assert "test_marker=DRIVE_RUN/" in text
    assert 'hf_token =' not in text

@pytest.mark.parametrize('status,expected',[(401,'HF_AUTHENTICATION_FAILED'),(403,'HF_ACCESS_NOT_GRANTED'),(429,'HF_RATE_LIMIT')])
def test_provider_http_errors_are_bounded(tmp_path,monkeypatch,status,expected):
    from types import SimpleNamespace
    monkeypatch.setattr(cloud,'content_path',lambda p:Path(p))
    class Failure(Exception):response=SimpleNamespace(status_code=status)
    def fake(**kwargs):raise Failure('SYNTHETIC_SECRET_MUST_NOT_APPEAR')
    with pytest.raises(RuntimeError,match=expected) as error:
        cloud.download_files(tmp_path,manifest(),approved=True,token_getter=lambda:'SYNTHETIC_SECRET_MUST_NOT_APPEAR',downloader=fake)
    assert 'SYNTHETIC_SECRET' not in str(error.value)

def test_incomplete_checkpoint_generation_keeps_committed_pointer(tmp_path):
    cloud.save_checkpoint(tmp_path,{'next_epoch':1},'synthetic')
    (tmp_path/'bo4_farah_checkpoint_orphan.json').write_text('{incomplete')
    assert cloud.load_checkpoint(tmp_path,'synthetic')['next_epoch']==1

def test_code_package_is_small_allowlisted_and_current():
    import zipfile
    archive=ROOT/'bo4_farah_colab_package.zip'
    n=json.loads((ROOT/'bo4_farah_colab_compatibility.ipynb').read_text(encoding='utf-8'))
    first=next(''.join(c['source']) for c in n['cells'] if c['cell_type']=='code')
    assert "PACKAGE_SHA256='"+cloud.digest(archive)+"'" in first
    assert archive.stat().st_size<100_000
    with zipfile.ZipFile(archive) as z:
        for name in z.namelist():
            assert Path(name).name.startswith('bo4_farah_')
            assert name.endswith(('.py','.json','.md'))
            relative=Path(name).relative_to('ai/agents/bo4_farah_smart_shopping')
            assert z.read(name)==(ROOT/relative).read_bytes()

def test_setup_cell_with_simulated_colab_mount_no_download(tmp_path,monkeypatch):
    import shutil,sys
    from types import SimpleNamespace,ModuleType
    base=tmp_path/'bo4_farah_drive';base.mkdir()
    shutil.copyfile(ROOT/'bo4_farah_colab_package.zip',base/'bo4_farah_colab_package.zip')
    mounts=[];module=ModuleType('google.colab');module.drive=SimpleNamespace(mount=lambda path:mounts.append(path))
    monkeypatch.setitem(sys.modules,'google.colab',module)
    monkeypatch.setattr(sys,'path',sys.path.copy())
    for key in ['CUBLAS_WORKSPACE_CONFIG','HF_HUB_DISABLE_TELEMETRY','HF_HUB_DISABLE_IMPLICIT_TOKEN','HF_HUB_VERBOSITY','LANGSMITH_TRACING','LANGCHAIN_TRACING_V2']:
        monkeypatch.setenv(key,'')
    n=json.loads((ROOT/'bo4_farah_colab_compatibility.ipynb').read_text(encoding='utf-8'))
    first=next(''.join(c['source']) for c in n['cells'] if c['cell_type']=='code')
    first=first.replace("Path('/content/drive/MyDrive/DressMe_BO4_Colab')",'Path('+repr(str(base))+')')
    first=first.replace("Path('/content/bo4_farah_colab_runtime')",'Path('+repr(str(tmp_path/'bo4_farah_runtime'))+')')
    scope={};exec(compile(first,'bo4_farah_colab_setup_smoke','exec'),scope)
    assert mounts==['/content/drive'] and scope['PREFLIGHT_OK'] is False and scope['RUN_TRAINING'] is False
    assert not scope['DATA_ROOT'].exists() and not scope['CLIP_SNAPSHOT'].exists()
