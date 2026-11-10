"""Fashion tool + real LangGraph, without opening SQLite/Qdrant or calling Groq."""

import json
import os
from pathlib import Path
from types import SimpleNamespace
from uuid import uuid4

import pytest
from langchain_core.messages import AIMessage, HumanMessage, ToolMessage
from langgraph.checkpoint.memory import InMemorySaver
from pydantic import ValidationError

from ai.bo1_aya.bo1_aya_agent import SYSTEM_RULES, build_bo1_graph
from ai.bo1_aya.bo1_aya_agent_tools import build_agent_tools
from ai.bo1_aya.bo1_aya_config import BO1Settings
from ai.bo1_aya.bo1_aya_contracts import GarmentMetadata, SimilaritySearchResult
from ai.bo1_aya.bo1_aya_fashion_universe import BO1FashionUniverse
from ai.bo1_aya.bo1_aya_models import IndexingStatus
from ai.bo1_aya.bo1_aya_test_fashion_universe import FakeRuntime
from ai.bo1_aya.bo1_aya_test_tools import StubAnalyzer
from ai.bo1_aya.bo1_aya_tool_contracts import (
    AddGarmentInput, AnalyzeGarmentInput, CheckDuplicatesInput,
    ClassifyFashionCornerInput, ToolStatus, UpdateGarmentInput,
)
from ai.bo1_aya.bo1_aya_tools import BO1Tools
from ai.bo1_aya.bo1_aya_vector_repository import AuthenticatedUser


REFERENCE = Path(__file__).resolve().parent / ".cache" / "bo1_aya_demo" / "bo1_aya_images" / "bo1_aya_veste_noire.png"


@pytest.fixture(autouse=True)
def isolated_reference_image(tmp_path, monkeypatch):
    """Fake-runtime tests must not require an ignored original-PC photograph."""
    from PIL import Image

    reference = tmp_path / "bo1_aya_test_reference.png"
    Image.new("RGB", (96, 96), (30, 40, 50)).save(reference)
    monkeypatch.setattr(__name__ + ".REFERENCE", reference)


@pytest.fixture(autouse=True)
def forbid_real_stores(monkeypatch):
    """A test fails immediately if the new path tries to open a real store."""
    def forbidden(*args, **kwargs):
        pytest.fail("Real SQLite/Qdrant access is forbidden in Fashion agent tests")
    monkeypatch.setattr("ai.bo1_aya.bo1_aya_database.BO1Database.initialize", forbidden)
    monkeypatch.setattr("ai.bo1_aya.bo1_aya_qdrant_service.BO1QdrantService.open", forbidden)
    monkeypatch.setattr("ai.bo1_aya.bo1_aya_memory.BO1Memory.open", forbidden)
    monkeypatch.setattr("qdrant_client.QdrantClient", forbidden)


class NoWriteWardrobe:
    """Explicit fake: no database object exists in this stack."""
    def __init__(self):
        self.items = {}
        self.writes = 0
        self.garments = self

    def wardrobe_revision(self, principal):
        return "isolated-test-revision"

    def get_garment(self, principal, garment_id):
        item = self.items.get(garment_id)
        return item if item and item.metadata.user_id == principal.user_id else None

    def list_garments(self, principal, **kwargs):
        return [item for item in self.items.values() if item.metadata.user_id == principal.user_id]

    def add_analyzed(self, *args):
        self.writes += 1
        raise AssertionError("A Fashion consultation must not write")

    def update_metadata(self, *args):
        self.writes += 1
        raise AssertionError("A Fashion consultation must not write")


class NoWriteVectors:
    """Read-only fake; no client or collection is constructed."""
    def __init__(self):
        self.hits = []
        self.reads = []

    def search_similar(self, principal, embedding, limit):
        self.reads.append(principal.user_id)
        return self.hits[:limit]


class ScriptedModel:
    """Simulated tool choices, never presented as a real Groq evaluation."""
    def __init__(self, outputs):
        self.outputs = list(outputs)
        self.seen = []

    def bind_tools(self, tools, **kwargs):
        self.tools = tools
        assert kwargs["tool_choice"] == "auto"
        return self

    def invoke(self, messages):
        self.seen.append(messages)
        output = self.outputs.pop(0)
        return output(messages) if callable(output) else output


