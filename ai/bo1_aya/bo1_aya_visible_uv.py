"""TSR +X photographic projection, conservative raster visibility, predicted rear.

No learned weights, guessed hidden pattern, periodic atlas or geometry repair.
Input is the raw Z-up TSR mesh (before glTF -90 degree X rotation).
"""
from pathlib import Path
import numpy as np
from PIL import Image
from scipy.ndimage import distance_transform_edt
import trimesh
from trimesh.visual.material import PBRMaterial
from trimesh.visual.texture import TextureVisuals


def raster_samples(points, size):
    low = np.maximum(np.floor(points.min(axis=0)).astype(int), 0)
    high = np.minimum(np.ceil(points.max(axis=0)).astype(int), size-1)
    if np.any(high < low):
        return None
    a, b, c = points
    den = (b[1]-c[1])*(a[0]-c[0])+(c[0]-b[0])*(a[1]-c[1])
    if abs(den) < 1e-12:
        return None
    x, y = np.meshgrid(np.arange(low[0], high[0]+1), np.arange(low[1], high[1]+1))
    w0 = ((b[1]-c[1])*(x-c[0])+(c[0]-b[0])*(y-c[1]))/den
    w1 = ((c[1]-a[1])*(x-c[0])+(a[0]-c[0])*(y-c[1]))/den
    weights = np.stack([w0, w1, 1-w0-w1], axis=-1)
    inside = weights.min(axis=-1) >= -1e-8
    if not inside.any():
        return None
    return y[inside], x[inside], weights[inside]


def photographic_faces(mesh, rgba, resolution=1024):
    """Two-pass +X z-buffer; every covered sample must be visible and masked.

    Partially hidden, grazing, subpixel or zero-UV-area faces retain V9 colors.
    This is finite-resolution visibility, not an exact continuous ray tracer.
    """
    vertices, faces = np.asarray(mesh.vertices), np.asarray(mesh.faces)
    mask = rgba[:, :, 3] > 127
    if not mask.any():
        raise ValueError('Empty photograph foreground')
    ys, xs = np.where(mask)
    ymin, ymax = vertices[:, 1].min(), vertices[:, 1].max()
    zmin, zmax = vertices[:, 2].min(), vertices[:, 2].max()
    span = np.array([ymax-ymin, zmax-zmin])
    if np.any(span <= 1e-10):
        raise ValueError('Degenerate projection bounds')
    u = (vertices[:, 1]-ymin)/span[0]
    v = (vertices[:, 2]-zmin)/span[1]
    h, w = mask.shape
    uv = np.column_stack([(xs.min()+u*(xs.max()-xs.min()))/max(w-1, 1),
                          1-(ys.max()-v*(ys.max()-ys.min()))/max(h-1, 1)])
    points = np.column_stack([u, 1-v])*(resolution-1)
    depth = vertices[:, 0]
    zbuffer = np.full((resolution, resolution), -np.inf)
    for face in faces:
        samples = raster_samples(points[face], resolution)
        if samples is not None:
            y, x, weights = samples
            np.maximum.at(zbuffer, (y, x), weights@depth[face])
    tolerance = max(np.ptp(depth), 1.)*1e-7
    selected = np.zeros(len(faces), dtype=bool)
    for index, face in enumerate(faces):
        if mesh.face_normals[index, 0] <= 1e-8:
            continue
        samples = raster_samples(points[face], resolution)
        if samples is None:
            continue
        y, x, weights = samples
        if not np.all(weights@depth[face] >= zbuffer[y, x]-tolerance):
            continue
        # Also guard foreground holes/boundaries, including corners and center.
        sample_uv = np.vstack([weights@uv[face], uv[face], uv[face].mean(axis=0)])
        px = np.clip(np.rint(sample_uv[:, 0]*(w-1)).astype(int), 0, w-1)
        py = np.clip(np.rint((1-sample_uv[:, 1])*(h-1)).astype(int), 0, h-1)
        if not mask[py, px].all():
            continue
        triangle_uv = uv[face]
        a, b = triangle_uv[1]-triangle_uv[0], triangle_uv[2]-triangle_uv[0]
        if abs(a[0]*b[1]-a[1]*b[0]) <= 1e-12:
            continue
        selected[index] = True
    return selected, uv


def subset(mesh, indices):
    faces = np.asarray(mesh.faces)[indices]
    ids, inverse = np.unique(faces, return_inverse=True)
    result = trimesh.Trimesh(vertices=np.asarray(mesh.vertices)[ids],
                             faces=inverse.reshape(-1, 3), process=False)
    result.vertex_normals = np.asarray(mesh.vertex_normals)[ids].copy()
    return result, ids


def texture_visible_front(mesh, image_path, output_glb, *, resolution=1024):
    output = Path(output_glb)
    if output.exists():
        raise FileExistsError(output)
    if mesh.visual.kind != 'vertex':
        raise ValueError('Predicted V9 vertex colors required, not invented rear colors')
    with Image.open(image_path) as im:
        rgba = np.asarray(im.convert('RGBA'))
    selected, uv = photographic_faces(mesh, rgba, resolution)
    mask = rgba[:, :, 3] > 127
    _, nearest = distance_transform_edt(~mask, return_indices=True)
    filled = rgba[nearest[0], nearest[1], :3].copy()
    filled[mask] = rgba[mask, :3]
    photo = Image.fromarray(filled)
    scene = trimesh.Scene()
    rotation = trimesh.transformations.rotation_matrix(-np.pi/2, [1, 0, 0])
    if selected.any():
        front, ids = subset(mesh, np.flatnonzero(selected))
        front.visual = TextureVisuals(uv=uv[ids], material=PBRMaterial(
            baseColorTexture=photo, baseColorFactor=[255]*4,
            metallicFactor=0., roughnessFactor=.95, doubleSided=True))
        front.apply_transform(rotation)
        scene.add_geometry(front, node_name='visible_photo_plus_x')
    if not selected.all():
        hidden, ids = subset(mesh, np.flatnonzero(~selected))
        hidden.visual.vertex_colors = np.asarray(mesh.visual.vertex_colors)[ids].copy()
        hidden.apply_transform(rotation)
        scene.add_geometry(hidden, node_name='unobserved_predicted_v9')
    output.parent.mkdir(parents=True, exist_ok=True)
    scene.export(output, file_type='glb')
    return {'texture_strategy': 'visible_plus_x', 'front_axis': '+X raw TSR',
            'visibility_resolution': resolution, 'photo_faces': int(selected.sum()),
            'predicted_faces': int((~selected).sum()), 'faces': len(mesh.faces),
            'rear_texture': 'predicted_v9_vertex_colors_no_repeated_atlas',
            'geometry_modified': False,
            'limitations': 'Finite-resolution visibility; partially hidden triangles conservatively retain predictions.'}
