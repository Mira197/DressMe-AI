"""Conservative BO1 duplicate-candidate classification over existing CLIP hits.

The thresholds are provisional heuristics, not calibrated probabilities or a
claim of duplicate-detection accuracy. They are constructor-configurable so a
later annotated evaluation can replace them without changing the CLIP index.
"""

from __future__ import annotations

from typing import Mapping

from ai.bo1_aya.bo1_aya_contracts import AttributeProvenance, GarmentMetadata, SimilaritySearchResult
from ai.bo1_aya.bo1_aya_tool_contracts import AttributeComparison, DuplicateCandidate
from ai.bo1_aya.bo1_aya_article_policy import article_family


class BO1DuplicateRadar:
    """Classify active, already-authorized vector hits; never mutates garments."""

    def __init__(self, *, probable_duplicate_at: float = 0.96, very_similar_at: float = 0.82) -> None:
        if not (-1 <= very_similar_at < probable_duplicate_at <= 1):
            raise ValueError("thresholds must satisfy -1 <= very_similar_at < probable_duplicate_at <= 1")
        self.probable_duplicate_at = probable_duplicate_at
        self.very_similar_at = very_similar_at

    @staticmethod
    def _normalize(value: str | None) -> str | None:
        if value is None or not value.strip():
            return None
        return " ".join(value.casefold().replace("_", " ").replace("-", " ").split())

    def classify(
        self,
        incoming: Mapping[str, str | None],
        confirmed_incoming: set[str],
        hit: SimilaritySearchResult,
    ) -> DuplicateCandidate:
        candidate = hit.metadata
        compared: dict[str, AttributeComparison] = {}
        reliable_matches = 0
        reliable_conflicts = []
        for field in ("category", "color", "style", "pattern", "sleeve_length", "closure"):
            left = self._normalize(incoming.get(field))
            right = self._normalize(getattr(candidate, field))
            if left is None or right is None:
                continue
            reliable = (
                field in confirmed_incoming
                and candidate.attribute_provenance.get(field) is AttributeProvenance.CONFIRMED
            )
            matches = left == right
            compared[field] = AttributeComparison(
                incoming_value=incoming[field], candidate_value=getattr(candidate, field),
                matches=matches, reliable=reliable,
            )
            if reliable:
                if matches:
                    reliable_matches += 1
                else:
                    reliable_conflicts.append(field)

        reasons: list[str] = ["CLIP cosine similarity is a visual-neighbour signal, not proof of identity."]
        unverified_conflicts = [field for field, comparison in compared.items()
                                if not comparison.reliable and not comparison.matches]
        if unverified_conflicts:
            reasons.append("Unconfirmed attribute differences (not decisive): " + ", ".join(unverified_conflicts) + ".")
        left_family = article_family(incoming.get("category"))
        right_family = article_family(candidate.category)
        different_families = left_family is not None and right_family is not None and left_family != right_family
        if reliable_conflicts:
            reasons.append("Confirmed metadata conflicts: " + ", ".join(reliable_conflicts) + ".")
            relation = "uncertain"
        elif different_families:
            # Keep the hit/warning: a predicted category must not hard-filter
            # retrieval. But visual proximity alone cannot establish identity.
            relation = "uncertain"
            reasons.append("Article families differ; this is a visual neighbour, not a plausible duplicate without human verification.")
        elif hit.score < self.very_similar_at:
            relation = "distinct"
            reasons.append("Cosine score is below the provisional very-similar heuristic.")
        elif hit.score >= self.probable_duplicate_at:
            if "category" in compared and compared["category"].reliable and reliable_matches >= 2:
                relation = "probable_duplicate"
                reasons.append("High visual similarity and at least two matching confirmed attributes, including category.")
            else:
                relation = "uncertain"
                reasons.append("High visual similarity, but confirmed metadata is insufficient for a probable-duplicate label.")
        elif "category" in compared:
            relation = "very_similar"
            reasons.append("Visual similarity exceeds the provisional neighbour heuristic; identity remains unverified.")
        else:
            relation = "uncertain"
            reasons.append("Visual similarity is elevated, but category metadata is unavailable.")

        return DuplicateCandidate(
            garment=candidate,
            visual_similarity=hit.score,
            same_category=(
                self._normalize(incoming.get("category")) is not None
                and self._normalize(incoming.get("category")) == self._normalize(candidate.category)
            ),
            relation=relation,
            compared_attributes=compared,
            uncertain=relation == "uncertain",
            reasons=reasons,
            reason=" ".join(reasons),
        )

    def rank(
        self,
        incoming: Mapping[str, str | None],
        confirmed_incoming: set[str],
        hits: list[SimilaritySearchResult],
    ) -> list[DuplicateCandidate]:
        """Deduplicate by garment ID and sort deterministically by score then ID."""
        best: dict[str, SimilaritySearchResult] = {}
        for hit in hits:
            key = str(hit.garment_id)
            if key not in best or hit.score > best[key].score:
                best[key] = hit
        ordered = sorted(best.values(), key=lambda item: (-item.score, str(item.garment_id)))
        return [self.classify(incoming, confirmed_incoming, hit) for hit in ordered]