def call(name, args, ident="call-1"):
    return AIMessage(content="", tool_calls=[{"name": name, "args": args, "id": ident}])


def stack(*, classifier=None, principal=None):
    principal = principal or AuthenticatedUser(uuid4())
    wardrobe, vectors = NoWriteWardrobe(), NoWriteVectors()
    def resolve(ref):
        if ref != "owned-image":
            raise PermissionError("Image is not owned by this principal")
        return REFERENCE
    business = BO1Tools(principal, wardrobe, vectors, StubAnalyzer(), image_resolver=resolve,
                        fashion_classifier=classifier or BO1FashionUniverse(FakeRuntime()))
    return business, wardrobe, vectors


def graph_for(business, model, saver=None):
    return build_bo1_graph(business, model, saver or InMemorySaver(), BO1Settings(_env_file=None))


def invoke(graph, text="Propose un corner pour mon image.", thread="isolated-thread"):
    return graph.invoke({"messages": [HumanMessage(content=text)], "session_id": str(uuid4()),
                         "request_id": str(uuid4()), "llm_steps": 0, "action_log": [],
                         "status": "running", "pending_confirmation": None},
                        {"configurable": {"thread_id": thread}})


def tool_payload(result, name):
    return next(json.loads(message.content) for message in reversed(result["messages"])
                if isinstance(message, ToolMessage) and message.name == name)


def test_registry_preserves_nine_tools_and_adds_only_read_only_fashion_tool():
    business, _, _ = stack()
    tools = build_agent_tools(business)
    assert {tool.name for tool in tools} == {
        "analyze_garment", "add_garment", "list_wardrobe", "get_wardrobe_insights",
        "search_wardrobe", "find_similar", "check_duplicates", "update_garment",
        "request_confirmation", "classify_fashion_corner",
        "request_fashion_confirmation",
    }
    schema = next(t.args_schema.model_json_schema() for t in tools if t.name == "classify_fashion_corner")
    assert set(schema["properties"]) == {"image_ref"}
    assert schema["additionalProperties"] is False
    for extra in ({"user_id": str(uuid4())}, {"collection_name": "foreign"}, {"approved": True}):
        with pytest.raises(ValidationError):
            ClassifyFashionCornerInput(image_ref="owned-image", **extra)


def test_real_classifier_code_runs_through_langgraph_and_result_is_in_tool_history():
    business, wardrobe, vectors = stack()
    model = ScriptedModel([call("classify_fashion_corner", {"image_ref": "owned-image"}),
                           AIMessage(content="Je propose Denim & Bottoms, à vérifier avant tout ajout.")])
    result = invoke(graph_for(business, model))
    payload = tool_payload(result, "classify_fashion_corner")
    assert payload["status"] == "success"
    data = payload["data"]
    assert data["classification"]["prediction"]["corner"] == "Denim & Bottoms"
    assert data["classification"]["image_path"] == "owned-image"
    assert not data["storage_allowed"] and data["requires_human_validation"]
    assert data["taxonomy_membership"] == "unverified"
    assert result["action_log"] == ["classify_fashion_corner"]
    assert wardrobe.writes == 0 and vectors.reads == []
    assert any(isinstance(message, ToolMessage) for message in model.seen[1])


def test_ambiguous_result_never_becomes_a_trusted_confirmation():
    runtime = FakeRuntime()
    runtime.encode_text = lambda prompts: ((1., *([0.] * 511)),) * 30
    business, wardrobe, _ = stack(classifier=BO1FashionUniverse(runtime))
    model = ScriptedModel([call("classify_fashion_corner", {"image_ref": "owned-image"}),
                           AIMessage(content="Deux corners sont possibles. Lequel choisissez-vous, ou aucun ?")])
    result = invoke(graph_for(business, model))
    data = tool_payload(result, "classify_fashion_corner")["data"]
    assert data["classification"]["ambiguous"]
    assert data["classification"]["verification_status"] == "review_required"
    assert result["pending_confirmation"] is None
    assert wardrobe.writes == 0
    assert "NOT an unknown-product detector" in SYSTEM_RULES


