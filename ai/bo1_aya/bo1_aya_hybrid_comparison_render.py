"""Deterministic orthographic diagnostic renders, without OpenGL dependencies.

Not a photorealistic PBR renderer or a geometric ground-truth evaluator.
GLB geometry/transforms/UV/textures are read, never rewritten. Same framing
and neutral illumination for every variant of one product. glTF vertex colors
and factors are linear; texture PNGs are sRGB. All output PNGs are sRGB.
"""
from pathlib import Path
import argparse
import json

import numpy as np
from PIL import Image, ImageDraw, ImageFont, ImageOps
import trimesh

# TSR azimuth zero is +X; these labels are fixed for all variants. The legacy
# V9-X photo projection selects -X faces, which must NOT be hidden by rotating
# each variant separately. Both sides are included in every comparison.
VIEWS = {'front': (1, 0, 0), 'side': (0, 0, 1), 'back': (-1, 0, 0)}


def linear(rgb):
    rgb = np.asarray(rgb, dtype=np.float64)
    return np.where(rgb <= .04045, rgb/12.92, ((rgb+.055)/1.055)**2.4)


def srgb(rgb):
    rgb = np.clip(rgb, 0, 1)
    return np.where(rgb <= .0031308, rgb*12.92, 1.055*rgb**(1/2.4)-.055)


def geometries(path):
    scene = trimesh.load(path, force='scene', process=False)
    result = []
    for node in scene.graph.nodes_geometry:
        transform, name = scene.graph[node]
        # Imported glTF NORMAL attributes live in trimesh's cache. Dropping that
        # cache recomputes flat normals on the UV-split triangles and fabricates
        # faceting that is not present in the exported GLB.
        mesh = scene.geometry[name].copy(include_cache=True)
        mesh.apply_transform(transform)
        result.append(mesh)
    if not result:
        raise ValueError('No geometry: '+str(path))
    return result


def texture_sample(texture, uv):
    """Bilinear image sampling in trimesh UV convention (v=1 at top)."""
    h, w = texture.shape[:2]
    # Normalized GPU UVs address texel centers at (i+.5)/size.
    x = np.clip(uv[:, 0]*w-.5, 0, w-1)
    y = np.clip((1-uv[:, 1])*h-.5, 0, h-1)
    x0, y0 = np.floor(x).astype(int), np.floor(y).astype(int)
    x1, y1 = np.minimum(x0+1, w-1), np.minimum(y0+1, h-1)
    a, b = (x-x0)[:, None], (y-y0)[:, None]
    return ((1-a)*(1-b)*texture[y0, x0]+a*(1-b)*texture[y0, x1]
            +(1-a)*b*texture[y1, x0]+a*b*texture[y1, x1])


