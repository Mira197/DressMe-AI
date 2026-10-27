"""Strict tool contracts and real isolated SQLite/Qdrant tool-flow tests."""

from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory
from uuid import uuid4

import pytest
from pydantic import ValidationError

from ai.bo1_aya.bo1_aya_config import BO1Settings
from ai.bo1_aya.bo1_aya_contracts import AttributeProvenance, ConfirmationAction
from ai.bo1_aya.bo1_aya_database import BO1Database
from ai.bo1_aya.bo1_aya_dataset_loader import PRIVATE_CACHE
from ai.bo1_aya.bo1_aya_garment_repository import GarmentRepository
from ai.bo1_aya.bo1_aya_qdrant_service import BO1QdrantService
from ai.bo1_aya.bo1_aya_tool_contracts import (
    AddGarmentInput, AnalyzeGarmentInput, CheckDuplicatesInput, FindSimilarInput,
    ListWardrobeInput, RequestConfirmationInput, SearchWardrobeInput, ToolResult,
    ToolStatus, UpdateGarmentInput,
)
from ai.bo1_aya.bo1_aya_tools import BO1Tools
from ai.bo1_aya.bo1_aya_vector_repository import AuthenticatedUser, BO1VectorRepository
from ai.bo1_aya.bo1_aya_visual_analyzer import BO1VisualAnalysis
from ai.bo1_aya.bo1_aya_wardrobe_service import WardrobeService


def _analysis() -> BO1VisualAnalysis:
    return BO1VisualAnalysis(
        image_path="test.jpg", embedding=[1.0] + [0.0] * 511,
        category_matches=[
            {"category": "coat", "score": 0.9},
            {"category": "jacket", "score": 0.5},
            {"category": "shirt", "score": 0.1},
        ],
        predicted_category="coat", category_provenance=AttributeProvenance.PREDICTED,
        ambiguous=False, abstained=False, score_margin=0.4,
    )


class StubAnalyzer:
    def analyze(self, path: str | Path) -> BO1VisualAnalysis:
        if Path(path).name == "missing.jpg":
            raise FileNotFoundError("missing.jpg")
        return _analysis()


@pytest.fixture
def tool_stack():
    PRIVATE_CACHE.mkdir(parents=True, exist_ok=True)
    with TemporaryDirectory(prefix="bo1_aya_tools_", dir=PRIVATE_CACHE) as temporary:
        root = Path(temporary)
        settings = BO1Settings.model_validate({
            "BO1_QDRANT_MODE": "local",
            "BO1_QDRANT_LOCAL_PATH": root / "bo1_aya_qdrant_data",
        })
        with BO1Database(root / "bo1_aya_tools.sqlite3") as database, BO1QdrantService(settings) as qdrant:
            vectors = BO1VectorRepository(qdrant)
            wardrobe = WardrobeService(GarmentRepository(database), vectors)
            alice, bob = AuthenticatedUser(uuid4()), AuthenticatedUser(uuid4())
            def resolve(ref: str) -> Path:
                if ref not in {"test.jpg", "missing.jpg"}:
                    raise PermissionError("image reference is not authorized")
                return Path(ref)

            yield (
                BO1Tools(alice, wardrobe, vectors, StubAnalyzer(), image_resolver=resolve),
                BO1Tools(bob, wardrobe, vectors, StubAnalyzer(), image_resolver=resolve),
                vectors, qdrant,
            )


def test_strict_contracts_do_not_accept_identity_or_collection() -> None:
    with pytest.raises(ValidationError):
        SearchWardrobeInput(modality="text", query="coat", user_id=uuid4())
    with pytest.raises(ValidationError):
        AddGarmentInput(analysis_id=uuid4(), request_id=uuid4(), garment_id=uuid4(), collection_name="other")
    with pytest.raises(ValidationError):
        SearchWardrobeInput(modality="text", query="", top_k=5)
    with pytest.raises(ValidationError):
        UpdateGarmentInput(garment_id=uuid4())
    with pytest.raises(ValidationError):
        ToolResult[str](status=ToolStatus.SUCCESS)


