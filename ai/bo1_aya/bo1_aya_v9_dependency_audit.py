"""Offline, read-only V9 provenance audit. Never execute notebook cells or inference.

This is an audit utility, deliberately not a FULL DEPLOY package or readiness
probe. Finding compatible tensors is not proof of successful V9 inference.
"""
from __future__ import annotations

import argparse
import hashlib
import importlib.util
import json
import os
from pathlib import Path
import re
import zipfile


BO1_ROOT = Path(__file__).resolve().parent
EXCLUDED = {"bo1_aya_venv", "__pycache__", ".cache", ".git", "node_modules"}
STAGES = {68: "V7 training/save (DO NOT EXECUTE)",
          96: "V9-E training/save (DO NOT EXECUTE)",
          98: "V9-G training/save (DO NOT EXECUTE)",
          100: "V9-I hybrid geometry evaluation", 101: "V9-J real-image inference",
          102: "V9-K batch inference", 103: "V9-L segmented inference",
          105: "V9-N colored geometry", 110: "V9-S fixed UV projection",
          111: "V9-X FINAL photographic/synthetic UV atlas",
          125: "Historical V7 search", 126: "Recovery export"}


def sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        for chunk in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def notebook_inventory(path: Path) -> dict:
    """Index every source cell, ignoring embedded images, HTML and code outputs."""
    notebook = json.loads(path.read_text(encoding="utf-8"))
    cells = []
    for index, cell in enumerate(notebook["cells"]):
        raw = cell.get("source", [])
        source = raw if isinstance(raw, str) else "".join(raw)
        lines = source.splitlines()
        headings = [line.strip().lstrip("#").strip() for line in lines
                    if line.strip() and set(line.strip()) - set("#=-* ")]
        anchors = [{"line": number, "text": line.strip()}
                   for number, line in enumerate(lines, 1)
                   if re.search(r"load_state_dict|backbone_block_15|source_checkpoint|"
                                r"has_vertex_color|threshold=|resolution=|resize_foreground|"
                                r"FRONT_SIGN|SIDE_THRESHOLD|ATLAS_SIZE|REPEAT_[XY]", line)]
        cells.append({"index_zero_based": index, "cell_number_one_based": index + 1,
                      "type": cell["cell_type"], "title": " | ".join(headings[:2]),
                      "source_lines": len(lines),
                      "source_sha256": hashlib.sha256(source.encode()).hexdigest(),
                      "stage": STAGES.get(index), "anchors": anchors})
    return {"path": path.name, "sha256": sha256(path), "cell_count": len(cells),
            "cells": cells, "executed_cells_by_this_audit": 0}


def search_v7(root: Path) -> dict:
    """Search BO1 files and ZIP member names without extracting or changing them.

    Caches/virtualenvs are explicitly excluded, and access failures are retained
    so that an incomplete search can never be described as exhaustive.
    """
    found, archives, errors = [], [], []
    for directory, directories, files in os.walk(
        root, onerror=lambda error: errors.append(str(error.filename))
    ):
        directories[:] = [name for name in directories if name not in EXCLUDED]
        for name in files:
            path = Path(directory) / name
            relative = str(path.relative_to(root))
            if re.fullmatch(r"bo1_aya_v7_(best|last)\.(pt|pth|ckpt)", name, re.I):
                found.append(relative)
            if path.suffix.lower() == ".zip":
                try:
                    with zipfile.ZipFile(path) as archive:
                        members = [member for member in archive.namelist()
                                   if re.fullmatch(r"bo1_aya_v7_(best|last)\.(pt|pth|ckpt)",
                                                   Path(member).name, re.I)]
                    archives.append({"path": relative, "v7_members": members})
                except (OSError, zipfile.BadZipFile) as error:
                    errors.append(f"{relative}: {type(error).__name__}")
    return {"files": found, "archives": archives, "unreadable": errors,
            "excluded_directory_names": sorted(EXCLUDED)}