def render(meshes, view, bounds, size=384, *, camera_direction=None, light_direction=None):
    toward_camera = np.asarray(VIEWS[view] if camera_direction is None else camera_direction, dtype=float)
    toward_camera /= np.linalg.norm(toward_camera)
    up = np.array([0., 1., 0.])
    right = np.cross(up, toward_camera)
    center = bounds.mean(axis=0)
    scale = (size-1)/max(np.max(bounds[1]-bounds[0])*1.16, 1e-8)
    zbuffer = np.full((size, size), -np.inf)
    appearance = np.ones((size, size, 3))*linear(.96)
    shaded = appearance.copy()
    geometry = appearance.copy()
    for mesh in meshes:
        positions = np.asarray(mesh.vertices)-center
        xy = np.column_stack([positions@right, -(positions@up)])*scale+(size-1)/2
        depth = positions@toward_camera
        normals = np.asarray(mesh.vertex_normals)
        color = np.asarray(mesh.visual.vertex_colors)/255 if mesh.visual.kind == 'vertex' else None
        uv = np.asarray(mesh.visual.uv) if mesh.visual.kind == 'texture' else None
        mat = getattr(mesh.visual, 'material', None)
        image = getattr(mat, 'baseColorTexture', None)
        if image is None:
            image = getattr(mat, 'image', None)
        texture = linear(np.asarray(image.convert('RGB'))/255) if image is not None else None
        factor = getattr(mat, 'baseColorFactor', None)
        if factor is None:
            factor = np.ones(4)
        else:
            factor = np.asarray(factor, dtype=float)/255  # trimesh stores uint8 factors
        for face in np.asarray(mesh.faces):
            tri = xy[face]
            lo = np.maximum(np.floor(tri.min(axis=0)).astype(int), 0)
            hi = np.minimum(np.ceil(tri.max(axis=0)).astype(int), size-1)
            if np.any(hi < lo):
                continue
            den = ((tri[1, 1]-tri[2, 1])*(tri[0, 0]-tri[2, 0])
                   +(tri[2, 0]-tri[1, 0])*(tri[0, 1]-tri[2, 1]))
            if abs(den) < 1e-10:
                continue
            xx, yy = np.meshgrid(np.arange(lo[0], hi[0]+1), np.arange(lo[1], hi[1]+1))
            w0 = ((tri[1, 1]-tri[2, 1])*(xx-tri[2, 0])+(tri[2, 0]-tri[1, 0])*(yy-tri[2, 1]))/den
            w1 = ((tri[2, 1]-tri[0, 1])*(xx-tri[2, 0])+(tri[0, 0]-tri[2, 0])*(yy-tri[2, 1]))/den
            weights = np.stack([w0, w1, 1-w0-w1], axis=-1)
            zz = weights@depth[face]
            inside = (weights.min(axis=-1) >= -1e-7) & (zz > zbuffer[yy, xx])
            if not inside.any():
                continue
            ys, xs = yy[inside], xx[inside]
            weights = weights[inside]
            zbuffer[ys, xs] = zz[inside]
            base = weights@color[face, :3] if color is not None else np.ones((len(xs), 3))
            if texture is not None and uv is not None:
                base *= texture_sample(texture, weights@uv[face])
            base *= factor[:3]
            n = weights@normals[face]
            n /= np.maximum(np.linalg.norm(n, axis=1, keepdims=True), 1e-10)
            light = (toward_camera*.85 + up*.40 + right*.25) if light_direction is None else np.asarray(light_direction,dtype=float)
            light /= np.linalg.norm(light)
            # Two-sided diagnostic, no specular, metallic or warm color cast.
            illumination = .40+.60*np.abs(n@light)
            appearance[ys, xs] = base
            shaded[ys, xs] = base*illumination[:, None]
            geometry[ys, xs] = linear(.65)*illumination[:, None]
    def png(buffer):
        return Image.fromarray(np.uint8(np.clip(srgb(buffer)*255, 0, 255)))
    return {'color': png(appearance), 'shaded': png(shaded), 'geometry': png(geometry)}, np.isfinite(zbuffer)


def uv_diagnostics(meshes):
    total, collapsed = 0, 0
    for mesh in meshes:
        if mesh.visual.kind != 'texture':
            continue
        uv = np.asarray(mesh.visual.uv)[mesh.faces]
        a, b = uv[:, 1]-uv[:, 0], uv[:, 2]-uv[:, 0]
        area = np.abs(a[:, 0]*b[:, 1]-a[:, 1]*b[:, 0])*.5
        total += len(area)
        collapsed += int(np.count_nonzero((area < 1e-12) & (mesh.area_faces > 1e-12)))
    return {'textured_faces': total, 'nonzero_geometry_faces_with_collapsed_uv': collapsed}


