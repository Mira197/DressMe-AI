"""Fashion HTTP adapters for the existing BO1 application and review workflow.

No client identity, filesystem path, LLM decision or new persistence logic.
Predictions are process-local drafts; confirmed reviews remain in SQLite.
"""

from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
from typing import Literal
from uuid import UUID

from fastapi import HTTPException
from pydantic import Field
from sqlalchemy.exc import SQLAlchemyError

from ai.bo1_aya.bo1_aya_contracts import BO1Contract
from ai.bo1_aya.bo1_aya_fashion_review_contracts import FashionReviewDecision, fashion_corner_choices
from ai.bo1_aya.bo1_aya_fashion_review_repository import FashionReviewConflict
from ai.bo1_aya.bo1_aya_fashion_universe_contracts import FashionCornerPrediction
from ai.bo1_aya.bo1_aya_garment_repository import GarmentRepository
from ai.bo1_aya.bo1_aya_memory import thread_id_for
from ai.bo1_aya.bo1_aya_tool_contracts import ClassifyFashionCornerInput, ToolStatus


class FashionSessionInput(BO1Contract):
    """Session scopes a draft; never serves as proof of user identity."""
    session_id: UUID


class FashionConfirmationInput(FashionSessionInput):
    analysis_id: UUID


class PublicFashionClassification(BO1Contract):
    """Scores are mean cosine similarities, not calibrated probabilities."""
    prediction: FashionCornerPrediction
    second_prediction: FashionCornerPrediction
    score_margin: float
    review_margin: float
    ambiguous: bool
    verification_status: str
    config_version: str
    score_semantics: Literal["mean_cosine_similarity"] = "mean_cosine_similarity"
    requires_human_validation: Literal[True] = True
    taxonomy_membership: Literal["unverified"] = "unverified"
    out_of_taxonomy_detection: Literal["not_calibrated"] = "not_calibrated"


class PublicFashionProposal(BO1Contract):
    analysis_id: UUID
    garment_id: UUID
    session_id: UUID
    expires_at: datetime
    classification: PublicFashionClassification
    corners: dict[str, list[str]] = Field(default_factory=fashion_corner_choices)


class PublicFashionReview(BO1Contract):
    confirmation_id: UUID
    garment_id: UUID
    session_id: UUID
    status: Literal["pending", "rejected", "expired", "consumed"]
    classification: PublicFashionClassification
    final_universe: str | None
    final_corner: str | None
    expires_at: datetime
    confirmed_at: datetime | None
    config_version: str
    corners: dict[str, list[str]] = Field(default_factory=fashion_corner_choices)
    duplicate_snapshot: dict


def public_classification(value) -> PublicFashionClassification:
    fields = set(PublicFashionClassification.model_fields) - {
        "requires_human_validation", "taxonomy_membership", "out_of_taxonomy_detection"}
    return PublicFashionClassification.model_validate(value.model_dump(include=fields))


def public_review(record) -> PublicFashionReview:
    # Project duplicate metadata through the existing public HTTP contract.
    from ai.bo1_aya.bo1_aya_api import DuplicateRadarCandidate
    snapshot = record.duplicate_snapshot
    candidates = []
    for candidate in snapshot.get("candidates", []):
        garment = candidate["garment"]
        public_garment = {k: v for k, v in garment.items()
                          if k in DuplicateRadarCandidate.model_fields["garment"].annotation.model_fields}
        candidates.append(DuplicateRadarCandidate.model_validate(
            {**candidate, "garment": public_garment}).model_dump(mode="json"))
    fields = {name: getattr(record, name) for name in PublicFashionReview.model_fields
              if name not in {"classification", "corners", "duplicate_snapshot"}}
    return PublicFashionReview(**fields, classification=public_classification(record.classification),
        duplicate_snapshot={"status": snapshot.get("status", "unavailable"), "candidates": candidates})


@dataclass(frozen=True)
class _Draft:
    proposal: PublicFashionProposal
    classification: object
    source_hash: str


