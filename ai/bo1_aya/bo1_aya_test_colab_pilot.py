"""Static notebook and synthetic CPU tests. These do NOT validate GPU models."""
import ast
import base64
import hashlib
import json
from pathlib import Path
import zipfile
import numpy as np
from PIL import Image
import pytest
import trimesh
from ai.bo1_aya.bo1_aya_colab_pilot_worker import common_rgba,prepare,clean_error,export_check
from ai.bo1_aya.bo1_aya_colab_pilot_report import report

ROOT=Path(__file__).resolve().parent
NB=ROOT/'notebooks/bo1_aya_Colab_Alternative_3D_Pilot.ipynb'
ZIP=ROOT/'outputs/bo1_aya_colab_pilot_assets/bo1_aya_pilot_reference_assets.zip'


def notebook():return json.loads(NB.read_text(encoding='utf-8'))


def test_all_cells_compile_and_are_unexecuted():
    n=notebook();assert n['metadata']['accelerator']==('CPU' if n['metadata'].get('bo1_runtime')=='windows-local' else 'GPU')
    for cell in n['cells']:
        if cell['cell_type']=='code':
            ast.parse(''.join(cell['source']),feature_version=(3,10))
            assert cell['execution_count'] is None and cell['outputs']==[]


def test_embedded_workers_match_actual_files():
    if notebook()['metadata'].get('bo1_runtime')=='windows-local':
        for name,value in notebook()['metadata']['worker_sha256'].items():assert hashlib.sha256((ROOT/name).read_bytes()).hexdigest()==value
        return
    code=next(''.join(c['source']) for c in notebook()['cells'] if ''.join(c['source']).startswith('EMBEDDED ='))
    data=ast.literal_eval(ast.parse(code).body[0].value)
    for name,encoded in data.items():assert base64.b64decode(encoded)==(ROOT/name).read_bytes()


def test_asset_archive_has_seven_sources_no_checkpoint_and_verified_glbs():
    with zipfile.ZipFile(ZIP) as archive:
        manifest=json.loads(archive.read('bo1_aya_reference_manifest.json'))
        assert len(manifest['items'])==7
        assert not any(Path(p).suffix.lower() in ['.pt','.ckpt','.onnx','.safetensors'] for p in archive.namelist())
        for item in manifest['items']:
            assert set(item['baselines'])>={'V5','V9','V11'}
            for row in item['baselines'].values():assert hashlib.sha256(archive.read(row['path'])).hexdigest()==row['sha256']
    code=next(''.join(c['source']) for c in notebook()['cells'] if ''.join(c['source']).startswith('EXPECTED_BUNDLE_SHA256'))
    assert ast.literal_eval(ast.parse(code).body[0].value)==hashlib.sha256(ZIP.read_bytes()).hexdigest()


def test_cell_order_and_explicit_gates():
    if notebook()['metadata'].get('bo1_runtime')=='windows-local':
        cells=[c for c in notebook()['cells'] if c['cell_type']=='code']
        phases=[c['metadata']['bo1_local_phase'] for c in cells]
        assert phases.index('audit')<phases.index('installation')<phases.index('masks')<phases.index('report')
        source='\n'.join(''.join(c['source']) for c in cells)
        assert 'ALLOW_CPU_INSTALL=False' in source and 'google.colab' not in source and '/content/' not in source
        assert 'NOT INSTALLED / NOT RUN' in source
        return
    source=[''.join(c['source']) for c in notebook()['cells'] if c['cell_type']=='code']
    where=lambda text:next(i for i,s in enumerate(source) if text in s)
    assert where('drive.mount')<where('ASSET_ZIP =')<where('EXPECTED_BUNDLE_SHA256')<where('LICENSE_URLS=')<where('def command(')<where("worker('masks',strict=True)")<where("worker('prepare',strict=True)")<where("worker('triposg')")<where("worker('sf3d')")
    install=source[where('def command(')]
    assert install.index('if not (I_HAVE_REVIEWED_LICENSES')<install.index("'-m','pip','install'")
    assert 'MASKS_REVIEWED = False' in '\n'.join(source)
    assert "os.environ.pop('HF_TOKEN'" in '\n'.join(source)


def test_common_input_retains_disconnected_thin_parts_and_isotropic_dimensions():
    a=np.zeros((100,200,4),dtype=np.uint8);a[30:70,80:120]=[20,30,40,255];a[5:20,10:12]=[100,100,100,255]
    im,info=common_rgba(Image.fromarray(a),size=128)
    assert info['crop_xyxy']==(10,5,120,70)
    assert im.size==(128,128)
    assert info['scale']==pytest.approx(128*.85/110)
    assert np.asarray(im)[:,:,3].max()==255


def test_empty_mask_blocks_generation():
    with pytest.raises(ValueError):common_rgba(Image.new('RGBA',(32,32),(0,0,0,0)))


def test_frozen_preparation_cannot_change_masks(tmp_path):
    config={'run_root':str(tmp_path),'mask_choices':{'bag':'birefnet'},'masks_reviewed':True}
    (tmp_path/'bo1_aya_preparation.json').write_text(json.dumps({'bag':{'mask':'u2net','input_sha256':'old'}}))
    with pytest.raises(ValueError,match='new RUN_ID'):prepare(config,{'items':[]})


def test_secret_error_redaction(monkeypatch):
    monkeypatch.setenv('HF_TOKEN','synthetic-test-token')
    assert 'synthetic-test-token' not in clean_error(ValueError('synthetic-test-token failed'))


def test_real_glb_validation_and_texture_absence_are_honest(tmp_path):
    metrics=export_check(trimesh.creation.box(),tmp_path/'bo1_aya_model.glb')
    assert metrics['faces']==12 and metrics['textures']==[]
    with pytest.raises(ValueError):export_check(trimesh.Trimesh(),tmp_path/'empty.glb')


def test_cpu_report_preserves_missing_and_failed_jobs_without_ranking(tmp_path):
    import shutil
    bundle=tmp_path/'bundle';bundle.mkdir()
    shutil.copy2(ROOT/'bo1_aya_hybrid_comparison_render.py',bundle/'bo1_aya_hybrid_comparison_render.py')
    mesh=bundle/'bo1_aya_box.glb';trimesh.creation.box().export(mesh)
    manifest=tmp_path/'manifest.json';manifest.write_text(json.dumps({'items':[{'category':'bag','view':'synthetic test only',
        'baselines':{'V5':{'path':mesh.name,'sha256':hashlib.sha256(mesh.read_bytes()).hexdigest()}}}]}))
    failed=tmp_path/'bag/sf3d';failed.mkdir(parents=True)
    (failed/'bo1_aya_result.json').write_text(json.dumps({'status':'error','error':'synthetic failure'}))
    result=report({'run_root':str(tmp_path),'bundle_root':str(bundle),'manifest':str(manifest),
        'render_size':32,'alignments':{},'alignment_confirmed':{}})
    assert result['bag']['models']['triposg']['status']=='not_run'
    assert result['bag']['models']['sf3d']['status']=='error'
    assert result['bag']['decision']=='pending_visual_review'
    assert len(list((tmp_path/'bag/comparison').glob('bo1_aya_V5_geometry_*.png')))==8
    assert (tmp_path/'bo1_aya_report.html').is_file()
