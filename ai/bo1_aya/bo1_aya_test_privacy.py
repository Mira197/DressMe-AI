"""Tests for privacy, technical identifier non-disclosure and user isolation in BO1 Aya agent."""

from pathlib import Path
from tempfile import TemporaryDirectory
from uuid import uuid4
import re
import pytest

from ai.bo1_aya.bo1_aya_agent import SYSTEM_RULES, sanitize_agent_message
from ai.bo1_aya.bo1_aya_agent_runner import BO1AgentRunner
from ai.bo1_aya.bo1_aya_config import BO1Settings
from ai.bo1_aya.bo1_aya_contracts import AgentRequest, ExecutionStatus, GarmentMetadata
from ai.bo1_aya.bo1_aya_database import BO1Database
from ai.bo1_aya.bo1_aya_dataset_loader import PRIVATE_CACHE
from ai.bo1_aya.bo1_aya_garment_repository import GarmentRepository
from ai.bo1_aya.bo1_aya_qdrant_service import BO1QdrantService
from ai.bo1_aya.bo1_aya_vector_repository import AuthenticatedUser, BO1VectorRepository
from ai.bo1_aya.bo1_aya_wardrobe_service import WardrobeService
from ai.bo1_aya.bo1_aya_tools import BO1Tools
from ai.bo1_aya.bo1_aya_tool_contracts import ListWardrobeInput, UpdateGarmentInput


def _agent_dependencies() -> None:
    pytest.importorskip("langgraph")
    pytest.importorskip("langchain_core")
    pytest.importorskip("langchain_groq")
    pytest.importorskip("langgraph.checkpoint.sqlite")


@pytest.fixture
def local_paths():
    _agent_dependencies()
    PRIVATE_CACHE.mkdir(parents=True, exist_ok=True)
    with TemporaryDirectory(prefix="bo1_aya_privacy_", dir=PRIVATE_CACHE) as temporary:
        root = Path(temporary)
        settings = BO1Settings.model_validate({
            "BO1_QDRANT_MODE": "local",
            "BO1_QDRANT_LOCAL_PATH": root / "bo1_aya_qdrant_data",
        })
        yield settings, root / "bo1_aya_business.sqlite3", root / "bo1_aya_memory.sqlite3"


class ScriptedModel:
    def __init__(self, outputs):
        self.outputs = list(outputs)
        self.seen = []
        self.tools = []

    def bind_tools(self, tools, **kwargs):
        self.tools = tools
        return self

    def invoke(self, messages):
        self.seen.append(messages)
        if not self.outputs:
            raise AssertionError("Scripted model exhausted")
        item = self.outputs.pop(0)
        if isinstance(item, Exception):
            raise item
        return item


def _call(name: str, args: dict, number: int):
    from langchain_core.messages import AIMessage

    return AIMessage(content="", tool_calls=[{"name": name, "args": args, "id": f"call_{number}"}])


def _answer(text: str):
    from langchain_core.messages import AIMessage

    return AIMessage(content=text)


def _seed_garment(settings, database_path, principal, *, category="shirt", color="white", style="formal", season="spring"):
    garment = GarmentMetadata(
        user_id=principal.user_id,
        category=category,
        color=color,
        style=style,
        season=season,
    )
    with BO1Database(database_path) as database, BO1QdrantService(settings) as qdrant:
        vectors = BO1VectorRepository(qdrant)
        wardrobe = WardrobeService(GarmentRepository(database), vectors)
        result = wardrobe.add_analyzed(principal, uuid4(), garment, [1.0] + [0.0] * 511)
        assert result.indexing_status.value == "indexed"
    return garment


# ==============================================================================
# Unit tests for sanitize_agent_message
# ==============================================================================

def test_sanitize_strips_table_id_column():
    table = (
        "| ID | Vêtement | Couleur |\n"
        "|---|---|---|\n"
        "| 61e44353-066b-48c8-b5ef-1a7356230bf7 | Chemise blanche | blanc |\n"
        "| 82f55464-177c-59d9-c6fa-2b8467341cf8 | Jean brut | bleu |"
    )
    cleaned = sanitize_agent_message(table)
    assert "61e44353" not in cleaned
    assert "82f55464" not in cleaned
    assert "| Vêtement | Couleur |" in cleaned
    assert "| Chemise blanche | blanc |" in cleaned
    assert "| Jean brut | bleu |" in cleaned


