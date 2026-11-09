"""Isolated V9 fidelity experiments. Never change production, checkpoints or ZIP.

Only the reviewed UV/inference statements of cells 104/106/112 are executed.
No training cell, arbitrary notebook output, model download or HTTP write.
"""
from __future__ import annotations

import argparse
import ast
import difflib
from hashlib import sha256
import inspect
import json
import os
from pathlib import Path
import textwrap
from time import perf_counter, time

import numpy as np
from PIL import Image
import trimesh
from scipy.spatial import cKDTree

ROOT = Path(__file__).resolve().parent


def digest(path):
    result = sha256()
    with Path(path).open('rb') as stream:
        for block in iter(lambda: stream.read(1024**2), b''):
            result.update(block)
    return result.hexdigest()


def load_mesh(path):
    scene = trimesh.load(path, force='scene', process=False)
    parts = [mesh for mesh in scene.dump() if isinstance(mesh, trimesh.Trimesh) and len(mesh.faces)]
    if not parts:
        raise ValueError('No nonempty mesh')
    return trimesh.util.concatenate(parts)


def mesh_comparison(a, b):
    """Unaligned coordinates, no corrective transform or rescale; not 3D accuracy."""
    av, bv = np.asarray(a.vertices), np.asarray(b.vertices)
    da = cKDTree(bv).query(av)[0]; db = cKDTree(av).query(bv)[0]
    same_shape = av.shape == bv.shape and a.faces.shape == b.faces.shape
    ac, bc = np.asarray(a.triangles_center), np.asarray(b.triangles_center)
    ca = cKDTree(bc).query(ac)[0]; cb = cKDTree(ac).query(bc)[0]
    return {'vertices_a': len(av), 'vertices_b': len(bv),
            'faces_a': len(a.faces), 'faces_b': len(b.faces),
            'extents_a': a.extents.tolist(), 'extents_b': b.extents.tolist(),
            'bbox_max_abs': float(np.abs(a.bounds-b.bounds).max()),
            'bidirectional_vertex_rmse': float(np.sqrt((np.mean(da**2)+np.mean(db**2))/2)),
            'max_nearest_vertex_distance': float(max(da.max(), db.max())),
            'bidirectional_triangle_centroid_rmse': float(np.sqrt((np.mean(ca**2)+np.mean(cb**2))/2)),
            'surface_area_a': float(a.area), 'surface_area_b': float(b.area),
            'faces_area_below_1e_minus14_a': int(np.count_nonzero(a.area_faces < 1e-14)),
            'faces_area_below_1e_minus14_b': int(np.count_nonzero(b.area_faces < 1e-14)),
            'same_face_indices': bool(same_shape and np.array_equal(a.faces, b.faces)),
            'vertex_index_correspondence_assumed': False}


def appearance_comparison(a, b):
    auv, buv = getattr(a.visual, 'uv', None), getattr(b.visual, 'uv', None)
    at = getattr(a.visual.material, 'baseColorTexture', None)
    bt = getattr(b.visual.material, 'baseColorTexture', None)
    aa = np.asarray(at.convert('RGB')) if at else None
    ba = np.asarray(bt.convert('RGB')) if bt else None
    pixel_shapes = aa is not None and ba is not None and aa.shape == ba.shape
    uv_shapes = auv is not None and buv is not None and auv.shape == buv.shape
    return {'atlas_pixels_equal': bool(pixel_shapes and np.array_equal(aa, ba)),
            'atlas_pixel_mae': float(np.abs(aa.astype(float)-ba).mean()) if pixel_shapes else None,
            'uv_max_abs': float(np.abs(auv-buv).max()) if uv_shapes else None,
            'uv_array_equal': bool(uv_shapes and np.array_equal(auv, buv)),
            'vertex_normals_max_abs': float(np.abs(a.vertex_normals-b.vertex_normals).max())
                                      if a.vertex_normals.shape == b.vertex_normals.shape else None}


