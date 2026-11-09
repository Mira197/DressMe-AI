"""Compare three archived product photographs using the unchanged Hybrid notebook.

No training, checkpoint copy, API call or production UV change. Run from the repo
with BO1's venv; Drive Desktop must be connected. Artifacts stay in outputs/.
"""
from pathlib import Path
import argparse
import json
import uuid


def run():
    parser = argparse.ArgumentParser()
    parser.add_argument('--drive', type=Path, default=Path(r'G:\Mon Drive'))
    args = parser.parse_args()
    root = Path(__file__).resolve().parent
    notebook = json.loads((root/'notebooks/BO1_AYA_Hybrid_V1.ipynb').read_text(encoding='utf-8'))
    ns = {'__name__': 'bo1_aya_comparison_notebook'}
    # Explicit reviewed inference-only cells, excluding default dataset selection
    # and the notebook's immediate single-product launch/archive cells.
    for index in [2, 4, 8, 9, 11]:
        source = ''.join(notebook['cells'][index]['source'])
        if index == 4:
            source = source.replace("DRIVE = Path(r'G:\\Mon Drive')", 'DRIVE = Path('+repr(str(args.drive))+')')
        print('Preparing notebook cell', index+1, flush=True)
        exec(compile(source, f'Hybrid_V1_cell_{index+1}', 'exec'), ns)
    sources = args.drive/'bo1_aya_v10a_comparison'
    items = [
        ('bag', '04_Capture_d_cran_2026-10-28_122305'),
        ('dress', '02_Capture_d_cran_2026-10-28_122404'),
        ('lipstick', '06_Capture_d_cran_2026-10-28_122058'),
    ]
    destination = root/'outputs'/('bo1_aya_photo_comparison_'+uuid.uuid4().hex[:12])
    destination.mkdir(parents=True, exist_ok=False)
    records = {}
    (destination/'bo1_aya_sources.json').write_text(json.dumps([
        {'category': cat, 'image': str(sources/name/'original.png'),
         'sha256': ns['sha256'](sources/name/'original.png'),
         'provenance': 'archived BO1 V10-A user product photograph; not a dataset 3D render'}
        for cat, name in items], indent=2), encoding='utf-8')
    print('COMPARISON_ROOT', destination, flush=True)
    for category, name in items:
        print('REAL PHOTO INFERENCE', category, flush=True)
        ns['IMAGE_SOURCE'] = 'archived_user_product_photo'
        try:
            result = ns['reconstruct_product_3d'](
                sources/name/'original.png', category=category,
                output_dir=destination/category)
            # V9-X on cosmetics is an explicitly labelled diagnostic of the old
            # repeat artifact. It is never eligible for Hybrid selection.
            if category == 'lipstick' and 'v9' in result['outputs']:
                import trimesh
                raw = trimesh.load(destination/category/'v9_raw.glb', force='mesh', process=False)
                diagnostic = destination/category/'bo1_aya_v9x_diagnostic.glb'
                ns['v10_original_v9x'](raw, destination/category/'segmented.png', diagnostic)
                result['outputs']['v9x_diagnostic_only'] = ns['inspect_glb'](diagnostic)
                result['warnings'].append('V9-X cosmetic: diagnostic only, outside textile domain, never selected.')
            result['hybrid_is_alias_of'] = result['selected_engine']
            records[category] = result
        except Exception as exc:
            records[category] = {'status': 'failed', 'error': type(exc).__name__+': '+str(exc)}
        (destination/'bo1_aya_batch_results.json').write_text(
            json.dumps(records, indent=2, ensure_ascii=False), encoding='utf-8')
    print('COMPARISON_COMPLETE', destination, flush=True)
    if any(row['status'] == 'failed' for row in records.values()):
        raise SystemExit('Some products failed; inspect bo1_aya_batch_results.json')


if __name__ == '__main__':
    run()
