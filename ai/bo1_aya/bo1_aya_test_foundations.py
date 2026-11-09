"""External-service-free tests for BO1 foundations."""

from datetime import datetime, timedelta, timezone
from uuid import UUID, uuid4

import pytest
from pydantic import ValidationError

from ai.bo1_aya.bo1_aya_config import (
    BO1_AGENT_NAME,
    BO1_CLIP_MODEL,
    BO1_COLLECTION_NAME,
    BO1_EMBEDDING_DIMENSION,
    BO1Settings,
)
from ai.bo1_aya.bo1_aya_contracts import (
    AgentRequest,
    AgentResponse,
    AttributeProvenance,
    ConfirmationAction,
    ConfirmationRequired,
    ConfirmationStatus,
    ExecutionStatus,
    GarmentMetadata,
    SimilaritySearchResult,
)


def test_bo1_constants_are_fixed_and_clip_compatible() -> None:
    settings = BO1Settings()
    assert settings.agent_name == BO1_AGENT_NAME == "smart_wardrobe_agent"
    assert settings.collection_name == BO1_COLLECTION_NAME == "dressme_bo1_wardrobe_clip_v1"
    assert settings.clip_model == BO1_CLIP_MODEL == "openai/clip-vit-base-patch32"
    assert settings.embedding_dimension == BO1_EMBEDDING_DIMENSION == 512


def test_fixed_collection_cannot_be_replaced() -> None:
    with pytest.raises(ValidationError, match="fixed for BO1"):
        BO1Settings(collection_name="some_other_collection")


def test_request_and_similarity_contracts_are_valid() -> None:
    user_id = uuid4()
    session_id = uuid4()
    garment = GarmentMetadata(
        user_id=user_id,
        category="jacket",
        color="navy",
        style="casual",
        attribute_provenance={"category": AttributeProvenance.PREDICTED, "color": AttributeProvenance.CONFIRMED},
        tags=["winter"],
    )
    request = AgentRequest(
        user_id=user_id, session_id=session_id, message="Find jackets like this", garment_id=garment.garment_id
    )
    result = SimilaritySearchResult(
        garment_id=garment.garment_id, user_id=user_id, score=0.92, metadata=garment
    )
    response = AgentResponse(
        request_id=request.request_id,
        session_id=request.session_id,
        user_id=request.user_id,
        status=ExecutionStatus.COMPLETED,
        message="One similar jacket",
        similarity_results=[result],
    )
    assert request.user_id == result.user_id == user_id
    assert response.session_id == request.session_id
    assert result.metadata.category == "jacket"
    assert result.metadata.attribute_provenance["color"] == AttributeProvenance.CONFIRMED


@pytest.mark.parametrize(
    ("factory", "message"),
    [
        (lambda: AgentRequest(user_id=uuid4(), session_id=uuid4(), message=""), "String should have at least 1 character"),
        (lambda: GarmentMetadata(user_id=uuid4(), category="", tags=[]), "String should have at least 1 character"),
        (lambda: GarmentMetadata(user_id=uuid4(), category="shirt", tags=[" "]), "tags cannot contain blank values"),
    ],
)
def test_invalid_contract_data_is_rejected(factory: object, message: str) -> None:
    with pytest.raises(ValidationError, match=message):
        factory()  # type: ignore[operator]


def test_created_at_is_timezone_aware_utc() -> None:
    garment = GarmentMetadata(user_id=uuid4(), category="coat")
    assert garment.created_at.tzinfo is not None
    assert garment.created_at.utcoffset() == timedelta(0)
    with pytest.raises(ValidationError, match="created_at must be timezone-aware UTC"):
        GarmentMetadata(user_id=uuid4(), category="coat", created_at=datetime(2026, 1, 1))


def test_public_contract_rejects_unknown_fields() -> None:
    with pytest.raises(ValidationError, match="Extra inputs are not permitted"):
        AgentRequest(user_id=uuid4(), session_id=uuid4(), message="hello", surprise=True)


def test_similarity_identifiers_must_match_metadata() -> None:
    garment = GarmentMetadata(user_id=uuid4(), category="coat")
    with pytest.raises(ValidationError, match="user_id must match metadata.user_id"):
        SimilaritySearchResult(garment_id=garment.garment_id, user_id=uuid4(), score=0.8, metadata=garment)
    with pytest.raises(ValidationError, match="garment_id must match metadata.garment_id"):
        SimilaritySearchResult(garment_id=uuid4(), user_id=garment.user_id, score=0.8, metadata=garment)


def test_session_id_is_required_and_must_be_uuid() -> None:
    with pytest.raises(ValidationError, match="session_id"):
        AgentRequest(user_id=uuid4(), message="hello")
    with pytest.raises(ValidationError, match="session_id"):
        AgentRequest(user_id=uuid4(), session_id="not-a-uuid", message="hello")
    with pytest.raises(ValidationError, match="session_id"):
        AgentResponse(request_id=uuid4(), user_id=uuid4(), status=ExecutionStatus.COMPLETED, message="done")


def test_attribute_provenance_requires_present_attribute() -> None:
    with pytest.raises(ValidationError, match="missing style"):
        GarmentMetadata(user_id=uuid4(), category="coat", attribute_provenance={"style": "predicted"})


def _confirmation(user_id: UUID, **changes: object) -> ConfirmationRequired:
    data: dict[str, object] = {
        "user_id": user_id,
        "action": ConfirmationAction.DELETE_GARMENT,
        "target_garment_ids": [uuid4()],
        "reason": "Delete the selected garment",
        "expires_at": datetime.now(timezone.utc) + timedelta(minutes=5),
    }
    data.update(changes)
    return ConfirmationRequired.model_validate(data)


def test_confirmation_has_scope_expiration_and_pending_status() -> None:
    user_id = uuid4()
    challenge = _confirmation(user_id)
    assert challenge.user_id == user_id
    assert challenge.status == ConfirmationStatus.PENDING
    assert challenge.expires_at.utcoffset() == timedelta(0)
    assert challenge.target_garment_ids


@pytest.mark.parametrize(
    ("changes", "message"),
    [
        ({"expires_at": datetime(2026, 1, 1)}, "timezone-aware UTC"),
        ({"expires_at": datetime(2020, 1, 1, tzinfo=timezone.utc)}, "must be in the future"),
        ({"target_garment_ids": []}, "at least 1 item"),
        ({"status": ConfirmationStatus.CONFIRMED}, "must start pending"),
    ],
)
def test_invalid_confirmation_is_rejected(changes: dict[str, object], message: str) -> None:
    with pytest.raises(ValidationError, match=message):
        _confirmation(uuid4(), **changes)


def test_confirmation_targets_must_be_unique() -> None:
    garment_id = uuid4()
    with pytest.raises(ValidationError, match="target_garment_ids must be unique"):
        _confirmation(uuid4(), target_garment_ids=[garment_id, garment_id])


def test_response_confirmation_must_match_user_and_status() -> None:
    user_id = uuid4()
    challenge = _confirmation(uuid4())
    response = {
        "request_id": uuid4(), "session_id": uuid4(), "user_id": user_id,
        "status": ExecutionStatus.AWAITING_CONFIRMATION, "message": "Confirm deletion",
        "confirmation_required": challenge,
    }
    with pytest.raises(ValidationError, match="confirmation user_id must match response user_id"):
        AgentResponse.model_validate(response)
    response["confirmation_required"] = _confirmation(user_id)
    response["status"] = ExecutionStatus.COMPLETED
    with pytest.raises(ValidationError, match="confirmation requires awaiting_confirmation status"):
        AgentResponse.model_validate(response)