def checkpoint_inventory(path: Path) -> dict:
    """Read tensors safely on CPU, never import checkpoint-supplied code."""
    import torch

    checkpoint = torch.load(path, map_location="cpu", weights_only=True)
    if not isinstance(checkpoint, dict):
        raise ValueError("Expected a checkpoint dictionary")
    modules = {}
    for key, value in checkpoint.items():
        if isinstance(value, dict) and value and all(
            isinstance(tensor, torch.Tensor) for tensor in value.values()
        ):
            modules[key] = {"tensors": len(value),
                            "parameters": sum(tensor.numel() for tensor in value.values()),
                            "shapes": {name: list(tensor.shape)
                                       for name, tensor in value.items()}}
    return {"filename": path.name, "bytes": path.stat().st_size, "sha256": sha256(path),
            "keys": list(checkpoint), "modules": modules,
            "source_checkpoint": checkpoint.get("source_checkpoint"),
            "depth_factor": checkpoint.get("depth_factor")}


def assess_v7_modules(module_names: set[str]) -> dict:
    """V9-G replaces V7 decoder, never V7 block 15 or post_processor.

    Even a complete module list requires subsequent strict shape/key loading,
    provenance verification and a new-photo inference test.
    """
    required = {"backbone_block_15", "post_processor"}
    return {"missing_v7_modules": sorted(required - module_names),
            "full_deploy_verified": False,
            "note": "Module names alone cannot establish V7 identity or functional inference."}


def build_audit(root: Path, notebook: Path) -> dict:
    recovery = root / "bo1_aya_models/BO1_AYA_V9X_PIPELINE_RECOVERY"
    checkpoints = [checkpoint_inventory(path) for path in sorted(
        (recovery / "checkpoints").rglob("*.pt"))]
    search = search_v7(root)
    candidates = [checkpoint_inventory(root / path) for path in search["files"]]
    return {"status": "NOT_VERIFIED_FOR_DEPLOYMENT", "training_performed": False,
            "inference_performed": False, "package_created": False,
            "notebook": notebook_inventory(notebook), "v7_search": search,
            "checkpoints": checkpoints,
            "v7_candidates": [{"checkpoint": item,
                               "assessment": assess_v7_modules(set(item["modules"]))}
                              for item in candidates],
            "v7_dependency": {"required_modules": ["backbone_block_15", "post_processor"],
                              "candidate_files_found": len(candidates),
                              "full_deploy_verified": False},
            "dependencies_present": {name: importlib.util.find_spec(name) is not None
                                     for name in ("torch", "transformers", "trimesh", "rembg",
                                                  "onnxruntime", "torchmcubes", "cv2", "scipy")},
            "qualification": "Inspection only; no model loading, rendering, HTTP or asset substitution."}


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--notebook", type=Path)
    parser.add_argument("--output", type=Path)
    args = parser.parse_args()
    notebooks = sorted(BO1_ROOT.glob("*Finetuning*v2*.ipynb"))
    if args.notebook is None and len(notebooks) != 1:
        parser.error("Specify the exact notebook with --notebook")
    notebook = (args.notebook or notebooks[0]).resolve()
    if not notebook.is_relative_to(BO1_ROOT):
        parser.error("Notebook must be inside BO1")
    if args.output:
        output = args.output.resolve()
        if not output.is_relative_to(BO1_ROOT) or not output.name.startswith("bo1_aya_"):
            parser.error("Output must be BO1-local with a bo1_aya_ prefix")
        if output.exists():
            parser.error("Refusing to overwrite an existing audit or user file")
    report = build_audit(BO1_ROOT, notebook)
    payload = json.dumps(report, indent=2, ensure_ascii=False)
    if args.output:
        with output.open("x", encoding="utf-8") as stream:
            stream.write(payload + "\n")
        print(f"Audit written: {output.name}; V9 inference has NOT been verified.")
    else:
        print(payload)


if __name__ == "__main__":
    main()