def test_tools_end_to_end_isolation_search_duplicates_and_confirmation(tool_stack, monkeypatch) -> None:
    alice, bob, vectors, qdrant = tool_stack
    analyzed = alice.analyze_garment(AnalyzeGarmentInput(image_ref="test.jpg"))
    assert analyzed.status is ToolStatus.SUCCESS
    first_args = AddGarmentInput(analysis_id=analyzed.data.analysis_id, request_id=uuid4(), garment_id=uuid4())
    first = alice.add_garment(first_args)
    second = alice.add_garment(AddGarmentInput(analysis_id=analyzed.data.analysis_id, request_id=uuid4(), garment_id=uuid4()))
    assert first.status is second.status is ToolStatus.SUCCESS
    assert first.data.metadata.user_id != bob._principal.user_id
    assert first.data.metadata.attribute_provenance["category"] is AttributeProvenance.PREDICTED
    assert alice.add_garment(first_args).data.metadata.garment_id == first.data.metadata.garment_id
    assert qdrant.client.count(qdrant.settings.collection_name, exact=True).count == 2
    assert len(alice.list_wardrobe(ListWardrobeInput(limit=1)).data.items) == 1
    assert bob.list_wardrobe(ListWardrobeInput()).data.items == []
    image_hits = alice.search_wardrobe(SearchWardrobeInput(modality="image", query="test.jpg"))
    assert image_hits.status is ToolStatus.SUCCESS and len(image_hits.data.results) == 2
    assert bob.search_wardrobe(SearchWardrobeInput(modality="image", query="test.jpg")).data.results == []
    monkeypatch.setattr("ai.bo1_aya.bo1_aya_multimodal_search.encode_text_query", lambda _: [1.0] + [0.0] * 511)
    assert len(alice.search_wardrobe(SearchWardrobeInput(modality="text", query="coat")).data.results) == 2
    assert bob.search_wardrobe(SearchWardrobeInput(modality="text", query="coat")).data.results == []
    similar = alice.find_similar(FindSimilarInput(garment_id=first.data.metadata.garment_id))
    assert similar.status is ToolStatus.SUCCESS
    assert [hit.garment_id for hit in similar.data.results] == [second.data.metadata.garment_id]
    duplicates = alice.check_duplicates(CheckDuplicatesInput(analysis_id=analyzed.data.analysis_id))
    assert len(duplicates.data.candidates) == 2
    assert all(candidate.same_category and not candidate.duplicate_confirmed for candidate in duplicates.data.candidates)
    bob_analysis = bob.analyze_garment(AnalyzeGarmentInput(image_ref="test.jpg"))
    assert bob.check_duplicates(CheckDuplicatesInput(analysis_id=bob_analysis.data.analysis_id)).data.candidates == []
    assert bob.find_similar(FindSimilarInput(garment_id=first.data.metadata.garment_id)).error.code == "NOT_FOUND"
    confirmation = alice.request_confirmation(RequestConfirmationInput(
        action=ConfirmationAction.DELETE_GARMENT,
        target_garment_ids=[first.data.metadata.garment_id], reason="User requested removal",
    ))
    assert confirmation.status is ToolStatus.AWAITING_CONFIRMATION
    assert confirmation.data.actionable is False
    assert confirmation.data.challenge.user_id == first.data.metadata.user_id
    assert alice.analyze_garment(AnalyzeGarmentInput(image_ref="outside.jpg")).error.code == "FORBIDDEN"
    assert bob.request_confirmation(RequestConfirmationInput(
        action=ConfirmationAction.DELETE_GARMENT,
        target_garment_ids=[first.data.metadata.garment_id], reason="Not mine",
    )).error.code == "NOT_FOUND"
    assert alice.list_wardrobe(ListWardrobeInput()).data.items  # No deletion happened.
    assert not hasattr(alice, "delete_garment")


def test_update_metadata_and_errors(tool_stack) -> None:
    alice, _, vectors, _ = tool_stack
    missing = alice.analyze_garment(AnalyzeGarmentInput(image_ref="missing.jpg"))
    assert missing.status is ToolStatus.ERROR and missing.error.code == "NOT_FOUND"
    assert alice.add_garment(AddGarmentInput(analysis_id=uuid4(), request_id=uuid4(), garment_id=uuid4())).error.code == "NOT_FOUND"
    analyzed = alice.analyze_garment(AnalyzeGarmentInput(image_ref="test.jpg"))
    garment_id = uuid4()
    added = alice.add_garment(AddGarmentInput(analysis_id=analyzed.data.analysis_id, request_id=uuid4(), garment_id=garment_id))
    updated = alice.update_garment(UpdateGarmentInput(garment_id=garment_id, category="shirt", color="blue",
                                                     season="all_seasons", pattern="striped",
                                                     sleeve_length="long", closure="buttons"))
    assert updated.status is ToolStatus.SUCCESS
    assert updated.data.metadata.category == "shirt"
    assert "category" not in updated.data.metadata.attribute_provenance
    assert vectors.get_garment_vector(alice._principal, garment_id)[0].color == "blue"
    assert updated.data.metadata.season == "all_seasons"
    assert updated.data.metadata.pattern == "striped"
    assert vectors.get_garment_vector(alice._principal, garment_id)[0].closure == "buttons"
    assert alice.update_garment(UpdateGarmentInput(garment_id=uuid4(), color="blue")).error.code == "NOT_FOUND"


def test_tool_reports_persisted_indexing_failure(tool_stack, monkeypatch) -> None:
    alice, _, vectors, _ = tool_stack
    analyzed = alice.analyze_garment(AnalyzeGarmentInput(image_ref="test.jpg"))

    def unavailable(*args):
        raise ConnectionError("temporary Qdrant failure")

    monkeypatch.setattr(vectors, "index_garment", unavailable)
    result = alice.add_garment(AddGarmentInput(
        analysis_id=analyzed.data.analysis_id, request_id=uuid4(), garment_id=uuid4(),
    ))
    assert result.status is ToolStatus.ERROR
    assert result.error.code == "DEPENDENCY_ERROR"
    assert result.data.indexing_status.value == "failed"
    assert "temporary Qdrant failure" in result.data.indexing_error
    assert alice.list_wardrobe(ListWardrobeInput()).data.items[0].indexing_status.value == "failed"


def test_imports_do_not_open_storage() -> None:
    script = (
        "import sqlalchemy, qdrant_client\n"
        "def forbidden(*args, **kwargs): raise AssertionError('storage opened during import')\n"
        "sqlalchemy.create_engine = forbidden\n"
        "qdrant_client.QdrantClient = forbidden\n"
        "import ai.bo1_aya.bo1_aya_tools\n"
    )
    result = subprocess.run(
        [sys.executable, "-c", script], cwd=Path(__file__).resolve().parents[2],
        capture_output=True, text=True, check=False,
    )
    assert result.returncode == 0, result.stderr
