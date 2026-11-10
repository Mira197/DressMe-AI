"""Deterministic BO1 tool adapters; no LLM, graph, global client or import I/O."""

from __future__ import annotations

from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Callable
from uuid import UUID, uuid4

from pydantic import ValidationError

from ai.bo1_aya.bo1_aya_contracts import AttributeProvenance, ConfirmationAction, ConfirmationRequired, GarmentMetadata, SimilaritySearchResult
from ai.bo1_aya.bo1_aya_duplicate_radar import BO1DuplicateRadar
from ai.bo1_aya.bo1_aya_fashion_universe import BO1FashionUniverse
from ai.bo1_aya.bo1_aya_fashion_review_contracts import PreparedFashionReview
from ai.bo1_aya.bo1_aya_fashion_review_repository import FashionReviewRepository, image_sha256
from ai.bo1_aya.bo1_aya_garment_repository import GarmentConflict, GarmentNotFound
from ai.bo1_aya.bo1_aya_models import IndexingStatus
from ai.bo1_aya.bo1_aya_multimodal_search import search_image, search_text
from ai.bo1_aya.bo1_aya_tool_contracts import (
    AddGarmentInput, AnalysisData, AnalyzeGarmentInput, CheckDuplicatesInput,
    ClassifyFashionCornerInput, ConfirmationData, DuplicateData, FashionCornerData, FindSimilarInput,
    GarmentView, GetWardrobeInsightsInput, ListWardrobeInput, RequestConfirmationInput, SearchData,
    RequestFashionConfirmationInput, SearchWardrobeInput, ToolError, ToolResult, ToolStatus,
    UpdateGarmentInput, WardrobeListData,
)
from ai.bo1_aya.bo1_aya_vector_repository import AuthenticatedUser, BO1VectorRepository
from ai.bo1_aya.bo1_aya_visual_analyzer import BO1VisualAnalysis, BO1VisualAnalyzer
from ai.bo1_aya.bo1_aya_wardrobe_service import WardrobeGarment, WardrobeService
from ai.bo1_aya.bo1_aya_wardrobe_insights import WardrobeInsights, calculate_insights


def _view(item: WardrobeGarment) -> GarmentView:
    return GarmentView(
        metadata=item.metadata, request_id=item.request_id, updated_at=item.updated_at,
        indexing_status=item.indexing_status, indexing_error=item.indexing_error,
    )


def _tool_error(error: Exception) -> ToolError:
    if isinstance(error, PermissionError):
        code, retryable = "FORBIDDEN", False
    elif isinstance(error, (GarmentNotFound, FileNotFoundError, KeyError)):
        code, retryable = "NOT_FOUND", False
    elif isinstance(error, GarmentConflict):
        code, retryable = "CONFLICT", False
    elif isinstance(error, (ValueError, ValidationError)):
        code, retryable = "INVALID_INPUT", False
    elif isinstance(error, (ConnectionError, TimeoutError, RuntimeError, OSError)):
        code, retryable = "DEPENDENCY_ERROR", True
    else:
        code, retryable = "INTERNAL_ERROR", False
    return ToolError(code=code, message=str(error)[:500] or type(error).__name__, cause_type=type(error).__name__, retryable=retryable)