def matched_triangle_uv_comparison(a, b):
    """Match spatial triangles and their corners; do not confuse reordered UVs with errors."""
    from itertools import permutations
    valid = a.area_faces > 1e-14
    indices = cKDTree(b.triangles_center).query(a.triangles_center[valid])[1]
    at, bt = a.triangles[valid], b.triangles[indices]
    options = np.array(list(permutations(range(3))))
    scores = np.stack([np.square(at-bt[:,order]).sum(axis=(1,2)) for order in options],axis=1)
    chosen = options[scores.argmin(axis=1)]
    rows = np.arange(len(bt))[:,None]
    matched_vertices = bt[rows,chosen]
    auv = a.visual.uv[a.faces[valid]]
    buv = b.visual.uv[b.faces[indices]][rows,chosen]
    uv_delta = np.abs(auv-buv)
    return {'triangles_compared': int(valid.sum()),
            'max_matched_corner_distance': float(np.linalg.norm(at-matched_vertices,axis=2).max()),
            'uv_max_abs_after_spatial_matching': float(uv_delta.max()),
            'uv_mean_abs_after_spatial_matching': float(uv_delta.mean()),
            'faces_uv_delta_over_0_01': int(np.count_nonzero(uv_delta.max(axis=(1,2))>.01)),
            'note': '0.01 is a reporting bin for UV changes, not a reconstruction threshold'}


def camera_texture_visibility(mesh):
    """Projected facing area only; not an occlusion-aware rendered pixel fraction."""
    front_texture = mesh.visual.uv[mesh.faces].mean(axis=1)[:,0] < .5
    results = {}
    for name, direction in [('studio_face_plus_z',[0,.65,5.5]),
                            ('studio_default',[3.8,1.3,5.3]),
                            ('v9_photo_front_minus_x',[-5.5,.65,0]),
                            ('v9_rear_plus_x',[5.5,.65,0])]:
        direction = np.asarray(direction)/np.linalg.norm(direction)
        projected = mesh.area_faces*np.maximum(mesh.face_normals@direction,0)
        results[name] = float(projected[front_texture].sum()/projected.sum())
    return results


def summarize_audit(output):
    output = output.resolve()
    if not output.is_relative_to((ROOT/'.cache').resolve()):
        raise ValueError('Audit summaries must stay in BO1 cache')
    result = json.loads((output/'bo1_aya_fidelity_results.json').read_text(encoding='utf-8'))
    owner = ROOT/'.cache/bo1_aya_dev_api/bo1_aya_3d_studio/bo1_aya_owner_079f0e584f1f5a9baddddc3f666c712e'
    actuals = {'reference_dress': ROOT/'bo1_aya_models/BO1_AYA_COMPLETE_MODEL/v9x_final.glb',
               'bag': owner/'bo1_aya_14b324c1c8e945749a480ea53ec32878/bo1_aya_model.glb',
               'lipstick': owner/'bo1_aya_26fea63628af421d854084d15cf586cb/bo1_aya_model.glb'}
    supplement = {'cases': {}}
    for name, item in result['cases'].items():
        folder = output/item.get('artifact_directory','bo1_aya_'+name)
        actual = load_mesh(actuals[name])
        inferred = load_mesh(folder/'bo1_aya_notebook_cpu_v9x/v9x_final.glb')
        supplement['cases'][name] = {
            'geometry': mesh_comparison(actual,inferred),
            'uv_spatially_matched': matched_triangle_uv_comparison(actual,inferred),
            'camera_front_texture_projected_area_fraction_no_occlusion': camera_texture_visibility(actual)}
        if name != 'reference_dress':
            baseline = load_mesh(actuals[name].with_name('bo1_aya_model_v9n.glb'))
            baseline.apply_transform(trimesh.transformations.rotation_matrix(-np.pi/2,[1,0,0]))
            supplement['cases'][name]['v9n_rotated_vs_saved_v9x_geometry'] = mesh_comparison(baseline,actual)
    supplement['protected_unchanged_since_start'] = all(digest(ROOT.parents[1]/path)==value
                                                      for path,value in result['protected_before'].items())
    assert supplement['protected_unchanged_since_start']
    (output/'bo1_aya_fidelity_supplement.json').write_text(json.dumps(supplement,indent=2),encoding='utf-8')
    print(json.dumps(supplement,indent=2))


