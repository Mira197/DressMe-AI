"""Offline demo multimodal workflow tests; real CLIP is opt-in only."""

from __future__ import annotations

import os
from pathlib import Path
from uuid import uuid4

import pytest
from PIL import Image

import ai.bo1_aya.bo1_aya_demo_cli as demo
from ai.bo1_aya.bo1_aya_confirmation_contracts import Decision
from ai.bo1_aya.bo1_aya_contracts import AgentRequest
from ai.bo1_aya.bo1_aya_models import IndexingStatus
from ai.bo1_aya.bo1_aya_test_agent import ScriptedModel, _answer, _call
from ai.bo1_aya.bo1_aya_test_demo_cli import isolated_demo
from ai.bo1_aya.bo1_aya_vector_repository import AuthenticatedUser, BO1VectorRepository
from ai.bo1_aya.bo1_aya_visual_analyzer import BO1VisualAnalysis, BO1VisualAnalyzer


class OfflineAnalyzer:
    """Deterministic stand-in; never claims its vector came from CLIP."""

    _validate_image = staticmethod(BO1VisualAnalyzer._validate_image)

    def analyze(self, path):
        return BO1VisualAnalysis(
            image_path=str(path), embedding=[1.0] + [0.0] * 511,
            category_matches=[
                {"category": "jacket", "score": 0.8},
                {"category": "coat", "score": 0.7},
                {"category": "shirt", "score": 0.3},
            ], predicted_category="jacket", category_provenance="predicted",
            ambiguous=False, abstained=False, score_margin=0.1,
        )


def _image(path: Path) -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    Image.new("RGB", (12, 12), "black").save(path)
    return path


def test_reviewed_image_is_indexed_idempotent_and_persists(isolated_demo):
    path = _image(demo.DEMO_IMAGE_ROOT / "bo1_aya_jacket.png")
    output = []
    with demo.BO1DemoCLI(llm=ScriptedModel([]), analyzer=OfflineAnalyzer()) as cli:
        cli.process_line(f'/add-image "{path}"', output.append)
        assert cli.multimodal.pending is not None
        assert cli.multimodal.wardrobe.list_garments(cli.principal) == []
        assert "suggestion only" in output[-1]
        cli.process_line("/confirm-image jacket black casual winter", output.append)
        items = cli.multimodal.wardrobe.list_garments(cli.principal)
        assert len(items) == 1 and items[0].indexing_status is IndexingStatus.INDEXED
        assert set(items[0].metadata.attribute_provenance) == {"category", "color", "style", "season"}
        garment_id = items[0].metadata.garment_id
        assert BO1VectorRepository(cli.runner.qdrant).get_garment_vector(cli.principal, garment_id) is not None
        cli.process_line(f'/add-image "{path}"', output.append)
        cli.process_line("/confirm-image jacket black casual winter", output.append)
        assert len(cli.multimodal.wardrobe.list_garments(cli.principal)) == 1
    with demo.BO1DemoCLI(llm=ScriptedModel([]), analyzer=OfflineAnalyzer()) as cli:
        assert cli.multimodal.wardrobe.get_garment(cli.principal, garment_id) is not None
        assert BO1VectorRepository(cli.runner.qdrant).get_garment_vector(cli.principal, garment_id) is not None


