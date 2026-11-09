"""Static/runtime plumbing checks only. Never execute GPU/install notebook cells."""
import ast
import base64
import json
from pathlib import Path
import shutil
import zipfile
from ai.bo1_aya.bo1_aya_prepare_colab_products import ROOT,NOTEBOOK,WINDOWS,ASSETS
from ai.bo1_aya.bo1_aya_prepare_colab_pilot import sha


def load():return json.loads(NOTEBOOK.read_text(encoding='utf-8'))


def test_separate_unexecuted_notebook_and_windows_preserved():
    n=load()
    assert NOTEBOOK!=WINDOWS and n['metadata']['bo1_runtime']=='colab-gpu-products'
    assert n['metadata']['bo1_gpu_executed'] is False
    assert sha(WINDOWS)==n['metadata']['bo1_windows_notebook_sha256']
    for cell in n['cells']:
        if cell['cell_type']=='code':
            ast.parse(''.join(cell['source']),feature_version=(3,10))
            assert cell['execution_count'] is None and cell['outputs']==[]


def test_original_worker_and_report_reused_byte_for_byte():
    s=next(''.join(c['source']) for c in load()['cells'] if ''.join(c['source']).startswith('EMBEDDED ='))
    for name,value in ast.literal_eval(ast.parse(s).body[0].value).items():
        assert base64.b64decode(value)==(ROOT/name).read_bytes()


def test_two_actual_prepared_photos_and_current_v9_hashes():
    with zipfile.ZipFile(ASSETS) as z:
        m=json.loads(z.read('bo1_aya_reference_manifest.json'))
        assert {r['category'] for r in m['items']}=={'bag','lipstick'}
        import hashlib
        assert not any(Path(x).suffix in {'.pt','.ckpt','.safetensors','.onnx'} for x in z.namelist())
        for item in m['items']:
            assert item['input_kind']=='actual_v9_prepared_rgba_not_original_upload'
            assert hashlib.sha256(z.read(item['photo_relative'])).hexdigest()==item['source_sha256']
            assert item['v9_texture_strategy']=='visible_harmonized'
            assert set(item['baselines'])=={'V9'}
            for row in item['baselines'].values():assert hashlib.sha256(z.read(row['path'])).hexdigest()==row['sha256']


def test_bundle_cell_executes_without_drive_models_or_downloads(tmp_path):
    source=next(''.join(c['source']) for c in load()['cells'] if ''.join(c['source']).startswith('EXPECTED_BUNDLE_SHA256'))
    env={'Path':Path,'RUN':tmp_path,'ASSET_ZIP':ASSETS,'CATEGORIES':['bag','lipstick'],
         'hashlib':__import__('hashlib'),'zipfile':zipfile,'json':json}
    exec(compile(source,'bundle-cell','exec'),env)
    assert len(env['manifest']['items'])==2
    # Execute only the reviewed-input copy stage; no model calls or new masking.
    prep=next(''.join(c['source']) for c in load()['cells'] if ''.join(c['source']).startswith('# Explicit input review'))
    env.update(shutil=shutil,CFG={},save_config=lambda:None,backup=lambda:None)
    exec(compile(prep.replace('MASKS_REVIEWED=False','MASKS_REVIEWED=True'),'prepare-cell','exec'),env)
    rows=json.loads((tmp_path/'bo1_aya_preparation.json').read_text())
    for item in env['manifest']['items']:
        assert rows[item['category']]['input_sha256']==item['source_sha256']
        assert rows[item['category']]['baseline_mask_changed'] is False


def test_gates_isolation_and_cell_order():
    cells=[''.join(c['source']) for c in load()['cells'] if c['cell_type']=='code']
    where=lambda text:next(i for i,s in enumerate(cells) if text in s)
    assert where('drive.mount')<where('EXPECTED_BUNDLE_SHA256')<where('LICENSE_URLS=')<where('def command(')<where('# Explicit input review')<where("worker('triposg')")<where("worker('sf3d')")
    install=cells[where('def command(')]
    assert "['triposg','sf3d','report']" in install
    assert 'PIP_CONSTRAINT' in install and 'CUDA_ARCH_LIST' in install
    assert 'MASKS_REVIEWED=False' in cells[where('# Explicit input review')]
    assert "os.environ.pop('HF_TOKEN'" in '\n'.join(cells)
    assert "worker('masks'" not in '\n'.join(cells)
