"""Offline copy-only rear depth regression. No inference or active service import.

Experimental safety tolerances are engineering guards, not validated accuracy.
Single-view data cannot identify the true shape of an unseen rear surface.
"""
from pathlib import Path
from hashlib import sha256
import json
from uuid import uuid4

import numpy as np
from PIL import Image, ImageDraw
from scipy.ndimage import distance_transform_edt
from scipy.spatial import cKDTree
import trimesh

from ai.bo1_aya.bo1_aya_visible_uv import raster_samples
from ai.bo1_aya.bo1_aya_hybrid_comparison_render import geometries, render


def visibility(mesh, direction, size=384):
    """Actual orthographic triangle z-buffer: any visible face, not normal alone."""
    direction = np.asarray(direction, dtype=float)
    right = np.cross([0, 1, 0], direction)
    p = mesh.vertices - mesh.bounds.mean(axis=0)
    scale = (size - 5) / max(mesh.extents.max(), 1e-10)
    xy = np.column_stack([p @ right, -p[:, 1]]) * scale + (size-1)/2
    depth = p @ direction
    z = np.full((size, size), -np.inf)
    owner = np.full((size, size), -1, dtype=int)
    for i, face in enumerate(mesh.faces):
        samples = raster_samples(xy[face], size)
        if samples is None:
            continue
        y, x, w = samples
        d = w @ depth[face]
        take = d > z[y, x]
        z[y[take], x[take]] = d[take]
        owner[y[take], x[take]] = i
    visible = np.zeros(len(mesh.faces), dtype=bool)
    visible[np.unique(owner[owner >= 0])] = True
    return visible, owner >= 0, xy, z


def prepare(mesh):
    # Reconstruct positional adjacency only; never weld or change the exported UVs.
    points, inverse = np.unique(np.round(mesh.vertices, 8), axis=0, return_inverse=True)
    welded = trimesh.Trimesh(points, inverse[mesh.faces], process=False)
    front, _, _, front_depth = visibility(welded, [1, 0, 0])
    rear, rear_mask, xy, rear_depth = visibility(welded, [-1, 0, 0])
    normals = welded.face_normals
    candidate = rear & (normals[:, 0] < -.55)
    protected = np.zeros(len(points), dtype=bool)
    protected[np.unique(welded.faces[front])] = True
    # Keep every vertex shared with a grazing, hidden or non-rear-facing face.
    protected[np.unique(welded.faces[~candidate])] = True
    edge_count = np.bincount(welded.edges_unique_inverse)
    protected[welded.edges_unique[edge_count != 2].ravel()] = True
    sharp = welded.face_adjacency_angles > np.deg2rad(40)
    protected[welded.face_adjacency_edges[sharp].ravel()] = True
    # Rear projected outline and holes protect handles, straps and thin branches.
    distance = distance_transform_edt(rear_mask)
    ij = np.clip(np.rint(xy).astype(int), 0, len(distance)-1)
    protected |= distance[ij[:, 1], ij[:, 0]] < 7
    # Avoid compressing thin geometry; front/rear use opposite horizontal axes.
    thickness = front_depth[:, ::-1] + rear_depth
    t = thickness[ij[:, 1], ij[:, 0]]
    diagonal = np.linalg.norm(welded.extents)
    protected |= ~np.isfinite(t) | (t < .045 * diagonal)
    for axis in range(3):
        protected |= np.isclose(points[:, axis], welded.bounds[0, axis], atol=1e-8)
        protected |= np.isclose(points[:, axis], welded.bounds[1, axis], atol=1e-8)
    active = ~protected
    ids = np.flatnonzero(active)
    correction = np.zeros(len(points))
    # Local robust quadratic depth model, NOT a Laplacian neighbor average.
    # Predict inward X only; no lateral movement or filling of holes.
    pool = np.flatnonzero(np.isin(np.arange(len(points)), np.unique(welded.faces[candidate])))
    tree = cKDTree(points[pool, 1:])
    residual = []
    for i in ids:
        near = pool[tree.query_ball_point(points[i, 1:], .055 * diagonal)]
        near = near[np.abs(points[near, 0]-points[i, 0]) < .10 * diagonal]
        if len(near) < 12:
            continue
        yz = (points[near, 1:] - points[i, 1:]) / diagonal
        a, b = yz.T
        design = np.column_stack([np.ones(len(near)), a, b, a*a, a*b, b*b])
        values = points[near, 0]
        weights = np.ones(len(near))
        for _ in range(4):
            fit = np.linalg.lstsq(design * np.sqrt(weights[:, None]), values * np.sqrt(weights), rcond=None)[0]
            errors = values - design @ fit
            mad = max(np.median(np.abs(errors-np.median(errors))) * 1.4826, diagonal*1e-5)
            weights = np.minimum(1, 1.5*mad / np.maximum(np.abs(errors), 1e-15))
        # A protrusion at -X can only move toward +X, never expand the back.
        correction[i] = max(0, fit[0]-points[i, 0])
        residual.append(abs(fit[0]-points[i, 0])/diagonal)
    return welded, inverse, protected, correction, {
        'rear_visible_faces': int(rear.sum()), 'eligible_vertices': int(active.sum()),
        'protected_vertices': int(protected.sum()), 'welded_vertices': len(points),
        'median_local_depth_residual_over_diagonal': float(np.median(residual)) if residual else 0,
        'visibility_resolution': 384,
    }


