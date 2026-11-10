"""Explicitly gated, loopback-only development API for the existing BO1 agent."""

from __future__ import annotations

import os
from contextlib import asynccontextmanager
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
from pathlib import Path
from threading import RLock
from typing import Any, Literal
from uuid import NAMESPACE_URL, UUID, uuid4, uuid5

from fastapi import FastAPI, HTTPException, Query, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, JSONResponse
from pydantic import Field

from ai.bo1_aya.bo1_aya_agent_runner import BO1AgentRunner
from ai.bo1_aya.bo1_aya_config import BO1Settings
from ai.bo1_aya.bo1_aya_confirmation_contracts import Decision
from ai.bo1_aya.bo1_aya_memory import thread_id_for
from ai.bo1_aya.bo1_aya_contracts import AgentRequest, BO1Contract, AttributeProvenance
from ai.bo1_aya.bo1_aya_database import BO1_ROOT
from ai.bo1_aya.bo1_aya_seasons import SeasonValue
from ai.bo1_aya.bo1_aya_tool_contracts import ListWardrobeInput
from ai.bo1_aya.bo1_aya_garment_repository import GarmentConflict, GarmentNotFound
from ai.bo1_aya.bo1_aya_demo_multimodal import (
    BO1DemoMultimodal,
    DuplicateRadarBackendUnavailable,
    DuplicateRadarSourceUnavailable,
)
from ai.bo1_aya.bo1_aya_garment_repository import GarmentRepository
from ai.bo1_aya.bo1_aya_tool_contracts import AttributeComparison
from ai.bo1_aya.bo1_aya_vector_repository import AuthenticatedUser, BO1VectorRepository
from ai.bo1_aya.bo1_aya_visual_analyzer import BO1VisualAnalyzer, MAX_FILE_BYTES
from ai.bo1_aya.bo1_aya_wardrobe_insights import WardrobeInsights, calculate_insights


API_ROOT = BO1_ROOT / ".cache" / "bo1_aya_dev_api"
API_BUSINESS_PATH = API_ROOT / "bo1_aya_business.sqlite3"
API_MEMORY_PATH = API_ROOT / "bo1_aya_memory.sqlite3"
API_QDRANT_PATH = API_ROOT / "bo1_aya_qdrant_data"
API_IMAGE_ROOT = API_ROOT / "bo1_aya_images"
API_PRINCIPAL_ID = uuid5(NAMESPACE_URL, "dressme-ai/bo1-aya/isolated-api-principal")
ALLOWED_ORIGIN = "http://localhost:8443"
IMAGE_TYPES = {"image/jpeg": ".jpg", "image/png": ".png", "image/webp": ".webp"}
ANALYSIS_TTL_SECONDS = 15 * 60


@dataclass
class _ApiAnalysisDraft:
    workflow: BO1DemoMultimodal
    expires_at: datetime


class ReviewedAttributes(BO1Contract):
    category: str = Field(min_length=1, max_length=80)
    color: str | None = Field(default=None, max_length=80)
    style: str | None = Field(default=None, max_length=80)
    season: SeasonValue | None = None
    pattern: Literal["solid", "striped", "checked", "floral", "polka_dot"] | None = None
    sleeve_length: Literal["sleeveless", "short", "long", "not_applicable"] | None = None
    closure: Literal["zipper", "buttons", "open_front", "pullover", "not_applicable"] | None = None


class TextSearch(BO1Contract):
    query: str = Field(min_length=1, max_length=1000)
    top_k: int = Field(default=5, ge=1, le=20)


class ReviewedSeason(BO1Contract):
    season: SeasonValue | None
    expected_updated_at: datetime


class ChatInput(BO1Contract):
    session_id: UUID
    message: str = Field(min_length=1, max_length=4000)
    # Optional passport context: the client may hint which garment is selected.
    # This is NEVER treated as proof of ownership — the server revalidates against
    # SQLite (active + belonging to the current principal) on every turn.
    selected_garment_id: UUID | None = None
    wardrobe_page: ListWardrobeInput | None = None


class ConfirmationInput(BO1Contract):
    session_id: UUID
    decision: Literal["approve", "reject", "cancel"]


class DuplicateRadarHeuristics(BO1Contract):
    """Provisional Duplicate Radar thresholds; not calibrated confidence."""

    probable_duplicate_at: float = Field(ge=-1, le=1)
    very_similar_at: float = Field(ge=-1, le=1)
    calibrated: Literal[False] = False


