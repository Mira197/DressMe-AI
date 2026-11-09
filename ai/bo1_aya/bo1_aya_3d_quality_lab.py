r"""Offline, opt-in V5 comparisons. Never changes production settings or weights.

Example: python -m ai.bo1_aya.bo1_aya_3d_quality_lab --image shirt=C:\photo.png
All output is new, ignored BO1 storage; originals are read-only. No API writes.
"""
from __future__ import annotations

import argparse
from contextlib import contextmanager
import ctypes
from datetime import datetime, timezone
from hashlib import sha256
import json
import os
from pathlib import Path
import struct
from threading import Event, Thread
from time import perf_counter

import numpy as np
from PIL import Image, ImageOps

from ai.bo1_aya.bo1_aya_3d_studio_service import BO1_ROOT, BO1AyaTripoSRV5Service, validate_glb


def file_fingerprint(path: Path) -> str:
    digest = sha256()
    with path.open("rb") as source:
        for chunk in iter(lambda: source.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def working_set_bytes() -> int:
    """Current process RSS, not the lifetime peak. Windows only; no extra deps."""
    from ctypes import wintypes
    class Counters(ctypes.Structure):
        _fields_ = [("cb", wintypes.DWORD), ("PageFaultCount", wintypes.DWORD)] + [
            (name, ctypes.c_size_t) for name in (
                "PeakWorkingSetSize", "WorkingSetSize", "QuotaPeakPagedPoolUsage",
                "QuotaPagedPoolUsage", "QuotaPeakNonPagedPoolUsage", "QuotaNonPagedPoolUsage",
                "PagefileUsage", "PeakPagefileUsage")]
    counters = Counters()
    counters.cb = ctypes.sizeof(counters)
    kernel = ctypes.WinDLL("kernel32", use_last_error=True)
    kernel.GetCurrentProcess.restype = wintypes.HANDLE
    query = ctypes.WinDLL("psapi", use_last_error=True).GetProcessMemoryInfo
    query.argtypes = [wintypes.HANDLE, ctypes.POINTER(Counters), wintypes.DWORD]
    if not query(kernel.GetCurrentProcess(), ctypes.byref(counters), counters.cb):
        raise ctypes.WinError(ctypes.get_last_error())
    return counters.WorkingSetSize


@contextmanager
def measured():
    """Sample process RSS every 50ms. Peaks can miss shorter allocations."""
    started = perf_counter()
    baseline = working_set_bytes()
    samples = [baseline]
    stop = Event()
    def sample():
        while not stop.wait(.05):
            samples.append(working_set_bytes())
    worker = Thread(target=sample, daemon=True)
    worker.start()
    result = {}
    try:
        yield result
    finally:
        samples.append(working_set_bytes())
        stop.set()
        worker.join()
        result.update(seconds=round(perf_counter() - started, 4),
                      rss_start_mib=round(baseline / 2**20, 2),
                      rss_peak_mib=round(max(samples) / 2**20, 2),
                      rss_peak_delta_mib=round((max(samples) - baseline) / 2**20, 2))


def clean_foreground(rgba: Image.Image, ratio: float) -> tuple[Image.Image, dict]:
    """Experimental component cleanup and inclusive, alpha-supported bbox.

    RGB is never modified. Only tiny disconnected mask islands are removed;
    genuine detached details may be lost, so this is not production segmentation.
    """
    from scipy import ndimage
    if ratio not in {.75, .85, .90}:
        raise ValueError("Unsupported experimental foreground ratio")
    array = np.array(rgba.convert("RGBA"), copy=True)
    labels, count = ndimage.label(array[..., 3] >= 16)
    sizes = np.bincount(labels.ravel())
    if count == 0:
        raise ValueError("No supported foreground")
    largest = int(sizes[1:].max())
    keep = sizes >= max(4, largest * .001)
    keep[0] = False
    mask = keep[labels]
    removed = int(np.count_nonzero((array[..., 3] > 0) & ~mask))
    array[~mask, 3] = 0
    y, x = np.where(mask)
    # Inclusive end, with a two-pixel safety margin around the supported mask.
    x0, x1 = max(0, x.min() - 2), min(array.shape[1], x.max() + 3)
    y0, y1 = max(0, y.min() - 2), min(array.shape[0], y.max() + 3)
    crop = array[y0:y1, x0:x1]
    side = int(np.ceil(max(crop.shape[:2]) / ratio))
    canvas = np.zeros((side, side, 4), dtype=np.uint8)
    top, left = (side - crop.shape[0]) // 2, (side - crop.shape[1]) // 2
    canvas[top:top + crop.shape[0], left:left + crop.shape[1]] = crop
    return Image.fromarray(canvas), {"removed_mask_pixels": removed,
                                   "components": count, "bbox_xyxy": [int(v) for v in (x0, y0, x1, y1)]}


def composite(rgba: Image.Image) -> Image.Image:
    array = np.asarray(rgba).astype(np.float32) / 255
    rgb = array[..., :3] * array[..., 3:] + (1 - array[..., 3:]) * .5
    return Image.fromarray((rgb * 255).astype(np.uint8))


def srgb_to_linear(rgb):
    rgb = np.asarray(rgb, dtype=np.float32)
    if not np.isfinite(rgb).all() or np.any((rgb < 0) | (rgb > 1)):
        raise ValueError("Expected finite RGB in [0,1]")
    return np.where(rgb <= .04045, rgb / 12.92, ((rgb + .055) / 1.055) ** 2.4)


def linear_color_glb(mesh, path: Path):
    """Diagnostic sRGB→linear encoding only, not recoloring or new detail.

    TripoSR's RGB training transfer function is not established by the export.
    Keep this separate candidate until independently confirmed.
    Float color accessors avoid 8-bit linear quantization of dark colors.
    """
    rgba = mesh.visual.vertex_colors.astype(np.float32) / 255
    rgba[:, :3] = srgb_to_linear(rgba[:, :3])
    arrays = [np.asarray(mesh.vertices, dtype="<f4"), np.asarray(mesh.vertex_normals, dtype="<f4"),
              np.asarray(rgba, dtype="<f4"), np.asarray(mesh.faces, dtype="<u4").ravel()]
    blob = b""; views = []; accessors = []
    for i, arr in enumerate(arrays):
        views.append({"buffer": 0, "byteOffset": len(blob), "byteLength": arr.nbytes})
        blob += arr.tobytes()
        accessor = {"bufferView": i, "componentType": 5125 if i == 3 else 5126,
                    "count": len(arr), "type": ["VEC3", "VEC3", "VEC4", "SCALAR"][i]}
        if i == 0:
            accessor.update(min=arr.min(axis=0).tolist(), max=arr.max(axis=0).tolist())
        accessors.append(accessor)
    tree = {"asset": {"version": "2.0", "generator": "BO1 experimental transfer-function comparison"},
            "scene": 0, "scenes": [{"nodes": [0]}], "nodes": [{"mesh": 0}],
            "meshes": [{"primitives": [{"attributes": {"POSITION": 0, "NORMAL": 1, "COLOR_0": 2},
                                         "indices": 3, "material": 0}]}],
            "materials": [{"pbrMetallicRoughness": {"baseColorFactor": [1, 1, 1, 1],
                                                     "metallicFactor": 0, "roughnessFactor": 1}}],
            "buffers": [{"byteLength": len(blob)}], "bufferViews": views, "accessors": accessors}
    data = json.dumps(tree).encode(); data += b" " * (-len(data) % 4)
    path.write_bytes(struct.pack("<4sII", b"glTF", 2, 28 + len(data) + len(blob)) +
                     struct.pack("<II", len(data), 0x4E4F534A) + data +
                     struct.pack("<II", len(blob), 0x004E4942) + blob)
    validate_glb(path)


def mesh_stats(mesh):
    """Descriptive mesh measures, never accuracy against unknown true geometry."""
    lap = mesh.vertices - mesh.vertex_neighbors_mean if hasattr(mesh, "vertex_neighbors_mean") else None
    if lap is None:
        from trimesh.smoothing import laplacian_calculation
        lap = mesh.vertices - laplacian_calculation(mesh).dot(mesh.vertices)
    diagonal = float(np.linalg.norm(mesh.extents))
    return {"vertices": len(mesh.vertices), "faces": len(mesh.faces),
            "bounds": mesh.bounds.tolist(), "components": int(len(mesh.split(only_watertight=False))),
            "watertight": bool(mesh.is_watertight),
            "laplacian_rms_over_diagonal": float(np.sqrt(np.mean(np.sum(lap**2, axis=1))) / diagonal),
            "vertex_rgb_mean": mesh.visual.vertex_colors[:, :3].mean(axis=0).tolist()}


def smooth_copy(mesh):
    from trimesh.smoothing import filter_taubin
    result = mesh.copy()
    colors = mesh.visual.vertex_colors.copy()
    filter_taubin(result, lamb=.2, nu=.21, iterations=4)
    result.visual.vertex_colors = colors
    displacement = np.linalg.norm(result.vertices - mesh.vertices, axis=1)
    maximum = float(displacement.max() / np.linalg.norm(mesh.extents))
    if maximum > .01:
        raise ValueError("Candidate smoothing exceeds 1% of bounding-box diagonal")
    return result, {"max_displacement_over_diagonal": maximum,
                    "mean_displacement": float(displacement.mean()),
                    "colors_unchanged": bool(np.array_equal(colors, result.visual.vertex_colors))}


def run(images: dict[str, Path], output: Path):
    import torch
    import trimesh
    output.mkdir(parents=True, exist_ok=False)
    os.environ.update(BO1_3D_DEVICE="cpu", BO1_3D_ALLOW_CPU="1", HF_HUB_OFFLINE="1", TRANSFORMERS_OFFLINE="1")
    torch.set_num_threads(6)
    service = BO1AyaTripoSRV5Service()
    records = []
    try:
        with measured() as loading:
            model = service._load_model("cpu")
        from tsr.utils import remove_background, resize_foreground
        report = {"real_inference": True, "device": "cpu", "threads": 6,
                  "model_load": loading, "records": records,
                  "memory_note": "50ms sampled process RSS; shared model, warm sequential cases; not isolated allocator peaks",
                  "production_defaults_changed": False}
        from importlib.metadata import version
        report["versions"] = {name: version(name) for name in ("torch", "transformers", "numpy", "trimesh", "rembg", "onnxruntime", "scipy")}
        weights = service.full_export / "model/model.ckpt" if service.full_export else service.checkpoint
        report["checkpoint_sha256"] = file_fingerprint(weights)
        report["mesh_threshold"] = 25.0
        for label, path in images.items():
            print("IMAGE", label, flush=True)
            with Image.open(path) as source:
                source = ImageOps.exif_transpose(source).convert("RGBA")
                source.thumbnail((1536, 1536), Image.Resampling.LANCZOS)
                source.save(output / f"bo1_aya_{label}_source.png")
                with measured() as segmentation:
                    segmented = remove_background(source, service._session)
            segmented.save(output / f"bo1_aya_{label}_mask.png")
            cases = [("baseline", .85), ("clean", .75), ("clean", .85), ("clean", .90)]
            for prep, ratio in cases:
                with measured() as preparation:
                    rgba, mask_info = (resize_foreground(segmented, ratio), {}) if prep == "baseline" else clean_foreground(segmented, ratio)
                    conditioning = composite(rgba)
                tag = f"{label}_{prep}_{int(ratio*100)}"
                conditioning.save(output / f"bo1_aya_{tag}_input.png")
                with torch.inference_mode(), measured() as inference:
                    codes = model([conditioning], device="cpu")
                for resolution in ((128, 192, 256) if prep == "baseline" else (128,)):
                    name = f"{tag}_r{resolution}"
                    with torch.inference_mode(), measured() as extraction:
                        mesh = model.extract_mesh(codes, has_vertex_color=True, resolution=resolution)[0]
                    if not len(mesh.faces):
                        raise ValueError("No real mesh extracted")
                    mesh.apply_transform(trimesh.transformations.rotation_matrix(-np.pi / 2, [1, 0, 0]))
                    glb = output / f"bo1_aya_{name}.glb"
                    with measured() as exporting:
                        mesh.export(glb, file_type="glb"); validate_glb(glb)
                    record = {"image": label, "source_sha256": sha256(path.read_bytes()).hexdigest(),
                              "variant": name, "preprocessing": prep, "foreground_ratio": ratio,
                              "resolution": resolution, "file": glb.name,
                              "input": f"bo1_aya_{tag}_input.png", "source": f"bo1_aya_{label}_source.png",
                              "segmentation": segmentation, "preparation": preparation, "mask_info": mask_info,
                              "inference": inference, "extraction": extraction, "export": exporting,
                              **mesh_stats(mesh)}
                    records.append(record)
                    if prep == "baseline" and resolution == 128:
                        with measured() as smoothing:
                            smoothed, smoothing_info = smooth_copy(mesh)
                            smooth_path = output / f"bo1_aya_{name}_smooth.glb"
                            smoothed.export(smooth_path, file_type="glb"); validate_glb(smooth_path)
                        records.append({**record, **mesh_stats(smoothed), "variant": name + "_smooth",
                                        "file": smooth_path.name, "smoothing": {**smoothing, **smoothing_info}})
                        color_path = output / f"bo1_aya_{name}_linear.glb"
                        linear_color_glb(mesh, color_path)
                        records.append({**record, "variant": name + "_linear", "file": color_path.name,
                                        "color_hypothesis": "Treat predicted RGB as sRGB; encode glTF linear COLOR_0. Not established by checkpoint metadata."})
                    (output / "bo1_aya_results.json").write_text(json.dumps(report, indent=2), encoding="utf-8")
                    print("CASE", name, record["vertices"], record["faces"], extraction, flush=True)
                    del mesh
                del codes
        return report
    finally:
        service.close()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--image", action="append", required=True, help="short_label=authorized_local_path")
    parser.add_argument("--output", type=Path)
    args = parser.parse_args()
    images = {}
    for spec in args.image:
        label, path = spec.split("=", 1)
        if not label or not label.replace("_", "").isalnum() or label in images:
            parser.error("Labels must be unique alphanumeric names")
        images[label] = Path(path).resolve()
        if not images[label].is_file():
            parser.error("An explicitly supplied input image is missing")
    output = args.output or BO1_ROOT / ".cache/bo1_aya_3d_quality" / datetime.now(timezone.utc).strftime("bo1_aya_run_%Y%m%d_%H%M%S")
    if not output.resolve().is_relative_to((BO1_ROOT / ".cache/bo1_aya_3d_quality").resolve()):
        parser.error("Output must stay inside BO1's ignored quality-lab directory")
    run(images, output)
    print("RESULTS", output, flush=True)


if __name__ == "__main__":
    main()