def test_image_paths_formats_review_and_search_isolation(isolated_demo, monkeypatch):
    path = _image(demo.DEMO_IMAGE_ROOT / "bo1_aya_jacket.png")
    outside = _image(isolated_demo / "bo1_aya_outside.png")
    invalid = demo.DEMO_IMAGE_ROOT / "bo1_aya_bad.png"
    invalid.write_bytes(b"not an image")
    with demo.BO1DemoCLI(llm=ScriptedModel([]), analyzer=OfflineAnalyzer()) as cli:
        assert cli._resolve_demo_image_ref(path.name) == path.resolve()
        with pytest.raises(PermissionError):
            cli._resolve_demo_image_ref(str(outside))
        with pytest.raises(PermissionError):
            cli.multimodal.stage(str(outside))
        with pytest.raises(ValueError):
            cli.multimodal.stage(str(invalid))
        cli.multimodal.stage(str(path))
        with pytest.raises(ValueError):
            cli.multimodal.save("")
        assert cli.multimodal.wardrobe.list_garments(cli.principal) == []
        item = cli.multimodal.save("jacket")
        hits = cli.multimodal.search_image(str(path))
        assert [hit.garment_id for hit in hits] == [item.metadata.garment_id]
        other = AuthenticatedUser(uuid4())
        assert BO1VectorRepository(cli.runner.qdrant).search_similar(other, [1.0] + [0.0] * 511) == []
        assert cli.multimodal.similar(item.metadata.garment_id) == []
        monkeypatch.setattr("ai.bo1_aya.bo1_aya_multimodal_search.encode_text_query", lambda _: [1.0] + [0.0] * 511)
        assert [hit.garment_id for hit in cli.multimodal.search_text("black jacket")] == [item.metadata.garment_id]


def test_soft_delete_excludes_image_and_text_results(isolated_demo, monkeypatch):
    path = _image(demo.DEMO_IMAGE_ROOT / "bo1_aya_jacket.png")
    model = ScriptedModel([_call("request_confirmation", {
        "action": "delete_garment", "target_garment_ids": [], "reason": "placeholder",
    }, 1)])
    with demo.BO1DemoCLI(llm=model, analyzer=OfflineAnalyzer()) as cli:
        cli.multimodal.stage(str(path))
        item = cli.multimodal.save("jacket")
        model.outputs[0].tool_calls[0]["args"]["target_garment_ids"] = [str(item.metadata.garment_id)]
        request = AgentRequest(user_id=cli.principal.user_id, session_id=cli.session_id, message="Delete jacket")
        response = cli.runner.submit(request)
        assert response.confirmation is not None
        cli.runner.resume_confirmation(cli.principal, response.confirmation.confirmation_id,
                                       session_id=cli.session_id, decision=Decision.APPROVE)
        assert cli.multimodal.search_image(str(path)) == []
        assert cli.multimodal.duplicate_candidates([1.0] + [0.0] * 511) == []
        monkeypatch.setattr("ai.bo1_aya.bo1_aya_multimodal_search.encode_text_query", lambda _: [1.0] + [0.0] * 511)
        assert cli.multimodal.search_text("black jacket") == []


def test_external_business_change_does_not_make_cached_list_current(isolated_demo):
    model = ScriptedModel([
        _call("list_wardrobe", {}, 1), _answer("Le dressing est vide."),
        _answer("Le dressing est toujours vide."),
        _call("list_wardrobe", {}, 2), _answer("Il y a trois vêtements."),
    ])
    output: list[str] = []
    with demo.BO1DemoCLI(llm=model) as cli:
        cli.process_line("Liste mon dressing", output.append)
        assert "Le dressing est vide." in output
        cli.process_line("/seed-demo", output.append)  # External to LangGraph conversation.
        cli.process_line("Et maintenant ?", output.append)
        assert "Le dressing est toujours vide." not in output
        assert any("dernière lecture vérifiée" in line for line in output)
        cli.process_line("Relis le dressing", output.append)
        assert "Il y a trois vêtements." in output
        assert len(cli.multimodal.wardrobe.list_garments(cli.principal)) == 3


@pytest.mark.skipif(os.environ.get("BO1_RUN_CLIP_INTEGRATION") != "1", reason="set BO1_RUN_CLIP_INTEGRATION=1 for real CLIP")
def test_real_clip_image_vector_in_explicit_opt_in(isolated_demo):
    path = _image(demo.DEMO_IMAGE_ROOT / "bo1_aya_real_clip.png")
    with demo.BO1DemoCLI(llm=ScriptedModel([])) as cli:
        staged = cli.multimodal.stage(str(path))
        assert len(staged.analysis.embedding) == 512
        assert staged.analysis.clip_model == "openai/clip-vit-base-patch32"
        saved = cli.multimodal.save(staged.analysis.predicted_category or "jacket")
        assert saved.indexing_status is IndexingStatus.INDEXED