def test_sanitize_strips_table_french_id_header():
    table = (
        "| Vêtement | ID du vêtement | Catégorie |\n"
        "|:---|:---|:---|\n"
        "| Chemise lin | 3fa85f64-5717-4562-b3fc-2c963f66afa6 | Tops |"
    )
    cleaned = sanitize_agent_message(table)
    assert "3fa85f64" not in cleaned
    assert "ID du vêtement" not in cleaned
    assert "| Vêtement | Catégorie |" in cleaned
    assert "| Chemise lin | Tops |" in cleaned


def test_sanitize_strips_inline_uuid_and_parentheses():
    text = "Votre chemise (ID 61e44353-066b-48c8-b5ef-1a7356230bf7) est enregistrée pour le printemps."
    cleaned = sanitize_agent_message(text)
    assert cleaned == "Votre chemise est enregistrée pour le printemps."
    assert "61e44353" not in cleaned


def test_sanitize_strips_prefixed_and_naked_uuids():
    uid = str(uuid4())
    text = f"Mise à jour réussie pour identifiant: {uid}. Prêt pour la saison."
    cleaned = sanitize_agent_message(text)
    assert uid not in cleaned
    assert "Mise à jour réussie. Prêt pour la saison." in cleaned


def test_sanitize_preserves_legitimate_parentheses_and_french_punctuation():
    text = "Votre veste (taille M, hiver) est superbe avec votre pantalon (bleu marine) : prêt pour le style !"
    cleaned = sanitize_agent_message(text)
    assert cleaned == text
    assert ": prêt" in cleaned


def test_system_rules_contain_strict_privacy_mandate():
    assert "CRITICAL PRIVACY AND USER EXPERIENCE RULE" in SYSTEM_RULES
    assert "Never disclose technical identifiers" in SYSTEM_RULES
    assert "UUID" in SYSTEM_RULES
    assert "differentiate them clearly" in SYSTEM_RULES


# ==============================================================================
# Agent Integration Tests
# ==============================================================================

def test_wardrobe_listing_no_uuid_visible(local_paths):
    """Listage du dressing : aucun UUID visible pour l'utilisateur final."""
    settings, database_path, memory_path = local_paths
    principal = AuthenticatedUser(uuid4())
    garment = _seed_garment(settings, database_path, principal, category="shirt", color="white")
    garment_id = str(garment.garment_id)

    # Simulated LLM attempts to output a table with ID column and prose with (ID ...)
    llm_output_with_leaks = (
        f"Voici votre dressing :\n\n"
        f"| ID | Vêtement | Couleur | Saison |\n"
        f"|---|---|---|---|\n"
        f"| {garment_id} | Chemise blanche | blanc | printemps |\n\n"
        f"Votre chemise (ID {garment_id}) est bien enregistrée."
    )

    model = ScriptedModel([
        _call("list_wardrobe", {"limit": 10}, 1),
        _answer(llm_output_with_leaks),
    ])

    with BO1AgentRunner(principal, settings=settings, database_path=database_path, memory_path=memory_path, llm=model) as runner:
        request = AgentRequest(user_id=principal.user_id, session_id=uuid4(), message="Liste mon dressing")
        response = runner.submit(request)

        assert response.status is ExecutionStatus.COMPLETED
        # The user-facing message MUST NOT contain any part of the UUID or ID column
        assert garment_id not in response.message
        assert "| ID |" not in response.message
        assert "Chemise blanche" in response.message
        assert "Votre chemise est bien enregistrée." in response.message


def test_question_about_garment_no_uuid_visible(local_paths):
    """Question sur un vêtement : aucun UUID visible."""
    settings, database_path, memory_path = local_paths
    principal = AuthenticatedUser(uuid4())
    garment = _seed_garment(settings, database_path, principal, category="coat", color="noir", season="winter")
    garment_id = str(garment.garment_id)

    llm_output = f"Votre manteau noir (identifiant: {garment_id}) est classé pour l'hiver."

    model = ScriptedModel([
        _call("list_wardrobe", {}, 1),
        _answer(llm_output),
    ])

    with BO1AgentRunner(principal, settings=settings, database_path=database_path, memory_path=memory_path, llm=model) as runner:
        request = AgentRequest(user_id=principal.user_id, session_id=uuid4(), message="Parle-moi de mon manteau")
        response = runner.submit(request)

        assert response.status is ExecutionStatus.COMPLETED
        assert garment_id not in response.message
        assert "Votre manteau noir est classé pour l'hiver." in response.message