def repeat_diagnostic(meshes):
    unused = False
    for mesh in meshes:
        mat = getattr(mesh.visual, 'material', None)
        image = getattr(mat, 'baseColorTexture', None)
        if image is None:
            continue
        # Hybrid front keeps the full atlas but references only its left half.
        # An unused tiled panel is not evidence of repetitions on the mesh.
        if mesh.visual.kind == 'texture' and np.max(mesh.visual.uv[:, 0]) < .5:
            unused = True
            continue
        array = np.asarray(image.convert('RGB'), dtype=float)
        back = array[:, array.shape[1]//2:]
        shift = array.shape[0]//5
        a, b = back[:-shift].ravel(), back[shift:].ravel()
        if a.std() > 1e-8 and b.std() > 1e-8:
            return {'v9x_rear_corr_at_known_tile_period': float(np.corrcoef(a, b)[0, 1]),
                    'period_pixels': shift, 'note': 'Known V9-X construction, not a general repetition detector.'}
    return {'rear_atlas_present_but_not_referenced_by_this_texture': True} if unused else {}


def sheet(rows, destination, size):
    image = Image.new('RGB', (3*size+160, len(rows)*(size+32)), 'white')
    draw = ImageDraw.Draw(image)
    for index, (label, views) in enumerate(rows):
        y = index*(size+32)
        draw.text((6, y+35), label, fill='black')
        for col, view in enumerate(VIEWS):
            image.paste(views[view], (160+col*size, y+25))
            draw.text((165+col*size, y+5), view, fill='black')
    image.save(destination)


def run(folder, size=384, tag='bo1_aya_renders'):
    records = json.loads((folder/'bo1_aya_batch_results.json').read_text(encoding='utf-8'))
    metrics = {}
    for category, rec in records.items():
        if rec['status'] == 'failed':
            continue
        output = folder/category/tag
        output.mkdir(exist_ok=False)
        aliases = {'V5': rec['outputs']['v5']['path'],
                   'V11 experimental': rec['outputs']['v11_experimental']['path'],
                   'V9': rec['outputs']['v9']['path'],
                   'V9-X diagnostic' if category == 'lipstick' else 'V9-X':
                       rec['outputs']['v9x_diagnostic_only' if category == 'lipstick' else 'v9x']['path'],
                   'Hybrid = '+rec['selected_engine']: rec['selected']['path']}
        meshes = {name: geometries(path) for name, path in aliases.items()}
        bounds = np.array([np.min([m.bounds[0] for ms in meshes.values() for m in ms], axis=0),
                           np.max([m.bounds[1] for ms in meshes.values() for m in ms], axis=0)])
        collected = {kind: [] for kind in ['color', 'shaded', 'geometry']}
        masks = {}
        metrics[category] = {}
        for index, (name, parts) in enumerate(meshes.items()):
            print('Rendering', category, name, flush=True)
            frames = {kind: {} for kind in collected}
            masks[name] = {}
            for view in VIEWS:
                rendered, mask = render(parts, view, bounds, size)
                masks[name][view] = mask
                for kind, png in rendered.items():
                    frames[kind][view] = png
                    png.save(output/f'bo1_aya_{index}_{kind}_{view}.png')
            for kind in collected:
                collected[kind].append((name, frames[kind]))
            metrics[category][name] = {
                **uv_diagnostics(parts), **repeat_diagnostic(parts),
                'faces': sum(len(m.faces) for m in parts),
                'extent_xyz': (np.max([m.bounds[1] for m in parts], axis=0)-
                               np.min([m.bounds[0] for m in parts], axis=0)).tolist(),
                'silhouette_iou_against_v5_NOT_accuracy': {
                    view: float(np.logical_and(masks['V5'][view], masks[name][view]).sum()/
                                max(np.logical_or(masks['V5'][view], masks[name][view]).sum(), 1))
                    for view in VIEWS}}
        for kind, rows in collected.items():
            sheet(rows, output/f'bo1_aya_{kind}_comparison.png', size)
    metric_name = 'bo1_aya_render_metrics.json' if tag == 'bo1_aya_renders' else tag+'_metrics.json'
    (folder/metric_name).write_text(json.dumps(metrics, indent=2), encoding='utf-8')
    return metrics


if __name__ == '__main__':
    parser = argparse.ArgumentParser()
    parser.add_argument('folder', type=Path)
    parser.add_argument('--size', type=int, default=384)
    parser.add_argument('--tag', default='bo1_aya_renders')
    args = parser.parse_args()
    if not 64 <= args.size <= 1024:
        parser.error('size must be between 64 and 1024')
    if not args.tag.startswith('bo1_aya_') or Path(args.tag).name != args.tag:
        parser.error('tag must be a BO1-prefixed directory name')
    run(args.folder, args.size, args.tag)