def test_clear_result_still_abstains_from_establishing_taxonomy_membership():
    business, _, _ = stack()
    result = business.classify_fashion_corner(ClassifyFashionCornerInput(image_ref="owned-image"))
    assert not result.data.classification.ambiguous
    assert result.data.classification.verification_status == "predicted_unverified"
    assert result.data.out_of_taxonomy_detection == "not_calibrated"
    assert result.data.requires_human_validation
    assert result.data.taxonomy_membership == "unverified"
    assert "neither/unknown" in SYSTEM_RULES


@pytest.mark.parametrize("ref", ["foreign-image", "../other.png", str(REFERENCE)])
def test_unauthorized_images_rejected_before_classifier(ref):
    runtime = FakeRuntime()
    runtime.encode_images = lambda paths: pytest.fail("Unauthorized image reached CLIP")
    business, _, _ = stack(classifier=BO1FashionUniverse(runtime))
    result = business.classify_fashion_corner(ClassifyFashionCornerInput(image_ref=ref))
    assert result.error.code == "FORBIDDEN"
    assert str(REFERENCE) not in result.error.message


def test_analysis_handles_are_not_shared_between_principals():
    alice, _, _ = stack()
    bob, _, vectors = stack()
    result = alice.classify_fashion_corner(ClassifyFashionCornerInput(image_ref="owned-image"))
    assert bob.check_duplicates(CheckDuplicatesInput(analysis_id=result.data.analysis_id)).error.code == "NOT_FOUND"
    assert vectors.reads == []


def test_duplicates_reuse_embedding_and_radar_without_inventing_category_or_writing():
    business, wardrobe, vectors = stack()
    metadata = GarmentMetadata(user_id=business._principal.user_id, category="shirt")
    foreign = GarmentMetadata(user_id=uuid4(), category="shirt")
    for meta in (metadata, foreign):
        wardrobe.items[meta.garment_id] = SimpleNamespace(metadata=meta, indexing_status=IndexingStatus.INDEXED)
        vectors.hits.append(SimilaritySearchResult(user_id=meta.user_id, garment_id=meta.garment_id, metadata=meta, score=.98))
    result = business.classify_fashion_corner(ClassifyFashionCornerInput(image_ref="owned-image"))
    duplicates = business.check_duplicates(CheckDuplicatesInput(analysis_id=result.data.analysis_id))
    assert duplicates.status is ToolStatus.SUCCESS
    assert len(duplicates.data.candidates) == 1
    assert duplicates.data.candidates[0].garment.garment_id == metadata.garment_id
    assert not duplicates.data.candidates[0].duplicate_confirmed
    assert vectors.reads == [business._principal.user_id]
    assert wardrobe.writes == 0
    assert metadata.category == "shirt"


@pytest.mark.parametrize("analyze_first", [True, False])
def test_fashion_review_blocks_legacy_add_before_or_after_reanalysis(analyze_first):
    business, wardrobe, _ = stack()
    if analyze_first:
        legacy = business.analyze_garment(AnalyzeGarmentInput(image_ref="owned-image"))
    fashion = business.classify_fashion_corner(ClassifyFashionCornerInput(image_ref="owned-image"))
    if not analyze_first:
        legacy = business.analyze_garment(AnalyzeGarmentInput(image_ref="owned-image"))
    for analysis_id in (fashion.data.analysis_id, legacy.data.analysis_id):
        added = business.add_garment(AddGarmentInput(analysis_id=analysis_id, request_id=uuid4(), garment_id=uuid4()))
        assert added.error.code == "FORBIDDEN"
    assert wardrobe.writes == 0
    assert legacy.data.predicted_category == "coat"


@pytest.mark.parametrize("write_name", ["add_garment", "update_garment"])
def test_write_in_same_parallel_batch_is_blocked_before_execution(write_name):
    business, wardrobe, _ = stack()
    legacy = business.analyze_garment(AnalyzeGarmentInput(image_ref="owned-image"))
    args = {"analysis_id": str(legacy.data.analysis_id), "request_id": str(uuid4()), "garment_id": str(uuid4())} if write_name == "add_garment" else {"garment_id": str(uuid4()), "category": "shirt"}
    batch = AIMessage(content="", tool_calls=[
        {"name": write_name, "id": "write", "args": args},
        {"name": "classify_fashion_corner", "id": "read", "args": {"image_ref": "owned-image"}},
    ])
    result = invoke(graph_for(business, ScriptedModel([batch, AIMessage(content="Rien n’a été enregistré.")])))
    assert tool_payload(result, write_name)["error"]["code"] == "FORBIDDEN"
    assert tool_payload(result, "classify_fashion_corner")["status"] == "success"
    assert wardrobe.writes == 0