def test_similarity_search_no_uuid_in_conversational_response(local_paths):
    """Recherche de similarité : aucun ID technique visible dans la réponse conversationnelle."""
    settings, database_path, memory_path = local_paths
    principal = AuthenticatedUser(uuid4())
    g1 = _seed_garment(settings, database_path, principal, category="jacket", color="blue")
    garment_id = str(g1.garment_id)

    llm_output = f"J'ai cherché les articles similaires à votre veste (ID {garment_id})."

    model = ScriptedModel([
        _call("find_similar", {"garment_id": garment_id, "top_k": 3}, 1),
        _answer(llm_output),
    ])

    with BO1AgentRunner(principal, settings=settings, database_path=database_path, memory_path=memory_path, llm=model) as runner:
        request = AgentRequest(user_id=principal.user_id, session_id=uuid4(), message="Trouve des vêtements similaires")
        response = runner.submit(request)

        assert response.status is ExecutionStatus.COMPLETED
        assert garment_id not in response.message
        assert "J'ai cherché les articles similaires à votre veste." in response.message


def test_differentiate_two_garments_of_same_category(local_paths):
    """Deux vêtements de même catégorie : différenciation par attributs humains sans UUID."""
    settings, database_path, memory_path = local_paths
    principal = AuthenticatedUser(uuid4())
    g1 = _seed_garment(settings, database_path, principal, category="shirt", color="blanc", style="formal", season="spring")
    g2 = _seed_garment(settings, database_path, principal, category="shirt", color="bleu", style="casual", season="summer")

    id1, id2 = str(g1.garment_id), str(g2.garment_id)

    # LLM correctly differentiates using human attributes
    human_diff_message = (
        "Vous possédez deux chemises dans votre dressing :\n"
        "- Une chemise blanche formelle pour le printemps\n"
        "- Une chemise bleue décontractée pour l'été"
    )

    model = ScriptedModel([
        _call("list_wardrobe", {}, 1),
        _answer(human_diff_message),
    ])

    with BO1AgentRunner(principal, settings=settings, database_path=database_path, memory_path=memory_path, llm=model) as runner:
        request = AgentRequest(user_id=principal.user_id, session_id=uuid4(), message="Quelles chemises ai-je ?")
        response = runner.submit(request)

        assert response.status is ExecutionStatus.COMPLETED
        assert id1 not in response.message
        assert id2 not in response.message
        assert "chemise blanche formelle" in response.message
        assert "chemise bleue décontractée" in response.message


def test_update_garment_preserves_internal_id_and_hides_from_prose(local_paths):
    """Modification : bon vêtement ciblé avec ID interne conservé pour les outils."""
    settings, database_path, memory_path = local_paths
    principal = AuthenticatedUser(uuid4())
    g1 = _seed_garment(settings, database_path, principal, category="shirt", color="blanc")
    garment_id = str(g1.garment_id)

    # The tool update_garment MUST receive the real garment_id to update the database
    update_tool_call = _call("update_garment", {
        "garment_id": garment_id,
        "category": "shirt",
        "color": "ivoire",
        "season": "autumn",
    }, 1)
    answer_with_leaks = f"Votre chemise (ID {garment_id}) a été mise à jour en ivoire pour l'automne."

    model = ScriptedModel([
        update_tool_call,
        _answer(answer_with_leaks),
    ])

    with BO1AgentRunner(principal, settings=settings, database_path=database_path, memory_path=memory_path, llm=model) as runner:
        request = AgentRequest(user_id=principal.user_id, session_id=uuid4(), message="Change ma chemise en ivoire")
        response = runner.submit(request)

        assert response.status is ExecutionStatus.COMPLETED
        # The database update actually succeeded using the internal ID!
        with BO1Database(database_path) as database:
            updated = GarmentRepository(database).get_garment(principal, g1.garment_id)
            assert updated is not None
            assert updated.color == "ivoire"
            assert updated.season == "autumn"

        # But the conversational message does NOT disclose the UUID!
        assert garment_id not in response.message
        assert "Votre chemise a été mise à jour en ivoire pour l'automne." in response.message


