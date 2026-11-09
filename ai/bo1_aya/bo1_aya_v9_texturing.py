"""V9-X FINAL, notebook cell 112: photographic front, synthetic rear textile."""
import numpy as np
import trimesh
from pathlib import Path
from PIL import Image
from scipy.ndimage import distance_transform_edt
from trimesh.visual.texture import TextureVisuals
from trimesh.visual.material import PBRMaterial

def texture_v9x(mesh, image_path, output_glb):
    V = np.asarray(mesh.vertices, dtype=np.float64)
    F = np.asarray(mesh.faces, dtype=np.int64)
    normals = np.asarray(mesh.vertex_normals).copy()
    face_normals = np.asarray(mesh.face_normals)
    FRONT_SIGN, MIRROR_HORIZONTAL, SIDE_THRESHOLD = -1, False, 0.35
    ATLAS_SIZE, REPEAT_X, REPEAT_Y = 2048, 3, 5
    with Image.open(image_path) as im:
        rgba = np.asarray(im.convert("RGBA"), dtype=np.uint8)

    rgb = rgba[:, :, :3].copy()
    mask = rgba[:, :, 3] > 127
    assert mask.any(), "Masque vide"

    H, W = mask.shape

    _, nearest = distance_transform_edt(
        ~mask, return_indices=True
    )

    filled = rgb[nearest[0], nearest[1]].copy()
    filled[mask] = rgb[mask]

    front_img = Image.fromarray(filled.astype(np.uint8))

    ys, xs = np.where(mask)
    left, right = int(xs.min()), int(xs.max())
    top, bottom = int(ys.min()), int(ys.max())

    bw = right - left + 1
    bh = bottom - top + 1

    # Fabric sample from the lower central part of the dress.
    x1 = int(left + 0.25 * bw)
    x2 = int(left + 0.75 * bw)
    y1 = int(top + 0.55 * bh)
    y2 = int(top + 0.82 * bh)

    patch = filled[y1:y2, x1:x2]
    assert patch.size > 0, "Patch textile vide"

    # Mirrored tile to reduce repeat seams.
    tile_top = np.concatenate(
        [patch, patch[:, ::-1]], axis=1
    )
    tile_rgb = np.concatenate(
        [tile_top, tile_top[::-1]], axis=0
    )
    tile_img = Image.fromarray(tile_rgb.astype(np.uint8))

    # ------------------------------------------------------------
    # 3. BUILD PHOTO + FABRIC ATLAS
    # ------------------------------------------------------------

    half = ATLAS_SIZE // 2
    atlas = Image.new(
        "RGB", (ATLAS_SIZE, ATLAS_SIZE)
    )

    front_panel = front_img.resize(
        (half, ATLAS_SIZE),
        Image.Resampling.LANCZOS
    )
    atlas.paste(front_panel, (0, 0))

    tile_w = max(1, half // REPEAT_X)
    tile_h = max(1, ATLAS_SIZE // REPEAT_Y)
    small_tile = tile_img.resize(
        (tile_w, tile_h),
        Image.Resampling.LANCZOS
    )

    back_panel = Image.new(
        "RGB", (half, ATLAS_SIZE)
    )

    for iy in range(REPEAT_Y + 1):
        for ix in range(REPEAT_X + 1):
            back_panel.paste(
                small_tile,
                (ix * tile_w, iy * tile_h)
            )

    atlas.paste(back_panel, (half, 0))

    destination = Path(output_glb).parent
    destination.mkdir(parents=True, exist_ok=True)

    atlas_path = destination / (Path(output_glb).stem + "_atlas.png")
    atlas.save(atlas_path)

    # ------------------------------------------------------------
    # 4. FRONT UV — IDENTICAL TO V9-S FIX
    # ------------------------------------------------------------

    ymin, ymax = V[:, 1].min(), V[:, 1].max()
    zmin, zmax = V[:, 2].min(), V[:, 2].max()

    u = (V[:, 1] - ymin) / max(ymax - ymin, 1e-8)
    v = (V[:, 2] - zmin) / max(zmax - zmin, 1e-8)

    if MIRROR_HORIZONTAL:
        u = 1.0 - u

    px = left + u * (right - left)
    py = bottom - v * (bottom - top)

    photo_u = np.clip(px / max(W-1, 1), 0, 1)
    photo_v = np.clip(1 - py / max(H-1, 1), 0, 1)

    MARGIN = 0.002
    front_uv = np.column_stack([
        MARGIN + photo_u * (0.5 - 2*MARGIN),
        photo_v
    ])

    # ------------------------------------------------------------
    # 5. CYLINDRICAL UV FOR SIDES
    # ------------------------------------------------------------

    cx = 0.5 * (V[:, 0].min() + V[:, 0].max())
    cy = 0.5 * (V[:, 1].min() + V[:, 1].max())

    angle = np.arctan2(V[:, 1]-cy, V[:, 0]-cx)

    cyl_u = (angle + np.pi) / (2*np.pi)

    back_uv = np.column_stack([
        0.5 + MARGIN + cyl_u * (0.5 - 2*MARGIN),
        v
    ])

    # Standard rear UV for other hidden triangles.
    rear_uv = front_uv.copy()
    rear_uv[:, 0] += 0.5

    # ------------------------------------------------------------
    # 6. ASSIGN UV BY TRIANGLE
    # ------------------------------------------------------------

    # Exact V9-S FIX front classification.
    front_faces = (
        FRONT_SIGN * face_normals[:, 0] >= 0
    )

    # Only non-front side-facing triangles are modified.
    side_faces = (
        np.abs(face_normals[:, 0]) < SIDE_THRESHOLD
    ) & ~front_faces

    other_back_faces = (
        ~front_faces & ~side_faces
    )

    flat_ids = F.reshape(-1)

    new_vertices = V[flat_ids].copy()
    new_faces = np.arange(
        len(flat_ids), dtype=np.int64
    ).reshape(-1, 3)

    new_uv = front_uv[flat_ids].copy()
    uv_faces = new_uv.reshape(-1, 3, 2)

    # Other rear faces: use rear fabric panel.
    uv_faces[other_back_faces] = (
        rear_uv[F[other_back_faces]]
    )

    # Side faces: cylindrical fabric mapping.
    uv_faces[side_faces] = (
        back_uv[F[side_faces]]
    )

    # Handle cylindrical seam per triangle.
    # Clamp only seam-crossing side triangles to
    # one back-panel edge to avoid long UV streaks.
    for fi in np.where(side_faces)[0]:
        values = uv_faces[fi, :, 0]
        if values.max() - values.min() > 0.25:
            edge = 0.997 if np.mean(values) > 0.75 else 0.503
            uv_faces[fi, :, 0] = edge

    print("✅ Front preserved:", f"{front_faces.mean():.1%}")
    print("✅ Sides corrected:", f"{side_faces.mean():.1%}")
    print("✅ Other back faces:", f"{other_back_faces.mean():.1%}")

    # ------------------------------------------------------------
    # 7. BUILD FINAL TEXTURED GLB
    # ------------------------------------------------------------

    result = trimesh.Trimesh(
        vertices=new_vertices,
        faces=new_faces,
        process=False
    )

    material = PBRMaterial(
        baseColorTexture=atlas,
        baseColorFactor=[255, 255, 255, 255],
        metallicFactor=0.0,
        roughnessFactor=0.95,
        doubleSided=True
    )

    result.visual = TextureVisuals(
        uv=new_uv,
        material=material
    )

    # Preserve smooth normals.
    result.vertex_normals = normals[flat_ids].copy()

    # Upright for glTF viewer.
    rotation = trimesh.transformations.rotation_matrix(
        -np.pi / 2, [1, 0, 0]
    )
    result.apply_transform(rotation)

    glb_path = Path(output_glb)
    result.export(str(glb_path))

    print("✅ GLB saved:", glb_path)
    print("✅ Atlas saved:", atlas_path)

    return {"front_fraction": float(front_faces.mean()), "side_fraction": float(side_faces.mean()), "rear_texture": "synthetic_repeated_patch", "atlas": atlas_path.name}