def comparison_plate(output):
    """Contact sheet of saved pixels only; never a replacement texture/render."""
    from PIL import ImageDraw, ImageFont, ImageOps
    result = json.loads((output/'bo1_aya_fidelity_results.json').read_text(encoding='utf-8'))
    sheet=Image.new('RGB',(1260,1450),'white');draw=ImageDraw.Draw(sheet)
    try:font=ImageFont.truetype('C:/Windows/Fonts/arial.ttf',20)
    except OSError:font=ImageFont.load_default()
    draw.text((20,15),'Notebook fidelity - saved conditioning / repeated patch / original UV atlas',fill='black',font=font)
    for row,(name,info) in enumerate(result['cases'].items()):
        folder=output/info.get('artifact_directory','bo1_aya_'+name)
        image=Image.open(folder/'bo1_aya_recreated_conditioning.png')
        patch=Image.open(folder/'bo1_aya_repeated_patch.png')
        atlas=Image.open(folder/'bo1_aya_notebook_cpu_v9x/v9x_final_atlas.png')
        for column,(picture,title) in enumerate([(image,'conditioning'),(patch,'repeated patch'),(atlas,'replayed UV atlas')]):
            thumb=ImageOps.contain(picture.convert('RGB'),(400,400))
            x,y=column*420,row*460+65
            draw.text((x+10,y),name+' / '+title,fill='black',font=font)
            sheet.paste(thumb,(x+(420-thumb.width)//2,y+35+(400-thumb.height)//2))
    sheet.save(output/'bo1_aya_fidelity_plate.png')


def original_uv_function(source):
    """Exact cell 112 mesh-read through GLB-export; no viewer or dataset discovery."""
    start = source.index('loaded = trimesh.load(')
    end = source.index('# ------------------------------------------------------------\n# 8.')
    body = source[start:end]
    constants = []
    names = {'FRONT_SIGN', 'MIRROR_HORIZONTAL', 'SIDE_THRESHOLD', 'ATLAS_SIZE', 'REPEAT_X', 'REPEAT_Y'}
    for node in ast.parse(source).body:
        if isinstance(node, ast.Assign) and any(isinstance(t, ast.Name) and t.id in names for t in node.targets):
            constants.append(ast.get_source_segment(source, node))
    assert len(constants) == 6
    wrapper = 'def notebook_uv(mesh_path, image_path, OUT, name):\n'
    wrapper += textwrap.indent('\n'.join(constants)+'\n'+body+'\nreturn glb_path\n', '    ')
    from scipy.ndimage import distance_transform_edt
    from trimesh.visual.texture import TextureVisuals
    from trimesh.visual.material import PBRMaterial
    namespace = dict(np=np, trimesh=trimesh, Path=Path, Image=Image,
                     distance_transform_edt=distance_transform_edt,
                     TextureVisuals=TextureVisuals, PBRMaterial=PBRMaterial)
    exec(compile(wrapper, '<reviewed-notebook-cell-112>', 'exec'), namespace)
    return namespace['notebook_uv'], wrapper


def uv_ast_comparison(original, local):
    def computational_ast(source):
        source = source[source.index('with Image.open(image_path)'):]
        source = textwrap.dedent(source)
        nodes = ast.parse(source).body
        filtered = []
        for node in nodes:
            if isinstance(node, ast.Return):
                continue
            if isinstance(node, ast.Assign) and any(isinstance(t, ast.Name) and t.id in
                    {'destination', 'atlas_path', 'glb_path'} for t in node.targets):
                continue
            filtered.append(ast.dump(node, include_attributes=False))
        return filtered
    original_body = original[original.index('with Image.open(image_path)'):
                             original.index('# ------------------------------------------------------------\n# 8.')]
    local_body = textwrap.dedent(local)
    # inspect.getsource returns an indented function body. Dedent the slice.
    lines = local_body.splitlines()
    start = next(i for i, line in enumerate(lines) if 'with Image.open(image_path)' in line)
    local_body = textwrap.dedent('\n'.join(lines[start:]))
    return computational_ast(original_body) == computational_ast(local_body)


def patch_description(segmented, folder):
    rgba = np.asarray(Image.open(segmented).convert('RGBA'))
    ys, xs = np.where(rgba[:, :, 3] > 127)
    left, right, top, bottom = int(xs.min()), int(xs.max()), int(ys.min()), int(ys.max())
    width, height = right-left+1, bottom-top+1
    box = [int(left+.25*width), int(top+.55*height), int(left+.75*width), int(top+.82*height)]
    # Same nearest-filled patch as notebook, saved only to expose the repeated content.
    from scipy.ndimage import distance_transform_edt
    mask = rgba[:, :, 3] > 127
    _, indices = distance_transform_edt(~mask, return_indices=True)
    filled = rgba[:, :, :3][indices[0], indices[1]].copy()
    filled[mask] = rgba[:, :, :3][mask]
    Image.fromarray(filled).crop(box).save(folder / 'bo1_aya_repeated_patch.png')
    return {'segmented_size': list(Image.open(segmented).size), 'garment_bbox': [left, top, right, bottom],
            'patch_bbox': box, 'alpha_foreground_pixels': int(mask.sum()),
            'patch_is_not_material_recognition': True}


def original_depth_function(source):
    node = next(node for node in ast.parse(source).body
                if isinstance(node, ast.FunctionDef) and node.name == 'depth_correct')
    namespace = {'np': np}
    exec(compile(ast.Module(body=[node], type_ignores=[]), '<reviewed-cell-106-depth>', 'exec'), namespace)
    return namespace['depth_correct']


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--infer', action='store_true', help='Explicitly run 3 CPU inferences')
    parser.add_argument('--resume', type=Path, help='Resume this audit after an interrupted process')
    parser.add_argument('--summarize', type=Path, help='Compute spatial correspondences without inference')
    args = parser.parse_args()
    if args.summarize:
        summarize_audit(args.summarize)
        comparison_plate(args.summarize.resolve())
        return
    os.environ.update(BO1_3D_ALLOW_CPU='1', BO1_3D_DEVICE='cpu', HF_HUB_OFFLINE='1', TRANSFORMERS_OFFLINE='1')
    from ai.bo1_aya.bo1_aya_v9_service import BO1AyaV9Service, V7, V9G
    from ai.bo1_aya.bo1_aya_v9_texturing import texture_v9x
    from ai.bo1_aya.bo1_aya_3d_studio_service import FULL_EXPORT_DIR
    notebook_path = next(ROOT.glob('*Finetuning*v2*.ipynb'))
    notebook = json.loads(notebook_path.read_text(encoding='utf-8'))
    cells = {index: ''.join(notebook['cells'][index-1]['source']) for index in [101, 104, 106, 112]}
    output = args.resume.resolve() if args.resume else ROOT / '.cache' / ('bo1_aya_v9_fidelity_'+str(int(time())))
    if args.resume and (not output.is_relative_to((ROOT/'.cache').resolve()) or not output.name.startswith('bo1_aya_v9_fidelity_')):
        parser.error('Resume must refer to a BO1 fidelity audit in .cache')
    if not args.resume:
        output.mkdir(exist_ok=False)
    protected = [V7, V9G, FULL_EXPORT_DIR/'model/model.ckpt', ROOT/'bo1_aya_v9_service.py',
                 ROOT/'bo1_aya_v9_texturing.py', ROOT/'bo1_aya_models/BO1_AYA_COMPLETE_MODEL/v9x_final.glb',
                 ROOT/'bo1_aya_models/BO1_AYA_TRIPOSR_V9_FULL_DEPLOY.zip']
    protected += list((ROOT.parents[1]/'frontend/src/components/bo1_aya').glob('bo1_aya_*Studio*.tsx'))
    before = {str(p.relative_to(ROOT.parents[1])): digest(p) for p in protected}
    for index, source in cells.items():
        (output/f'bo1_aya_cell_{index}.txt').write_text('\n'.join(f'{i:04d} {line}' for i,line in enumerate(source.splitlines(),1)), encoding='utf-8')
        if index != 112:
            local = (ROOT/'bo1_aya_v9_service.py').read_text(encoding='utf-8')
            (output/f'bo1_aya_cell_{index}_local_line_diff.txt').write_text(''.join(difflib.unified_diff(
                source.splitlines(True),local.splitlines(True),fromfile=f'notebook-cell-{index}',tofile='local-v9-service')),encoding='utf-8')
    notebook_uv, wrapper = original_uv_function(cells[112])
    (output/'bo1_aya_original_uv_excerpt.py').write_text(wrapper, encoding='utf-8')
    local_uv_source = inspect.getsource(texture_v9x)
    (output/'bo1_aya_uv_line_diff.txt').write_text(''.join(difflib.unified_diff(
        cells[112].splitlines(True), local_uv_source.splitlines(True), fromfile='notebook-cell112', tofile='local-texture-function')), encoding='utf-8')
    reference = ROOT/'bo1_aya_models/BO1_AYA_COMPLETE_MODEL'
    owner = ROOT/'.cache/bo1_aya_dev_api/bo1_aya_3d_studio/bo1_aya_owner_079f0e584f1f5a9baddddc3f666c712e'
    cases = [('reference_dress', reference/'segmented.png', None, reference/'v9x_final.glb')]
    for name, job in [('bag', '14b324c1c8e945749a480ea53ec32878'), ('lipstick', '26fea63628af421d854084d15cf586cb')]:
        folder = owner/('bo1_aya_'+job)
        cases.append((name, folder/'bo1_aya_model_segmented.png', folder/'bo1_aya_model_v9n.glb', folder/'bo1_aya_model.glb'))
    result = {'notebook_sha256': digest(notebook_path), 'output': str(output),
              'uv_ast_equal_excluding_output_paths': uv_ast_comparison(cells[112], local_uv_source),
              'original_raw_images_available': False,
              'cpu_port_not_cuda_replay': True, 'cases': {}, 'protected_before': before}
    if args.resume:
        result = json.loads((output/'bo1_aya_fidelity_results.json').read_text(encoding='utf-8'))
        assert result['protected_before'] == before, 'Protected production resources changed since original audit'
    service = None
    if args.infer:
        import torch
        torch.set_num_threads(6)
        class SavedConditioningReplay(BO1AyaV9Service):
            # All three cases use saved, genuine post-segmentation inputs.
            # No segmentation inference is claimed; do not allocate U2Net a
            # second time while the live user's service already holds it.
            def _local_background_session(self):
                return None
        service = SavedConditioningReplay()
        result['segmentation_reexecuted'] = False
        print('LOAD VERIFIED MODEL', flush=True)
        model = service._load_model('cpu')
        v7 = torch.load(V7, map_location='cpu', weights_only=True)
        v9g = torch.load(V9G, map_location='cpu', weights_only=True)
        result['active_weights_equal'] = {
            name: all(torch.equal(value, module.state_dict()[key]) for key,value in state.items())
            for name, module, state in [('block15', model.backbone.transformer_blocks[15], v7['backbone_block_15']),
                                        ('post_processor',model.post_processor,v7['post_processor']),
                                        ('decoder',model.decoder,v9g['decoder'])]}
        del v7, v9g
    try:
        for name, segmented, intermediate, actual in cases:
            if args.resume and name in result['cases']:
                continue
            print('CASE', name, flush=True)
            folder = output/('bo1_aya_'+name)
            if folder.exists():
                folder = output/('bo1_aya_'+name+'_resume_'+str(int(time())))
            folder.mkdir()
            original_mesh = load_mesh(actual)
            info = {'artifact_directory': folder.name,
                    'source_segmented_sha256': digest(segmented), 'actual_glb_sha256': digest(actual),
                    'patch': patch_description(segmented, folder)}
            if intermediate is not None:
                baseline = load_mesh(intermediate)
                local_path = folder/'bo1_aya_local_replay.glb'
                texture_v9x(baseline.copy(), segmented, local_path)
                notebook_path_out = notebook_uv(intermediate, segmented, folder, 'bo1_aya_original_notebook')
                local_replay, original_replay = load_mesh(local_path), load_mesh(notebook_path_out)
                info['notebook_vs_local_same_intermediate_geometry'] = mesh_comparison(original_replay, local_replay)
                info['notebook_vs_local_same_intermediate_appearance'] = appearance_comparison(original_replay, local_replay)
                info['saved_output_vs_notebook_replay_geometry'] = mesh_comparison(original_mesh, original_replay)
                info['saved_output_vs_notebook_replay_appearance'] = appearance_comparison(original_mesh, original_replay)
            else:
                # Diagnostic texture-only replay, explicitly NOT reconstruction.
                restored = original_mesh.copy()
                restored.apply_transform(trimesh.transformations.rotation_matrix(np.pi/2,[1,0,0]))
                replay = folder/'bo1_aya_reference_geometry_texture_replay.glb'
                texture_v9x(restored, segmented, replay)
                info['reference_geometry_replay_NOT_inference'] = appearance_comparison(original_mesh, load_mesh(replay))
            if args.infer:
                rgba = np.asarray(Image.open(segmented).convert('RGBA'), dtype=np.float32)/255.
                image = Image.fromarray(np.uint8(np.clip((rgba[:,:,:3]*rgba[:,:,3:4]+.5*(1-rgba[:,:,3:4]))*255,0,255)))
                if intermediate is not None:
                    processed = intermediate.with_name('bo1_aya_model_processed.png')
                    info['conditioning_pixels_equal_saved'] = bool(np.array_equal(np.asarray(image),np.asarray(Image.open(processed))))
                image.save(folder/'bo1_aya_recreated_conditioning.png')
                started = perf_counter()
                with torch.inference_mode():
                    codes = model(image, device='cpu')
                    mesh = model.extract_mesh(codes, has_vertex_color=True, resolution=128, threshold=10.0)[0]
                depth = original_depth_function(cells[106])
                mesh = depth(mesh, service.depth_factor)
                intermediate_out = folder/'bo1_aya_notebook_cpu_v9n.glb'
                mesh.export(intermediate_out)
                inferred = notebook_uv(intermediate_out, segmented, folder, 'bo1_aya_notebook_cpu_v9x')
                inferred_mesh = load_mesh(inferred)
                info['new_inference_seconds'] = round(perf_counter()-started,3)
                info['saved_output_vs_new_notebook_cpu_geometry'] = mesh_comparison(original_mesh, inferred_mesh)
                info['saved_output_vs_new_notebook_cpu_appearance'] = appearance_comparison(original_mesh, inferred_mesh)
            result['cases'][name] = info
            (output/'bo1_aya_fidelity_results.json').write_text(json.dumps(result,indent=2),encoding='utf-8')
    finally:
        if service is not None:
            service.close()
    after = {str(p.relative_to(ROOT.parents[1])): digest(p) for p in protected}
    result['protected_unchanged'] = before == after
    assert result['protected_unchanged']
    (output/'bo1_aya_fidelity_results.json').write_text(json.dumps(result,indent=2),encoding='utf-8')
    print('RESULT',output/'bo1_aya_fidelity_results.json',flush=True)


if __name__ == '__main__':
    main()