def candidate_copy(mesh, prepared, strength, cap):
    welded, inverse, protected, correction, _ = prepared
    diagonal = np.linalg.norm(welded.extents)
    movement = np.minimum(correction * strength, cap * diagonal)
    movement[protected] = 0
    points = np.array(mesh.vertices, copy=True)
    points[:, 0] += movement[inverse]
    result = mesh.copy(include_cache=True)
    result.vertices = points
    # Smooth normals across existing UV seams; preserve original front normals.
    smooth = welded.copy()
    smooth.vertices = welded.vertices + np.column_stack([movement, movement*0, movement*0])
    normals = smooth.vertex_normals[inverse].copy()
    normals[protected[inverse]] = mesh.vertex_normals[protected[inverse]]
    result.vertex_normals = normals
    face_dot = np.einsum('ij,ij->i', mesh.face_normals, result.face_normals)
    return result, {
        'strength': strength, 'displacement_cap_over_diagonal': cap,
        'moved_vertices': int(np.count_nonzero(movement)),
        'max_displacement_over_diagonal': float(movement.max()/diagonal),
        'fixed_local_fit_error_before': float(np.linalg.norm(correction)/diagonal),
        'fixed_local_fit_error_after': float(np.linalg.norm(correction-movement)/diagonal),
        'front_protected_max_displacement': float(np.abs(points[protected[inverse]]-mesh.vertices[protected[inverse]]).max()),
        'uv_preserved': bool(np.array_equal(mesh.visual.uv, result.visual.uv)),
        'texture_preserved': bool(np.array_equal(np.asarray(mesh.visual.material.baseColorTexture), np.asarray(result.visual.material.baseColorTexture))),
        'bounds_max_delta': float(np.abs(mesh.bounds-result.bounds).max()),
        'flipped_triangles': int(np.count_nonzero(face_dot <= 0)),
    }


def export_copy(mesh, path):
    def sampler(tree):
        tree['samplers'] = [{'magFilter':9729, 'minFilter':9729, 'wrapS':33071, 'wrapT':33071}]
        for texture in tree.get('textures', []):
            texture['sampler'] = 0
    path.write_bytes(trimesh.exchange.gltf.export_glb(trimesh.Scene(mesh), tree_postprocessor=sampler))