class DuplicateRadarGarment(BO1Contract):
    """Candidate metadata needed to explain the radar, without principal data."""

    garment_id: UUID
    category: str
    color: str | None = None
    style: str | None = None
    season: str | None = None
    pattern: str | None = None
    sleeve_length: str | None = None
    closure: str | None = None
    attribute_provenance: dict[str, str] = Field(default_factory=dict)


class DuplicateRadarCandidate(BO1Contract):
    garment: DuplicateRadarGarment
    visual_similarity: float = Field(ge=-1, le=1)
    same_category: bool
    relation: Literal["probable_duplicate", "very_similar", "distinct", "uncertain"]
    compared_attributes: dict[str, AttributeComparison]
    uncertain: bool
    reasons: list[str]
    duplicate_confirmed: Literal[False] = False
    reason: str


class DuplicateRadarResponse(BO1Contract):
    """Successful radar result. An empty candidates list means no usable neighbors."""

    status: Literal["available"] = "available"
    candidates: list[DuplicateRadarCandidate]
    score_semantics: Literal["cosine_similarity"] = "cosine_similarity"
    score_note: str = "Cosine similarity is a visual-neighbour score, not a probability."
    interpretation: str = "Candidates are advisory visual neighbours, not proven duplicates."
    heuristics: DuplicateRadarHeuristics


def _public_garment(item: Any) -> dict[str, Any]:
    return {
        "metadata": item.metadata.model_dump(mode="json", exclude={"user_id"}),
        "indexing_status": item.indexing_status.value,
        "updated_at": item.updated_at.isoformat(),
        "image_url": f"/api/bo1-aya/garments/{item.metadata.garment_id}/image",
    }