def test_conversational_yes_does_not_approve_or_unblock_storage_and_memory_is_kept():
    business, wardrobe, _ = stack()
    first = business.classify_fashion_corner(ClassifyFashionCornerInput(image_ref="owned-image"))
    graph = graph_for(business, ScriptedModel([
        AIMessage(content="Ceci reste une proposition."),
        call("add_garment", {"analysis_id": str(first.data.analysis_id), "request_id": str(uuid4()), "garment_id": str(uuid4())}),
        AIMessage(content="Veuillez utiliser l’importation avec révision humaine."),
    ]))
    invoke(graph, text="Ma première question")
    result = invoke(graph, text="Oui, je confirme le rangement")
    assert any(isinstance(message, HumanMessage) and message.content == "Ma première question" for message in result["messages"])
    assert tool_payload(result, "add_garment")["error"]["code"] == "FORBIDDEN"
    assert wardrobe.writes == 0


def test_model_cannot_replace_business_category_with_a_corner():
    with pytest.raises(ValidationError, match="not business categories"):
        UpdateGarmentInput(garment_id=uuid4(), category="Outerwear Lab")
    assert UpdateGarmentInput(garment_id=uuid4(), category="shirt").category == "shirt"


def test_graph_autonomous_tool_loop_can_follow_fashion_with_existing_duplicate_check():
    business, wardrobe, vectors = stack()
    def next_call(messages):
        payload = json.loads(next(m.content for m in reversed(messages) if isinstance(m, ToolMessage)))
        return call("check_duplicates", {"analysis_id": payload["data"]["analysis_id"]}, "duplicates")
    model = ScriptedModel([call("classify_fashion_corner", {"image_ref": "owned-image"}), next_call,
                           AIMessage(content="Aucun voisin dans le dressing de test simulé. Vérifiez le corner proposé.")])
    result = invoke(graph_for(business, model))
    assert result["action_log"] == ["classify_fashion_corner", "check_duplicates"]
    assert tool_payload(result, "check_duplicates")["data"]["candidates"] == []
    assert wardrobe.writes == 0 and vectors.reads == [business._principal.user_id]


def test_classifier_failure_is_sanitized_and_never_enables_add():
    runtime = FakeRuntime()
    def fail(paths):
        raise RuntimeError("internal filesystem details must not leave the facade")
    runtime.encode_images = fail
    business, wardrobe, _ = stack(classifier=BO1FashionUniverse(runtime))
    legacy = business.analyze_garment(AnalyzeGarmentInput(image_ref="owned-image"))
    failed = business.classify_fashion_corner(ClassifyFashionCornerInput(image_ref="owned-image"))
    assert failed.error.code == "DEPENDENCY_ERROR"
    assert "internal filesystem" not in failed.error.message
    added = business.add_garment(AddGarmentInput(analysis_id=legacy.data.analysis_id, request_id=uuid4(), garment_id=uuid4()))
    assert added.error.code == "FORBIDDEN" and wardrobe.writes == 0


def test_no_corner_confirmation_tool_or_trusted_resume_is_added():
    business, _, _ = stack()
    names = {tool.name for tool in build_agent_tools(business)}
    assert not names.intersection({"approve", "resume_confirmation", "delete_garment", "confirm_corner"})
    assert "Do not call request_confirmation for corner approval" in SYSTEM_RULES


def test_existing_read_workflow_still_works_without_loading_fashion_model():
    business, wardrobe, _ = stack()
    business._fashion_classifier = None
    model = ScriptedModel([call("list_wardrobe", {"limit": 2}), AIMessage(content="Le dressing de test est vide.")])
    result = invoke(graph_for(business, model))
    assert result["action_log"] == ["list_wardrobe"]
    assert business._fashion_classifier is None
    assert wardrobe.writes == 0