def run():
    root = Path(__file__).resolve().parent
    out = root/'outputs'/('bo1_aya_rear_surface_'+uuid4().hex[:12])
    out.mkdir(parents=True)
    records = json.loads((root/'outputs/bo1_aya_uv_integration_audit.json').read_text())
    directions = [(np.cos(a), 0, np.sin(a)) for a in np.arange(8)*np.pi/4]
    reports = {}
    html = ['<meta charset="utf-8"><title>BO1 rear experiment</title><style>body{font:16px sans-serif;background:#eee}img{max-width:100%}a{margin:8px}</style><h1>Rear depth regression — experimental, not deployed</h1><p>Eight fixed angles: +X front, then 45° increments. Same bounds and neutral light. Geometry and textured sheets separate. Rejected files are diagnostic only.</p>']
    for record in records:
        name = record['category']
        if name not in {'bag','lipstick'}:
            continue
        source = next((root/'.cache/bo1_aya_dev_api/bo1_aya_3d_studio').glob('**/bo1_aya_'+record['job'].replace('-','')+'/bo1_aya_model.glb'))
        digest = sha256(source.read_bytes()).hexdigest()
        if digest != record['sha256'] or record['strategy'] != 'visible_harmonized':
            raise ValueError('Source provenance mismatch')
        folder = out/name
        folder.mkdir()
        meshes = geometries(source)
        if len(meshes) != 1:
            raise ValueError('Experiment requires one UV mesh')
        mesh = meshes[0]
        export_copy(mesh, folder/'bo1_aya_before.glb')
        prepared = prepare(mesh)
        variants = [('before', mesh, {'accepted_by_guards': True})]
        for label, strength, cap in [('low', .35, .003), ('medium', .65, .006), ('high', 1., .010)]:
            result, stats = candidate_copy(mesh, prepared, strength, cap)
            variants.append((label, result, stats))
        baseline_masks = []
        baseline_front = None
        report = {'source_sha256': digest, 'strategy': 'visible_harmonized',
                  'diagnostic': prepared[-1], 'variants': {}}
        html.append(f'<h2>{name}</h2>')
        sheets = {key: Image.new('RGB', (8*256, len(variants)*284), 'white') for key in ['geometry','shaded']}
        for row, (label, result, stats) in enumerate(variants):
            rejected = []
            silhouette_changes = []
            front_error = None
            for i, direction in enumerate(directions):
                images, mask = render([result], 'front', mesh.bounds, size=256, camera_direction=direction)
                if row == 0:
                    baseline_masks.append(mask)
                    if i == 0:
                        baseline_front = np.asarray(images['shaded']).copy()
                else:
                    silhouette_changes.append(int(np.count_nonzero(mask != baseline_masks[i])))
                    if i == 0:
                        front_error = int(np.abs(np.asarray(images['shaded']).astype(int)-baseline_front.astype(int)).max())
                for key, sheet in sheets.items():
                    filename = f'bo1_aya_{label}_{key}_{i*45:03d}.png'
                    images[key].save(folder/filename)
                    sheet.paste(images[key], (i*256,row*284+28))
                    ImageDraw.Draw(sheet).text((i*256+4,row*284+6),f'{label} / {i*45} deg',fill='black')
            if row:
                if any(silhouette_changes): rejected.append('silhouette_changed_at_256px')
                if front_error: rejected.append('front_render_changed')
                if stats['bounds_max_delta'] > 1e-9: rejected.append('proportions_changed')
                if stats['flipped_triangles']: rejected.append('triangle_orientation_changed')
                if not stats['uv_preserved'] or not stats['texture_preserved']: rejected.append('appearance_data_changed')
                if stats['front_protected_max_displacement']: rejected.append('protected_geometry_changed')
                stats.update(accepted_by_guards=not rejected, rejection_reasons=rejected,
                             silhouette_changed_pixels_eight_views=silhouette_changes,
                             front_render_max_rgb_error=front_error,
                             visual_improvement_validated=False)
                export_copy(result, folder/f'bo1_aya_{label}.glb')
            report['variants'][label] = stats
            html.append(f'<p>{label}: {"passes guards" if stats["accepted_by_guards"] else "REJECTED"} — <a href="{name}/bo1_aya_{label}.glb">GLB copy</a></p>')
        for key,sheet in sheets.items():
            sheet.save(folder/f'bo1_aya_{key}_sheet.png')
            html.append(f'<h3>{key}</h3><img src="{name}/bo1_aya_{key}_sheet.png">')
        if sha256(source.read_bytes()).hexdigest() != digest:
            raise RuntimeError('Original modified')
        reports[name] = report
        print(name, json.dumps(report), flush=True)
    (out/'bo1_aya_results.json').write_text(json.dumps(reports,indent=2))
    (out/'bo1_aya_comparison.html').write_text('\n'.join(html),encoding='utf-8')
    print('RESULT',out,flush=True)


if __name__ == '__main__':
    run()
