"""Conservative copy-only smoothing; no topology edits, colors or model calls."""
from __future__ import annotations

import numpy as np


def conservative_smooth_copy(mesh):
    """Pin boundary/sharp edges; bound movement by local edges and global size.

    Preserves connectivity (including handles/holes), vertex colors and indices.
    No method here can certify physical shape accuracy or absence of all
    self-intersections. Small displacements and normal checks limit the risk.
    """
    from trimesh.smoothing import laplacian_calculation
    if not len(mesh.faces) or len(mesh.vertices) > 500_000 or len(mesh.faces) > 1_000_000:
        raise ValueError("Mesh is empty or exceeds refinement limits")
    original = np.array(mesh.vertices, copy=True)
    diagonal = float(np.linalg.norm(mesh.extents))
    if not np.isfinite(original).all() or diagonal <= 0:
        raise ValueError("Invalid mesh geometry")
    edges = mesh.edges_unique
    counts = np.bincount(mesh.edges_unique_inverse, minlength=len(edges))
    pinned = np.zeros(len(original), dtype=bool)
    pinned[edges[counts != 2].ravel()] = True
    for axis in range(3):
        pinned |= np.isclose(original[:, axis], mesh.bounds[0, axis], atol=diagonal * 1e-10, rtol=0)
        pinned |= np.isclose(original[:, axis], mesh.bounds[1, axis], atol=diagonal * 1e-10, rtol=0)
    if len(mesh.face_adjacency_edges):
        pinned[mesh.face_adjacency_edges[mesh.face_adjacency_angles > np.deg2rad(45)].ravel()] = True
    lengths = np.linalg.norm(original[edges[:, 0]] - original[edges[:, 1]], axis=1)
    shortest = np.full(len(original), np.inf)
    np.minimum.at(shortest, edges[:, 0], lengths)
    np.minimum.at(shortest, edges[:, 1], lengths)
    cap = np.minimum(shortest * .1, diagonal * .001)
    cap[~np.isfinite(cap)] = 0
    laplacian = laplacian_calculation(mesh)
    def roughness(vertices):
        return float(np.sqrt(np.mean(np.sum((vertices - laplacian.dot(vertices)) ** 2, axis=1))) / diagonal)
    def bounded(candidate):
        delta = candidate - original
        size = np.linalg.norm(delta, axis=1)
        delta *= np.minimum(1, cap / np.maximum(size, 1e-15))[:, None]
        delta[pinned] = 0
        return original + delta
    points = original.copy()
    for step in (.2, -.21, .2, -.21):
        points += step * (laplacian.dot(points) - points)
        points = bounded(points)
    if roughness(points) > roughness(original):
        candidates = [bounded(original + step * (laplacian.dot(original) - original)) for step in (.1, .05, .01)]
        points = min([original, *candidates], key=roughness)
    result = mesh.copy()
    colors = mesh.visual.vertex_colors.copy()
    for _ in range(8):
        result.vertices = points
        valid = mesh.area_faces > 1e-15
        if np.all(np.einsum("ij,ij->i", mesh.face_normals[valid], result.face_normals[valid]) > 0):
            break
        points = original + (points - original) * .5
    else:
        raise ValueError("Refinement rejected: surface orientation changed")
    result.visual.vertex_colors = colors
    displacement = np.linalg.norm(result.vertices - original, axis=1)
    stats = {"method": "bounded_taubin_v1", "vertices": len(original), "faces": len(mesh.faces),
             "pinned_vertices": int(pinned.sum()), "max_displacement_over_diagonal": float(displacement.max() / diagonal),
             "bounds_change_over_diagonal": float(np.max(np.abs(result.bounds - mesh.bounds)) / diagonal),
             "roughness_before": roughness(original), "roughness_after": roughness(result.vertices),
             "vertex_colors_preserved": bool(np.array_equal(colors, result.visual.vertex_colors)),
             "topology_preserved": bool(np.array_equal(result.faces, mesh.faces)),
             "accuracy_improvement_established": False}
    return result, stats
