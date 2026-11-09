"""Synthetic offline checks; these do not validate real V9 reconstruction."""
import hashlib
import json
from pathlib import Path
import zipfile

import pytest
import torch

from ai.bo1_aya.bo1_aya_v9_dependency_audit import (
    assess_v7_modules, build_audit, checkpoint_inventory, notebook_inventory, search_v7,
)


def test_source_index_never_executes_notebook_or_outputs(tmp_path):
    marker = tmp_path / "must_not_exist"
    notebook = tmp_path / "bo1_aya_test.ipynb"
    source = f"from pathlib import Path\nPath({str(marker)!r}).touch()\n"
    notebook.write_text(json.dumps({"cells": [{"cell_type": "code", "source": source,
        "outputs": [{"text": "not indexed; could contain private notebook output"}]}]}))
    result = notebook_inventory(notebook)
    assert not marker.exists()
    assert result["executed_cells_by_this_audit"] == 0
    assert result["cells"][0]["source_sha256"] == hashlib.sha256(source.encode()).hexdigest()
    assert "outputs" not in result["cells"][0]


def test_cell_numbers_and_line_anchors(tmp_path):
    notebook = tmp_path / "bo1_aya_test.ipynb"
    notebook.write_text(json.dumps({"cells": [
        {"cell_type": "markdown", "source": ["Intro"]},
        {"cell_type": "code", "source": ["# Load\n", "model.load_state_dict(weights)\n"]}]}))
    cell = notebook_inventory(notebook)["cells"][1]
    assert cell["index_zero_based"] == 1
    assert cell["cell_number_one_based"] == 2
    assert cell["anchors"] == [{"line": 2, "text": "model.load_state_dict(weights)"}]


def test_search_discovers_v7_in_file_and_zip_without_extracting(tmp_path):
    weights = tmp_path / "bo1_aya_v7_best.pt"
    weights.write_bytes(b"synthetic, not a real checkpoint")
    archive = tmp_path / "bo1_aya_backup.zip"
    with zipfile.ZipFile(archive, "w") as stream:
        stream.writestr("backup/bo1_aya_v7_last.pt", "synthetic")
    before = sorted(p.name for p in tmp_path.iterdir())
    result = search_v7(tmp_path)
    assert result["files"] == [weights.name]
    assert result["archives"][0]["v7_members"] == ["backup/bo1_aya_v7_last.pt"]
    assert sorted(p.name for p in tmp_path.iterdir()) == before


def test_v5_is_not_a_v7_candidate(tmp_path):
    (tmp_path / "bo1_aya_v5_best.pt").write_bytes(b"not V7")
    result = search_v7(tmp_path)
    assert result["files"] == []
    assert assess_v7_modules({"post_processor", "decoder"})["missing_v7_modules"] == ["backbone_block_15"]


def test_decoder_checkpoint_cannot_replace_v7_modules(tmp_path):
    path = tmp_path / "bo1_aya_v9g_best.pt"
    torch.save({"decoder": {"layers.0.weight": torch.ones(2, 3)},
                "source_checkpoint": "bo1_aya_v7_best.pt"}, path)
    before = path.read_bytes()
    result = checkpoint_inventory(path)
    assert result["modules"]["decoder"]["parameters"] == 6
    assert result["source_checkpoint"] == "bo1_aya_v7_best.pt"
    assert assess_v7_modules(set(result["modules"]))["missing_v7_modules"] == [
        "backbone_block_15", "post_processor"]
    assert path.read_bytes() == before


def test_complete_module_names_are_never_inference_proof():
    result = assess_v7_modules({"backbone_block_15", "post_processor", "decoder"})
    assert result["missing_v7_modules"] == []
    assert result["full_deploy_verified"] is False


def test_audit_does_not_create_package_or_declare_success(tmp_path):
    notebook = tmp_path / "bo1_aya_test.ipynb"
    notebook.write_text(json.dumps({"cells": []}))
    before = set(tmp_path.iterdir())
    result = build_audit(tmp_path, notebook)
    assert result["package_created"] is False
    assert result["inference_performed"] is False
    assert result["training_performed"] is False
    assert result["status"] == "NOT_VERIFIED_FOR_DEPLOYMENT"
    assert result["v7_dependency"]["candidate_files_found"] == 0
    assert set(tmp_path.iterdir()) == before


def test_non_dictionary_checkpoint_is_rejected(tmp_path):
    path = tmp_path / "bo1_aya_bad.pt"
    torch.save(torch.ones(1), path)
    with pytest.raises(ValueError, match="dictionary"):
        checkpoint_inventory(path)