def test_delete_confirmation_preserves_challenge_and_hides_uuid_from_prose(local_paths):
    """Suppression : confirmation sécurisée conservée avec garment_id côté serveur sans fuite dans le message."""
    settings, database_path, memory_path = local_paths
    principal = AuthenticatedUser(uuid4())
    g1 = _seed_garment(settings, database_path, principal, category="dress", color="rouge")
    garment_id = str(g1.garment_id)

    confirm_tool_call = _call("request_confirmation", {
        "action": "delete_garment",
        "target_garment_ids": [garment_id],
        "reason": "Demande de suppression de la robe rouge",
    }, 1)

    model = ScriptedModel([
        confirm_tool_call,
    ])

    with BO1AgentRunner(principal, settings=settings, database_path=database_path, memory_path=memory_path, llm=model) as runner:
        request = AgentRequest(user_id=principal.user_id, session_id=uuid4(), message="Supprime ma robe rouge")
        response = runner.submit(request)

        # Execution enters awaiting confirmation
        assert response.status is ExecutionStatus.AWAITING_CONFIRMATION
        assert response.confirmation_required is not None
        # Technical target_garment_ids is retained securely in the backend contract
        assert response.confirmation_required.target_garment_ids == [g1.garment_id]

        # The message shown to user must not leak the raw UUID
        assert garment_id not in response.message


def test_user_isolation_preserved(local_paths):
    """Isolation stricte entre utilisateurs : un utilisateur ne peut accéder ni voir les vêtements d'un autre."""
    settings, database_path, memory_path = local_paths
    alice = AuthenticatedUser(uuid4())
    bob = AuthenticatedUser(uuid4())

    _seed_garment(settings, database_path, alice, category="dress", color="vert")
    _seed_garment(settings, database_path, bob, category="jeans", color="noir")

    # When Alice's tools run, they only see Alice's garments
    with BO1Database(database_path) as db, BO1QdrantService(settings) as qdrant:
        vectors = BO1VectorRepository(qdrant)
        wardrobe = WardrobeService(GarmentRepository(db), vectors)
        tools_alice = BO1Tools(
            principal=alice,
            wardrobe=wardrobe,
            vectors=vectors,
        )
        alice_wardrobe = tools_alice.list_wardrobe(ListWardrobeInput(limit=50))
        assert alice_wardrobe.data is not None
        assert len(alice_wardrobe.data.items) == 1
        assert alice_wardrobe.data.items[0].metadata.color == "vert"
        assert alice_wardrobe.data.items[0].metadata.user_id == alice.user_id

        tools_bob = BO1Tools(
            principal=bob,
            wardrobe=wardrobe,
            vectors=vectors,
        )
        bob_wardrobe = tools_bob.list_wardrobe(ListWardrobeInput(limit=50))
        assert bob_wardrobe.data is not None
        assert len(bob_wardrobe.data.items) == 1
        assert bob_wardrobe.data.items[0].metadata.color == "noir"
        assert bob_wardrobe.data.items[0].metadata.user_id == bob.user_id


def test_internal_ids_available_to_tools(local_paths):
    """Les identifiants internes restent disponibles pour toutes les opérations d'outils."""
    settings, database_path, memory_path = local_paths
    principal = AuthenticatedUser(uuid4())
    g1 = _seed_garment(settings, database_path, principal, category="shoes", color="marron")

    with BO1Database(database_path) as db, BO1QdrantService(settings) as qdrant:
        vectors = BO1VectorRepository(qdrant)
        wardrobe = WardrobeService(GarmentRepository(db), vectors)
        tools = BO1Tools(
            principal=principal,
            wardrobe=wardrobe,
            vectors=vectors,
        )
        wardrobe_res = tools.list_wardrobe(ListWardrobeInput(limit=10))
        assert wardrobe_res.data is not None
        item = wardrobe_res.data.items[0]
        # Internal garment_id is strictly present in the tool data contract
        assert item.metadata.garment_id == g1.garment_id