def register_fashion_routes(app, *, runner, principal, lock, image_resolver):
    """Register within the existing app, sharing identity, lifecycle and lock."""
    prefix = "/api/bo1-aya/garments/{garment_id}/fashion"
    drafts: dict[UUID, _Draft] = {}

    def owned(garment_id):
        if GarmentRepository(runner.database).get_garment(principal, garment_id) is None:
            raise HTTPException(404, "Garment not found")

    def proposal(garment_id, analysis_id, session_id):
        owned(garment_id)
        draft = drafts.get(analysis_id)
        if draft is None or draft.proposal.garment_id != garment_id or draft.proposal.session_id != session_id:
            raise HTTPException(404, "Fashion proposal not found for this article/session")
        if draft.proposal.expires_at <= datetime.now(timezone.utc):
            raise HTTPException(410, "Fashion proposal expired; classify the image again")
        try:
            runner.fashion_reviews.prepare(principal, garment_id, draft.classification, draft.source_hash, {})
        except (FashionReviewConflict, PermissionError, OSError, ValueError) as error:
            raise HTTPException(409, "Article or image changed; classify the current image again") from error
        return draft.proposal

    def review(garment_id, confirmation_id, session_id):
        owned(garment_id)
        try:
            record = runner.fashion_reviews.get(principal, confirmation_id,
                thread_id=thread_id_for(principal, session_id), session_id=session_id)
        except FashionReviewConflict as error:
            raise HTTPException(404, "Fashion confirmation not found") from error
        if record.garment_id != garment_id:
            raise HTTPException(404, "Fashion confirmation not found")
        return record

    @app.post(prefix + "/classify", response_model=PublicFashionProposal)
    def classify(garment_id: UUID, body: FashionSessionInput):
        with lock:
            owned(garment_id)
            try:
                path = image_resolver(principal, garment_id)
            except (PermissionError, OSError, ValueError) as error:
                raise HTTPException(409, "Valid stored article image required") from error
            result = runner.business.classify_fashion_corner(ClassifyFashionCornerInput(image_ref=path.name))
            if result.status != ToolStatus.SUCCESS:
                raise HTTPException(503, "Local Fashion classifier unavailable; no classification was saved")
            data = result.data
            output = PublicFashionProposal(analysis_id=data.analysis_id, garment_id=garment_id,
                session_id=body.session_id, expires_at=datetime.now(timezone.utc) + timedelta(minutes=15),
                classification=public_classification(data.classification))
            if len(drafts) >= 100:
                drafts.pop(next(iter(drafts)))
            drafts[data.analysis_id] = _Draft(output, data.classification,
                runner.business.fashion_proposal_source(data.analysis_id))
            return output

    @app.get(prefix + "/proposals/{analysis_id}", response_model=PublicFashionProposal)
    def get_proposal(garment_id: UUID, analysis_id: UUID, session_id: UUID):
        with lock:
            return proposal(garment_id, analysis_id, session_id)

    @app.post(prefix + "/confirmations", response_model=PublicFashionReview)
    def request_confirmation(garment_id: UUID, body: FashionConfirmationInput):
        with lock:
            proposal(garment_id, body.analysis_id, body.session_id)
            try:
                record = runner.request_fashion_confirmation(principal, analysis_id=body.analysis_id,
                    garment_id=garment_id, session_id=body.session_id)
            except (FashionReviewConflict, PermissionError, OSError, ValueError) as error:
                raise HTTPException(409, "Fashion confirmation unavailable; article changed or review already pending") from error
            except (SQLAlchemyError, RuntimeError) as error:
                raise HTTPException(503, "Fashion confirmation could not be persisted; inspect its status before retrying") from error
            return public_review(record)

    @app.get(prefix + "/confirmations/{confirmation_id}", response_model=PublicFashionReview)
    def get_confirmation(garment_id: UUID, confirmation_id: UUID, session_id: UUID):
        with lock:
            record = review(garment_id, confirmation_id, session_id)
            if record.status == "pending":
                if record.expires_at <= runner.fashion_reviews.clock():
                    record = record.model_copy(update={"status": "expired"})
                else:
                    try:
                        runner.fashion_reviews.require_active(principal, confirmation_id,
                            thread_id=thread_id_for(principal, session_id), session_id=session_id)
                    except (FashionReviewConflict, PermissionError, OSError, ValueError) as error:
                        raise HTTPException(409, "Article or image changed; this proposal cannot be approved") from error
            return public_review(record)

    @app.post(prefix + "/confirmations/{confirmation_id}/decision", response_model=PublicFashionReview)
    def decide(garment_id: UUID, confirmation_id: UUID, body: FashionReviewDecision):
        with lock:
            if body.confirmation_id != confirmation_id or body.garment_id != garment_id:
                raise HTTPException(422, "Decision does not match the targeted article/confirmation")
            record = review(garment_id, confirmation_id, body.session_id)
            if record.status != "pending":
                raise HTTPException(409, "Fashion confirmation already resolved; decisions cannot be replayed")
            try:
                decided = runner.resume_fashion_confirmation(principal, body)
            except (FashionReviewConflict, PermissionError, OSError, ValueError) as error:
                raise HTTPException(409, "Fashion decision rejected; review is unavailable or article/image changed") from error
            except Exception as error:
                # SQL may already be committed. Never retry a decision blindly.
                raise HTTPException(503, "Fashion decision delivery failed; read confirmation status before recovery") from error
            if decided.status == "expired":
                raise HTTPException(410, "Fashion confirmation expired; no corner was saved")
            return public_review(decided)

    @app.post(prefix + "/confirmations/{confirmation_id}/recover", response_model=PublicFashionReview)
    def recover(garment_id: UUID, confirmation_id: UUID, body: FashionSessionInput):
        with lock:
            review(garment_id, confirmation_id, body.session_id)
            try:
                return public_review(runner.recover_fashion_resume(principal, confirmation_id,
                    session_id=body.session_id))
            except (FashionReviewConflict, PermissionError, ValueError) as error:
                raise HTTPException(409, "No resolved interrupted Fashion decision to recover") from error
            except Exception as error:
                raise HTTPException(503, "Fashion checkpoint recovery unavailable") from error

    @app.get(prefix + "/confirmed", response_model=PublicFashionReview | None)
    def confirmed(garment_id: UUID):
        with lock:
            owned(garment_id)
            try:
                record = runner.fashion_reviews.confirmed_for_article(principal, garment_id)
            except (FashionReviewConflict, PermissionError, OSError, ValueError) as error:
                raise HTTPException(409, "Confirmed Fashion assignment is stale for the current image") from error
            return public_review(record) if record is not None else None