def create_app(*, llm: Any = None, analyzer: Any = None, root: Path | None = None,
               principal: AuthenticatedUser | None = None, studio_service: Any = None) -> FastAPI:
    """Create one isolated API; injected model/analyzer are for offline tests only."""
    if os.environ.get("BO1_ENABLE_DEV_API") != "1":
        raise RuntimeError("Set BO1_ENABLE_DEV_API=1 to enable the isolated BO1 development API")
    base = (root if root is not None else API_ROOT).resolve()
    if not base.is_relative_to(BO1_ROOT.resolve()):
        raise ValueError("BO1 API storage must remain inside BO1")
    if base.is_relative_to((BO1_ROOT / ".cache" / "bo1_aya_demo").resolve()):
        raise ValueError("BO1 API and CLI storage must be separate")
    if llm is None and not (os.environ.get("GROQ_API_KEY") or os.environ.get("BO1_GROQ_API_KEY")):
        raise RuntimeError("Configure GROQ_API_KEY or BO1_GROQ_API_KEY for the API process")
    if llm is None and not os.environ.get("BO1_GROQ_MODEL"):
        raise RuntimeError("Configure BO1_GROQ_MODEL for the API process")
    business_path = base / "bo1_aya_business.sqlite3"
    memory_path = base / "bo1_aya_memory.sqlite3"
    qdrant_path = base / "bo1_aya_qdrant_data"
    image_root = base / "bo1_aya_images"
    # Server-side injection only: no HTTP field/header can choose an identity.
    principal = principal if principal is not None else AuthenticatedUser(API_PRINCIPAL_ID)
    if not isinstance(principal, AuthenticatedUser):
        raise TypeError("trusted AuthenticatedUser required")
    analyzer_instance = analyzer if analyzer is not None else BO1VisualAnalyzer()
    settings = BO1Settings.model_validate({
        "BO1_QDRANT_MODE": "local", "BO1_QDRANT_LOCAL_PATH": qdrant_path,
        "BO1_GROQ_MODEL": os.environ.get("BO1_GROQ_MODEL") or "openai/gpt-oss-120b",
    })
    lock = RLock()
    drafts: dict[UUID, _ApiAnalysisDraft] = {}

    def discard_draft(analysis_id: UUID) -> None:
        drafts.pop(analysis_id, None)
        for source in image_root.glob(f"bo1_aya_draft_{analysis_id}.*"):
            if source.is_file() and source.parent.resolve() == image_root.resolve():
                source.unlink(missing_ok=True)

    def cleanup_expired_drafts(now: datetime | None = None) -> None:
        current = now or datetime.now(timezone.utc)
        for analysis_id, draft in list(drafts.items()):
            if draft.expires_at <= current:
                discard_draft(analysis_id)

    def resolve_image_ref(image_ref: str) -> Path:
        if not image_ref or Path(image_ref).name != image_ref or any(c in image_ref for c in ("/", "\\", ":")):
            raise PermissionError("Only an isolated BO1 image filename is allowed")
        path = (image_root / image_ref).resolve()
        if not path.is_relative_to(image_root) or not path.is_file():
            raise PermissionError("Image reference is unavailable")
        BO1VisualAnalyzer._validate_image(path)
        return path

    def resolve_article_image(owner: AuthenticatedUser, garment_id: UUID) -> Path:
        if owner != principal or GarmentRepository(runner.database).get_garment(owner, garment_id) is None:
            raise PermissionError("Article image unavailable")
        sources = list(image_root.glob(f"bo1_aya_{garment_id}.*"))
        if len(sources) != 1:
            raise PermissionError("Article image unavailable")
        return resolve_image_ref(sources[0].name)

    runner = BO1AgentRunner(principal, settings=settings, database_path=business_path,
                            memory_path=memory_path, image_resolver=resolve_image_ref, llm=llm,
                            garment_image_resolver=resolve_article_image)
    runner.enforce_fashion_scope = True
    from ai.bo1_aya.bo1_aya_3d_studio_api import StudioJobs
    studio_jobs = StudioJobs(base, principal, studio_service)

    @asynccontextmanager
    async def lifespan(app: FastAPI):
        image_root.mkdir(parents=True, exist_ok=True)
        # Drafts live only in memory; files left by a prior process cannot be confirmed.
        for stale in image_root.glob("bo1_aya_draft_*"):
            if stale.is_file() and stale.parent.resolve() == image_root.resolve():
                stale.unlink(missing_ok=True)
        runner.open()
        app.state.runner = runner
        app.state.principal = principal
        app.state.multimodal = BO1DemoMultimodal(
            principal, image_root, GarmentRepository(runner.database),
            BO1VectorRepository(runner.qdrant), analyzer=analyzer_instance,
        )
        try:
            yield
        finally:
            drafts.clear()
            studio_jobs.close()
            runner.close()

    app = FastAPI(title="BO1 Aya development API", lifespan=lifespan, docs_url=None, redoc_url=None)
    app.add_middleware(CORSMiddleware, allow_origins=[ALLOWED_ORIGIN], allow_methods=["GET", "POST"],
                       allow_headers=["Content-Type"], allow_credentials=False)

    @app.middleware("http")
    async def local_only(request: Request, call_next):
        if request.url.hostname not in {"127.0.0.1", "localhost", "testserver"}:
            return JSONResponse({"detail": "Only loopback hosts are allowed"}, status_code=403)
        origin = request.headers.get("origin")
        if origin is not None and origin != ALLOWED_ORIGIN:
            return JSONResponse({"detail": "Origin is not allowed"}, status_code=403)
        return await call_next(request)

    def wardrobe(request: Request):
        return request.app.state.multimodal.wardrobe

    async def image_body(request: Request) -> tuple[bytes, str]:
        content_type = request.headers.get("content-type", "").split(";", 1)[0].lower()
        if content_type not in IMAGE_TYPES:
            raise HTTPException(415, "JPEG, PNG or WEBP image required")
        chunks = []
        size = 0
        async for chunk in request.stream():
            size += len(chunk)
            if size > MAX_FILE_BYTES:
                raise HTTPException(413, "Image exceeds BO1 size limit")
            chunks.append(chunk)
        if not size:
            raise HTTPException(400, "Image is empty")
        return b"".join(chunks), IMAGE_TYPES[content_type]

    @app.get("/api/bo1-aya/health")
    def health():
        return {"status": "ok", "service": "bo1-aya", "mode": "isolated-development"}

    @app.get("/api/bo1-aya/garments")
    def list_garments(request: Request, offset: int = Query(0, ge=0), limit: int = Query(20, ge=1, le=100)):
        with lock:
            return {"items": [_public_garment(item) for item in wardrobe(request).list_garments(principal, offset=offset, limit=limit)]}

    @app.get("/api/bo1-aya/wardrobe/insights", response_model=WardrobeInsights)
    def wardrobe_insights(
        request: Request,
        season: Literal["spring", "summer", "autumn", "winter"] | None = None,
    ):
        with lock:
            return calculate_insights(
                wardrobe(request).list_active_for_insights(principal), selected_season=season,
            )

    @app.get("/api/bo1-aya/garments/{garment_id}")
    def get_garment(garment_id: UUID, request: Request):
        with lock:
            item = wardrobe(request).get_garment(principal, garment_id)
            if item is None:
                raise HTTPException(404, "Garment not found")
            return _public_garment(item)

    @app.get("/api/bo1-aya/garments/{garment_id}/image")
    def get_image(garment_id: UUID, request: Request):
        with lock:
            if wardrobe(request).get_garment(principal, garment_id) is None:
                raise HTTPException(404, "Garment not found")
            matches = list(image_root.glob(f"bo1_aya_{garment_id}.*"))
            if len(matches) != 1:
                raise HTTPException(404, "Image not available")
            return FileResponse(matches[0])

    @app.post("/api/bo1-aya/garments/{garment_id}/season")
    def review_season(garment_id: UUID, body: ReviewedSeason, request: Request):
        # A structured human correction, never an automatic reclassification.
        with lock:
            service = wardrobe(request)
            item = service.get_garment(principal, garment_id)
            if item is None:
                raise HTTPException(404, "Garment not found")
            current_time = item.updated_at.replace(tzinfo=timezone.utc) if item.updated_at.tzinfo is None else item.updated_at.astimezone(timezone.utc)
            expected_time = body.expected_updated_at.replace(tzinfo=timezone.utc) if body.expected_updated_at.tzinfo is None else body.expected_updated_at.astimezone(timezone.utc)
            if current_time != expected_time:
                raise HTTPException(409, "Item changed; refresh before confirming seasons")
            origins = dict(item.metadata.attribute_provenance)
            if body.season is None:
                origins.pop("season", None)
            else:
                origins["season"] = AttributeProvenance.CONFIRMED
            metadata = item.metadata.model_copy(update={"season": body.season, "attribute_provenance": origins})
            # Validate before persisting; a model_copy alone does not validate updates.
            metadata = type(item.metadata).model_validate(metadata.model_dump())
            try:
                updated = service.update_metadata(principal, garment_id, metadata,
                                                  expected_updated_at=item.updated_at)
            except GarmentConflict as error:
                raise HTTPException(409, "Item changed; refresh before confirming seasons") from error
            except GarmentNotFound as error:
                raise HTTPException(404, "Garment not found") from error
            return _public_garment(updated)

    @app.post("/api/bo1-aya/images/analyze")
    async def analyze_image(request: Request):
        data, extension = await image_body(request)
        draft_id = uuid4()
        path = image_root / f"bo1_aya_draft_{draft_id}{extension}"
        with lock:
            cleanup_expired_drafts()
            path.write_bytes(data)
            workflow = BO1DemoMultimodal(principal, image_root, GarmentRepository(runner.database),
                                         BO1VectorRepository(runner.qdrant), analyzer=analyzer_instance)
            try:
                staged = workflow.stage(str(path))
                suggestions = (analyzer_instance.suggest_attributes(path, staged.analysis.embedding, staged.analysis.predicted_category)
                               if hasattr(analyzer_instance, "suggest_attributes") else {})
                draft_attributes = {"category": staged.analysis.predicted_category}
                draft_attributes.update({key: value.predicted for key, value in suggestions.items()})
            except Exception as error:
                path.unlink(missing_ok=True)
                raise HTTPException(400, f"Image analysis failed ({type(error).__name__})") from error
            try:
                duplicate_candidates = workflow.duplicate_candidates(
                    staged.analysis.embedding, draft_attributes, top_k=10,
                )
                duplicate_check_status = "checked"
            except Exception:
                # Radar is advisory only; a Qdrant/SQLite lookup outage must not block a reviewed add.
                duplicate_candidates = []
                duplicate_check_status = "unavailable"
            expires_at = datetime.now(timezone.utc) + timedelta(seconds=ANALYSIS_TTL_SECONDS)
            drafts[draft_id] = _ApiAnalysisDraft(workflow=workflow, expires_at=expires_at)
            analysis = staged.analysis
            return {"analysis_id": str(draft_id), "expires_at": expires_at.isoformat(),
                    "predicted_category": analysis.predicted_category,
                    "ambiguous": analysis.ambiguous, "abstained": analysis.abstained,
                    "category_matches": [match.model_dump() for match in analysis.category_matches],
                    "attribute_suggestions": {key: value.model_dump() for key, value in suggestions.items()},
                    "duplicate_candidates": [
                        candidate.model_dump(mode="json", exclude={"garment": {"user_id"}})
                        for candidate in duplicate_candidates
                    ],
                    "duplicate_check_status": duplicate_check_status,
                    "requires_review": True}

    @app.post("/api/bo1-aya/images/{analysis_id}/confirm")
    def confirm_add(analysis_id: UUID, body: ReviewedAttributes):
        with lock:
            draft = drafts.get(analysis_id)
            if draft is not None and draft.expires_at <= datetime.now(timezone.utc):
                discard_draft(analysis_id)
                raise HTTPException(410, "Image analysis expired; analyze the image again")
            cleanup_expired_drafts()
            draft = drafts.get(analysis_id)
            if draft is None:
                raise HTTPException(404, "Analysis not found or already confirmed")
            workflow = draft.workflow
            # Report the durable pre-save state, not a guess based on the UI.
            staged = workflow.pending
            prior = None
            if staged is not None:
                identity = uuid5(principal.user_id, f"bo1_aya_image:{staged.sha256_hex}")
                prior = workflow.wardrobe.garments.get_by_request(
                    principal, uuid5(identity, "bo1_aya_reviewed_add"))
            disposition = "restored" if prior is not None and prior.deleted_at is not None else "existing" if prior is not None else "created"
            try:
                item = workflow.save(**body.model_dump())
            except (ValueError, PermissionError) as error:
                raise HTTPException(409, str(error)) from error
            if workflow.pending is None:
                source = next(image_root.glob(f"bo1_aya_draft_{analysis_id}.*"))
                target = image_root / f"bo1_aya_{item.metadata.garment_id}{source.suffix}"
                source.replace(target)
                del drafts[analysis_id]
            return {**_public_garment(item), "addition_outcome": disposition}

    @app.post("/api/bo1-aya/search/text")
    def search_text(body: TextSearch, request: Request):
        with lock:
            hits = request.app.state.multimodal.search_text(body.query, top_k=body.top_k)
            return {"results": [hit.model_dump(mode="json", exclude={"user_id": True, "metadata": {"user_id"}}) for hit in hits]}

    @app.post("/api/bo1-aya/search/image")
    async def search_image(request: Request, top_k: int = Query(5, ge=1, le=20)):
        data, extension = await image_body(request)
        path = image_root / f"bo1_aya_query_{uuid4()}{extension}"
        with lock:
            try:
                path.write_bytes(data)
                hits = request.app.state.multimodal.search_image(str(path), top_k=top_k)
                return {"results": [hit.model_dump(mode="json", exclude={"user_id": True, "metadata": {"user_id"}}) for hit in hits]}
            except (ValueError, PermissionError) as error:
                raise HTTPException(400, type(error).__name__) from error
            finally:
                path.unlink(missing_ok=True)

    @app.get("/api/bo1-aya/garments/{garment_id}/similar")
    def similar(garment_id: UUID, request: Request, top_k: int = Query(5, ge=1, le=20)):
        with lock:
            try:
                hits = request.app.state.multimodal.similar(garment_id, top_k=top_k)
            except ValueError as error:
                raise HTTPException(404, type(error).__name__) from error
            return {"results": [hit.model_dump(mode="json", exclude={"user_id": True, "metadata": {"user_id"}}) for hit in hits]}

    @app.get("/api/bo1-aya/garments/{garment_id}/duplicates", response_model=DuplicateRadarResponse)
    def duplicate_radar(garment_id: UUID, request: Request, top_k: int = Query(5, ge=1, le=20)):
        """Read-only classification of this user's stored garment neighbors."""
        with lock:
            workflow = request.app.state.multimodal
            try:
                candidates = workflow.duplicates(garment_id, top_k=top_k)
            except DuplicateRadarSourceUnavailable as error:
                raise HTTPException(409, "Duplicate Radar unavailable for this garment") from error
            except DuplicateRadarBackendUnavailable as error:
                raise HTTPException(503, "Duplicate Radar is temporarily unavailable") from error
            except ValueError as error:
                # Do not reveal whether an absent garment belongs to another user.
                raise HTTPException(404, "Garment not found") from error
            return DuplicateRadarResponse(
                candidates=[DuplicateRadarCandidate.model_validate(
                    candidate.model_dump(mode="json", exclude={
                        "garment": {"user_id", "image_uri", "brand", "tags", "created_at"},
                    })
                ) for candidate in candidates],
                heuristics=DuplicateRadarHeuristics(
                    probable_duplicate_at=workflow.duplicate_radar.probable_duplicate_at,
                    very_similar_at=workflow.duplicate_radar.very_similar_at,
                ),
            )

    @app.post("/api/bo1-aya/chat")
    def chat(body: ChatInput, request: Request):
        with lock:
            # Validate the optional passport target against SQLite.
            # The React-supplied ID is NEVER accepted as proof of ownership.
            verified_context: dict[str, Any] = {}
            if body.wardrobe_page is not None:
                verified_context["wardrobe_page"] = body.wardrobe_page.model_dump(mode="json", exclude_none=True)
            elif body.message.strip().lower().rstrip('?.!') in {
                "what clothes do i have in my wardrobe", "show my complete wardrobe", "list my entire wardrobe",
                "what items do i have in my wardrobe", "show all my wardrobe items",
            }:
                verified_context["wardrobe_page"] = {"offset":0,"limit":20}
            if body.selected_garment_id is not None:
                item = wardrobe(request).get_garment(principal, body.selected_garment_id)
                if item is None:
                    # Fail-closed: invalid, deleted, non-existent, or foreign garment returns 404.
                    # Do not reveal whether the garment exists for another principal.
                    raise HTTPException(404, "Garment not found")
                # Build a human-readable context block — UUIDs are kept internal.
                meta = item.metadata
                label_parts = [p for p in [meta.color, meta.category] if p]
                label = " ".join(label_parts) if label_parts else meta.category
                verified_context.update({
                    "selected_garment": {
                        # garment_id stays internal; label is safe for prose
                        "garment_id": str(meta.garment_id),
                        "label": label,
                        "category": meta.category,
                        "color": meta.color,
                        "style": meta.style,
                        "season": meta.season,
                        "pattern": meta.pattern,
                        "sleeve_length": meta.sleeve_length,
                        "closure": meta.closure,
                        "indexing_status": item.indexing_status.value,
                        "attribute_provenance": {
                            k: v.value for k, v in meta.attribute_provenance.items()
                        },
                    }
                })
            try:
                response = runner.submit(AgentRequest(
                    user_id=principal.user_id,
                    session_id=body.session_id,
                    message=body.message,
                    context=verified_context,
                ))
            except PermissionError as error:
                raise HTTPException(409, "Resolve the pending confirmation before another message") from error
            payload = response.model_dump(mode="json", exclude={"user_id": True,
                                                              "confirmation_required": {"user_id"},
                                                              "confirmation": {"user_id"}})
            if response.fashion_review is not None:
                from ai.bo1_aya.bo1_aya_fashion_api import public_review
                payload["fashion_review"] = public_review(response.fashion_review).model_dump(mode="json")
            return payload


    @app.post("/api/bo1-aya/confirmations/{confirmation_id}/decision")
    def decide(confirmation_id: UUID, body: ConfirmationInput):
        with lock:
            try:
                outcome = runner.resume_confirmation(principal, confirmation_id, session_id=body.session_id,
                                                     decision=Decision(body.decision))
            except (PermissionError, LookupError, ValueError) as error:
                raise HTTPException(409, "Confirmation is unavailable for this session") from error
            return outcome.model_dump(mode="json")

    @app.get("/api/bo1-aya/confirmations/{confirmation_id}")
    def confirmation_status(confirmation_id: UUID, session_id: UUID):
        with lock:
            try:
                thread_id = thread_id_for(principal, session_id)
                record = runner.confirmations.get(principal, confirmation_id,
                                                  thread_id=thread_id, session_id=session_id)
            except (PermissionError, LookupError, ValueError) as error:
                raise HTTPException(404, "Confirmation not found for this session") from error
            effective_status = record.status.value
            if effective_status == "pending":
                if record.expires_at <= datetime.now(timezone.utc):
                    effective_status = "expired"
                else:
                    try:
                        runner.confirmations.require_active(principal, confirmation_id,
                                                            thread_id=thread_id, session_id=session_id)
                    except (PermissionError, LookupError, ValueError):
                        effective_status = "unavailable"
            return {"confirmation_id": str(confirmation_id), "status": effective_status,
                    "garment_id": str(record.garment_id), "expires_at": record.expires_at.isoformat()}

    from ai.bo1_aya.bo1_aya_fashion_api import register_fashion_routes
    register_fashion_routes(app, runner=runner, principal=principal, lock=lock,
                            image_resolver=resolve_article_image)
    from ai.bo1_aya.bo1_aya_3d_studio_api import register_3d_studio_routes
    register_3d_studio_routes(app, jobs=studio_jobs, image_body=image_body)
    return app