class BO1Tools:
    """One trusted-user tool facade; never takes user or collection IDs in input."""

    def __init__(
        self, principal: AuthenticatedUser, wardrobe: WardrobeService,
        vectors: BO1VectorRepository, analyzer: BO1VisualAnalyzer | None = None,
        *, image_resolver: Callable[[str], Path] | None = None,
        fashion_classifier: BO1FashionUniverse | None = None,
        fashion_reviews: FashionReviewRepository | None = None,
    ) -> None:
        if not isinstance(principal, AuthenticatedUser):
            raise TypeError("trusted AuthenticatedUser is required")
        self._principal = principal
        self._wardrobe = wardrobe
        self._vectors = vectors
        self._analyzer = analyzer if analyzer is not None else BO1VisualAnalyzer()
        self._image_resolver = image_resolver
        self._analyses: dict[UUID, BO1VisualAnalysis] = {}
        self._duplicate_radar = BO1DuplicateRadar()
        self._fashion_classifier = fashion_classifier
        self._fashion_analyses: dict[UUID, tuple[FashionCornerData, list[float]]] = {}
        self._fashion_pending_paths: set[Path] = set()
        self._analysis_paths: dict[UUID, Path] = {}
        self._fashion_sources: dict[UUID, str] = {}
        self._fashion_reviews = fashion_reviews

    def wardrobe_revision(self) -> str:
        """Trusted SQL revision for checking whether a model answer used current data."""
        return self._wardrobe.garments.wardrobe_revision(self._principal)

    def _trusted_image(self, image_ref: str) -> Path:
        if self._image_resolver is None:
            raise RuntimeError("trusted image resolver is not configured")
        path = self._image_resolver(image_ref)
        if not isinstance(path, Path):
            raise TypeError("trusted image resolver must return a Path")
        return path

    def analyze_garment(self, arguments: AnalyzeGarmentInput) -> ToolResult[AnalysisData]:
        try:
            path = self._trusted_image(arguments.image_ref)
            analysis = self._analyzer.analyze(path)
            analysis_id = uuid4()
            if len(self._analyses) >= 100:
                evicted = next(iter(self._analyses))
                self._analyses.pop(evicted)
                self._analysis_paths.pop(evicted, None)
            self._analyses[analysis_id] = analysis
            self._analysis_paths[analysis_id] = path.resolve()
            data = AnalysisData(
                analysis_id=analysis_id, predicted_category=analysis.predicted_category,
                category_matches=analysis.category_matches, ambiguous=analysis.ambiguous,
                abstained=analysis.abstained,
            )
            return ToolResult[AnalysisData](status=ToolStatus.SUCCESS, data=data)
        except Exception as error:
            return ToolResult[AnalysisData](status=ToolStatus.ERROR, error=_tool_error(error))

    def classify_fashion_corner(self, arguments: ClassifyFashionCornerInput) -> ToolResult[FashionCornerData]:
        """Use the phase-1 classifier/embedding once, without opening any store.

        Caches are facade-local and principal-scoped, not persisted approvals.
        Even a failed classification leaves this path blocked from automatic add.
        """
        try:
            path = self._trusted_image(arguments.image_ref).resolve()
            if path not in self._fashion_pending_paths and len(self._fashion_pending_paths) >= 100:
                raise ValueError("Fashion review capacity reached; use the human-reviewed import workflow")
            self._fashion_pending_paths.add(path)
            if self._fashion_classifier is None:
                self._fashion_classifier = BO1FashionUniverse()
            source_hash = image_sha256(path)
            vectors = self._fashion_classifier.runtime.encode_images([path])
            if image_sha256(path) != source_hash:
                raise ValueError("image changed during Fashion analysis")
            if len(vectors) != 1:
                raise ValueError("Expected one authorized image embedding")
            classification = self._fashion_classifier.classify_embedding(
                vectors[0], image_path=arguments.image_ref,
            )
            data = FashionCornerData(analysis_id=uuid4(), classification=classification)
            if len(self._fashion_analyses) >= 100:
                evicted = next(iter(self._fashion_analyses))
                self._fashion_analyses.pop(evicted)
                self._fashion_sources.pop(evicted, None)
            self._fashion_analyses[data.analysis_id] = (data, list(vectors[0]))
            self._fashion_sources[data.analysis_id] = source_hash
            return ToolResult[FashionCornerData](status=ToolStatus.SUCCESS, data=data)
        except Exception as error:
            failure = _tool_error(error)
            failure.message = f"Fashion Universe consultation failed ({type(error).__name__}); no item was saved."
            return ToolResult[FashionCornerData](status=ToolStatus.ERROR, error=failure)

    def fashion_proposal_source(self, analysis_id: UUID) -> str:
        """Application-only cache accessor, never registered as a model tool."""
        return self._fashion_sources[analysis_id]

    def request_fashion_confirmation(self, arguments: RequestFashionConfirmationInput) -> ToolResult[PreparedFashionReview]:
        """Prepare a review of an existing article, never a garment-add grant."""
        try:
            if self._fashion_reviews is None:
                raise RuntimeError("trusted Fashion review repository/resolver is not configured")
            data, _ = self._fashion_analyses[arguments.analysis_id]
            # Validate ownership and image association before consulting neighbors.
            prepared = self._fashion_reviews.prepare(self._principal, arguments.garment_id,
                data.classification, self._fashion_sources[arguments.analysis_id], {})
            duplicates = self.check_duplicates(CheckDuplicatesInput(analysis_id=arguments.analysis_id))
            snapshot = ({"status": "checked", "candidates": [candidate.model_dump(mode="json")
                         for candidate in duplicates.data.candidates if candidate.garment.garment_id != arguments.garment_id]}
                        if duplicates.status is ToolStatus.SUCCESS else
                        {"status": "unavailable", "candidates": [], "error_code": duplicates.error.code})
            prepared = prepared.model_copy(update={"duplicate_snapshot": snapshot})
            return ToolResult[PreparedFashionReview](status=ToolStatus.AWAITING_CONFIRMATION, data=prepared)
        except Exception as error:
            failure = _tool_error(error)
            failure.message = f"Fashion review unavailable ({type(error).__name__}); no article was created or modified."
            return ToolResult[PreparedFashionReview](status=ToolStatus.ERROR, error=failure)

    def restore_fashion_review(self, image_ref: str) -> None:
        """Revalidate a checkpoint's opaque reference for this principal on reopen.

        This is not an LLM tool or approval method. It only restores a denial.
        """
        path = self._trusted_image(image_ref).resolve()
        if path not in self._fashion_pending_paths and len(self._fashion_pending_paths) >= 100:
            raise ValueError("Fashion review capacity reached")
        self._fashion_pending_paths.add(path)

    def add_garment(self, arguments: AddGarmentInput) -> ToolResult[GarmentView]:
        try:
            if (arguments.analysis_id in self._fashion_analyses
                    or self._analysis_paths.get(arguments.analysis_id) in self._fashion_pending_paths):
                raise PermissionError("Fashion proposals require human-reviewed import; this phase cannot approve or save corners")
            analysis = self._analyses[arguments.analysis_id]
            if analysis.abstained or analysis.predicted_category is None:
                raise ValueError("analysis abstained; a user-validated category is required before adding")
            metadata = GarmentMetadata(
                garment_id=arguments.garment_id, user_id=self._principal.user_id,
                category=analysis.predicted_category,
                attribute_provenance={"category": AttributeProvenance.PREDICTED},
            )
            item = self._wardrobe.add_analyzed(self._principal, arguments.request_id, metadata, analysis.embedding)
            view = _view(item)
            if item.indexing_status is IndexingStatus.FAILED:
                error = RuntimeError(item.indexing_error or "vector indexing failed")
                return ToolResult[GarmentView](status=ToolStatus.ERROR, data=view, error=_tool_error(error))
            return ToolResult[GarmentView](status=ToolStatus.SUCCESS, data=view)
        except Exception as error:
            return ToolResult[GarmentView](status=ToolStatus.ERROR, error=_tool_error(error))

    def list_wardrobe(self, arguments: ListWardrobeInput) -> ToolResult[WardrobeListData]:
        try:
            items = self._wardrobe.list_garments(
                self._principal, offset=arguments.offset, limit=arguments.limit,
                category=arguments.category, color=arguments.color, season=arguments.season,
            ) if arguments.garment_id is None else [self._wardrobe.get_garment(self._principal, arguments.garment_id)]
            if any(item is None for item in items):
                raise GarmentNotFound("garment not found")
            filters = {k: str(v) for k, v in arguments.model_dump().items() if k in {"category", "color", "season", "garment_id"} and v is not None}
            total = (1 if arguments.garment_id else self._wardrobe.garments.count_garments(
                self._principal, category=arguments.category, color=arguments.color, season=arguments.season)
                if hasattr(self._wardrobe.garments, "count_garments") else None)
            has_more = (arguments.offset + len(items) < total) if total is not None else len(items) == arguments.limit
            views = []
            for item in items:
                view = _view(item)
                if self._fashion_reviews is not None:
                    try:
                        review = self._fashion_reviews.confirmed_for_article(self._principal, item.metadata.garment_id)
                        view.collection_status = "confirmed" if review else "unassigned"
                        if review:
                            view.collection = {"universe": review.final_universe, "corner": review.final_corner,
                                               "confirmed_at": review.confirmed_at.isoformat()}
                    except (OSError, PermissionError, ValueError):
                        view.collection_status = "unavailable"
                views.append(view)
            return ToolResult[WardrobeListData](
                status=ToolStatus.SUCCESS,
                data=WardrobeListData(items=views, offset=arguments.offset, limit=arguments.limit, total=total,
                    has_more=has_more, next_offset=arguments.offset+len(items) if has_more else None, filters=filters),
            )
        except Exception as error:
            return ToolResult[WardrobeListData](status=ToolStatus.ERROR, error=_tool_error(error))

    def get_wardrobe_insights(self, arguments: GetWardrobeInsightsInput) -> ToolResult[WardrobeInsights]:
        """Read exact active-wardrobe facts for the captured authenticated principal."""
        try:
            data = calculate_insights(
                self._wardrobe.list_active_for_insights(self._principal),
                selected_season=arguments.season,
            )
            return ToolResult[WardrobeInsights](status=ToolStatus.SUCCESS, data=data)
        except Exception as error:
            return ToolResult[WardrobeInsights](status=ToolStatus.ERROR, error=_tool_error(error))

    def _owned_hits(self, hits: list[SimilaritySearchResult]) -> list[SimilaritySearchResult]:
        results: list[SimilaritySearchResult] = []
        for hit in hits:
            item = self._wardrobe.get_garment(self._principal, hit.garment_id)
            if item is None or item.indexing_status is not IndexingStatus.INDEXED:
                continue
            results.append(SimilaritySearchResult(
                garment_id=hit.garment_id, user_id=self._principal.user_id,
                score=hit.score, metadata=item.metadata,
            ))
        return results

    def search_wardrobe(self, arguments: SearchWardrobeInput) -> ToolResult[SearchData]:
        try:
            if arguments.modality == "image":
                hits = search_image(self._vectors, self._principal, self._trusted_image(arguments.query), top_k=arguments.top_k, analyzer=self._analyzer)
            else:
                hits = search_text(self._vectors, self._principal, arguments.query, top_k=arguments.top_k)
            return ToolResult[SearchData](status=ToolStatus.SUCCESS, data=SearchData(results=self._owned_hits(hits)))
        except Exception as error:
            return ToolResult[SearchData](status=ToolStatus.ERROR, error=_tool_error(error))

    def find_similar(self, arguments: FindSimilarInput) -> ToolResult[SearchData]:
        try:
            item = self._wardrobe.get_garment(self._principal, arguments.garment_id)
            if item is None:
                raise GarmentNotFound("garment not found")
            if item.indexing_status is not IndexingStatus.INDEXED:
                raise ValueError("garment vector is not indexed")
            stored = self._vectors.get_garment_vector(self._principal, arguments.garment_id)
            if stored is None:
                raise RuntimeError("indexed garment has no Qdrant vector")
            hits = self._vectors.search_similar(self._principal, stored[1], arguments.top_k + 1)
            results = [hit for hit in self._owned_hits(hits) if hit.garment_id != arguments.garment_id][:arguments.top_k]
            return ToolResult[SearchData](status=ToolStatus.SUCCESS, data=SearchData(results=results))
        except Exception as error:
            return ToolResult[SearchData](status=ToolStatus.ERROR, error=_tool_error(error))

    def check_duplicates(self, arguments: CheckDuplicatesInput) -> ToolResult[DuplicateData]:
        try:
            if arguments.analysis_id in self._fashion_analyses:
                _, embedding = self._fashion_analyses[arguments.analysis_id]
                attributes = {}  # A corner must never be fabricated as a garment category.
            else:
                analysis = self._analyses[arguments.analysis_id]
                embedding = analysis.embedding
                attributes = {"category": analysis.predicted_category}
            hits = self._owned_hits(self._vectors.search_similar(self._principal, embedding, arguments.top_k))
            candidates = self._duplicate_radar.rank(
                attributes, set(), hits,
            )
            return ToolResult[DuplicateData](status=ToolStatus.SUCCESS, data=DuplicateData(candidates=candidates))
        except Exception as error:
            return ToolResult[DuplicateData](status=ToolStatus.ERROR, error=_tool_error(error))

    def update_garment(self, arguments: UpdateGarmentInput) -> ToolResult[GarmentView]:
        try:
            current = self._wardrobe.get_garment(self._principal, arguments.garment_id)
            if current is None:
                raise GarmentNotFound("garment not found")
            changes = arguments.model_dump(exclude_unset=True, exclude={"garment_id"})
            if ("season" in changes and changes["season"] != current.metadata.season
                    and current.metadata.attribute_provenance.get("season") == AttributeProvenance.CONFIRMED):
                raise PermissionError("Confirmed seasons require an explicit season review in the item's passport; they cannot be replaced by an AI prediction.")
            provenance = dict(current.metadata.attribute_provenance)
            for field, value in changes.items():
                if getattr(current.metadata, field) != value:
                    provenance.pop(field, None)  # Do not invent user confirmation.
            metadata = GarmentMetadata.model_validate({
                **current.metadata.model_dump(mode="python"), **changes,
                "attribute_provenance": provenance,
            })
            item = self._wardrobe.update_metadata(self._principal, arguments.garment_id, metadata)
            view = _view(item)
            if item.indexing_status is IndexingStatus.FAILED:
                error = RuntimeError(item.indexing_error or "Qdrant metadata sync failed")
                return ToolResult[GarmentView](status=ToolStatus.ERROR, data=view, error=_tool_error(error))
            return ToolResult[GarmentView](status=ToolStatus.SUCCESS, data=view)
        except Exception as error:
            return ToolResult[GarmentView](status=ToolStatus.ERROR, error=_tool_error(error))

    def request_confirmation(self, arguments: RequestConfirmationInput) -> ToolResult[ConfirmationData]:
        try:
            if arguments.action is ConfirmationAction.DELETE_GARMENT and len(arguments.target_garment_ids) != 1:
                raise ValueError("delete confirmation requires exactly one garment")
            if len(set(arguments.target_garment_ids)) != len(arguments.target_garment_ids):
                raise ValueError("target garment IDs must be unique")
            for garment_id in arguments.target_garment_ids:
                if self._wardrobe.get_garment(self._principal, garment_id) is None:
                    raise GarmentNotFound("confirmation target not found")
            challenge = ConfirmationRequired(
                user_id=self._principal.user_id, action=arguments.action,
                target_garment_ids=arguments.target_garment_ids, reason=arguments.reason,
                expires_at=datetime.now(timezone.utc) + timedelta(minutes=arguments.expires_in_minutes),
            )
            return ToolResult[ConfirmationData](
                status=ToolStatus.AWAITING_CONFIRMATION,
                data=ConfirmationData(challenge=challenge),
            )
        except Exception as error:
            return ToolResult[ConfirmationData](status=ToolStatus.ERROR, error=_tool_error(error))