def test_existing_legacy_add_contract_is_unchanged_for_images_outside_fashion_review():
    from datetime import datetime, timezone
    business, wardrobe, _ = stack()
    observed = []
    def add(principal, request_id, metadata, embedding):
        observed.append(metadata)
        return SimpleNamespace(metadata=metadata, request_id=request_id, updated_at=datetime.now(timezone.utc),
                               indexing_status=IndexingStatus.INDEXED, indexing_error=None)
    wardrobe.add_analyzed = add  # Stub only: no real persistence or collection.
    analysis = business.analyze_garment(AnalyzeGarmentInput(image_ref="owned-image"))
    result = business.add_garment(AddGarmentInput(analysis_id=analysis.data.analysis_id, request_id=uuid4(), garment_id=uuid4()))
    assert result.status is ToolStatus.SUCCESS
    assert observed[0].category == "coat"
    assert observed[0].attribute_provenance["category"].value == "predicted"


def test_reopening_facade_restores_review_denial_from_existing_graph_checkpoint():
    saver = InMemorySaver()
    principal = AuthenticatedUser(uuid4())
    business, _, _ = stack(principal=principal)
    graph = graph_for(business, ScriptedModel([
        call("classify_fashion_corner", {"image_ref": "owned-image"}), AIMessage(content="À vérifier."),
    ]), saver)
    first = invoke(graph)
    assert first["fashion_review_image_refs"] == ["owned-image"]
    reopened, wardrobe, _ = stack(principal=principal)
    def add_after_analyze(messages):
        payload = json.loads(next(m.content for m in reversed(messages) if isinstance(m, ToolMessage)))
        return call("add_garment", {"analysis_id": payload["data"]["analysis_id"],
                                    "request_id": str(uuid4()), "garment_id": str(uuid4())}, "add-again")
    resumed = graph_for(reopened, ScriptedModel([
        call("analyze_garment", {"image_ref": "owned-image"}, "analyze-again"), add_after_analyze,
        AIMessage(content="L’importation doit être vérifiée par vous."),
    ]), saver)
    result = invoke(resumed, text="Je confirme, ajoute-le.")
    assert tool_payload(result, "add_garment")["error"]["code"] == "FORBIDDEN"
    assert wardrobe.writes == 0


def test_an_opaque_alias_cannot_bypass_pending_review_for_the_same_image():
    business, wardrobe, _ = stack()
    def resolve(ref):
        if ref not in {"owned-image", "owned-alias"}:
            raise PermissionError("Image is not authorized")
        return REFERENCE
    business._image_resolver = resolve
    business.classify_fashion_corner(ClassifyFashionCornerInput(image_ref="owned-image"))
    analyzed = business.analyze_garment(AnalyzeGarmentInput(image_ref="owned-alias"))
    result = business.add_garment(AddGarmentInput(analysis_id=analyzed.data.analysis_id, request_id=uuid4(), garment_id=uuid4()))
    assert result.error.code == "FORBIDDEN"
    assert wardrobe.writes == 0


@pytest.mark.skipif(os.environ.get("BO1_RUN_FASHION_AGENT_INTEGRATION") != "1", reason="Opt in to real local CLIP through LangGraph")
def test_real_local_fashion_classification_through_aya_without_stores_or_groq():
    if not REFERENCE.is_file():
        pytest.skip("Local BO1 demonstration image is absent")
    business, wardrobe, vectors = stack(classifier=BO1FashionUniverse())
    model = ScriptedModel([call("classify_fashion_corner", {"image_ref": "owned-image"}),
                           AIMessage(content="Une proposition a été calculée ; aucun rangement n’a été effectué.")])
    result = invoke(graph_for(business, model))
    payload = tool_payload(result, "classify_fashion_corner")
    assert payload["status"] == "success"
    print("REAL_CLIP_REAL_LANGGRAPH_SIMULATED_LLM", json.dumps(payload["data"], ensure_ascii=True))
    assert result["action_log"] == ["classify_fashion_corner"]
    assert wardrobe.writes == 0 and vectors.reads == []
