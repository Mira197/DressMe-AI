import { customerText } from "../../services/bo1_aya_englishCopy"
import { useEffect, useState } from "react"
import { Shirt } from "lucide-react"
import {
  BO1AyaApiError,
  bo1AyaWardrobeApi,
} from "../../services/bo1_aya_wardrobeApi"
import type {
  BO1AyaDuplicateRadarCandidate,
} from "../../types/bo1_aya_types"
import {
  BO1_AYA_FINGERPRINT_DISCLAIMER,
  bo1AyaFingerprintCandidateLabel,
  bo1AyaFingerprintCategoryNotice,
  bo1AyaFingerprintErrorMessage,
  bo1AyaFingerprintFormatScore,
  bo1AyaFingerprintRelationLabel,
  bo1AyaFingerprintSafeImagePath,
  bo1AyaFingerprintTranslateReason,
  bo1AyaFingerprintValidateCandidate,
} from "./bo1_aya_passportVisualFingerprintPolicy"
import "./bo1_aya_PassportVisualFingerprint.css"
import { bo1AyaRadarCandidateMatchesGarment } from "./bo1_aya_duplicateRadarPolicy"

type Props = {
  garmentId: string
  indexingStatus: "pending" | "indexed" | "failed"
  onOpenPassport?: (garmentId: string) => void
  titleId?: string
}

function CandidateImage({
  garmentId,
  alt,
}: {
  garmentId: string
  alt: string
}) {
  const [missing, setMissing] = useState(false)
  const imagePath = bo1AyaFingerprintSafeImagePath(garmentId)

  if (!imagePath || missing) {
    return (
      <div className="bo1-aya-fingerprint-photo-fallback">
        <Shirt aria-hidden="true" />
        <span>Photo unavailable</span>
      </div>
    )
  }

  return (
    <img
      src={bo1AyaWardrobeApi.imageUrl(imagePath)}
      alt={alt}
      loading="lazy"
      onError={() => setMissing(true)}
    />
  )
}

export default function BO1AyaPassportVisualFingerprint({
  garmentId,
  indexingStatus,
  onOpenPassport,
  titleId = "passport-fingerprint",
}: Props) {
  const [candidates, setCandidates] = useState<BO1AyaDuplicateRadarCandidate[]>([])
  const [loading, setLoading] = useState<boolean>(true)
  const [error, setError] = useState<string | null>(null)
  const [scoreNote, setScoreNote] = useState<string | null>(null)
  const [interpretation, setInterpretation] = useState<string | null>(null)
  const [attempt, setAttempt] = useState<number>(0)

  useEffect(() => {
    const controller = new AbortController()
    setLoading(true)
    setError(null)
    setCandidates([])
    setScoreNote(null)
    setInterpretation(null)

    if (indexingStatus !== "indexed") {
      setLoading(false)
      setError(
        indexingStatus === "pending"
          ? "This item is still being prepared for visual search. Similar items will be available when it is ready."
          : "Visual search is currently unavailable for this item.",
      )
      return () => controller.abort()
    }

    void (async () => {
      try {
        const response = await bo1AyaWardrobeApi.duplicateRadar(
          garmentId,
          5,
          controller.signal,
        )
        if (controller.signal.aborted) return

        const validCandidates = (response.candidates || []).filter(
          bo1AyaFingerprintValidateCandidate,
        )

        // Verify each candidate is currently active in the wardrobe
        const verified = await Promise.all(
          validCandidates.map(async (candidate) => {
            try {
              const current = await bo1AyaWardrobeApi.getGarment(
                candidate.garment.garment_id,
                controller.signal,
              )
              return bo1AyaRadarCandidateMatchesGarment(candidate, current) ? candidate : null
            } catch (failure) {
              if (failure instanceof BO1AyaApiError && failure.status === 404) {
                return null
              }
              throw failure
            }
          }),
        )

        if (controller.signal.aborted) return

        const activeCandidates = verified.filter(
          (c): c is BO1AyaDuplicateRadarCandidate => c !== null,
        )

        setCandidates(activeCandidates)
        setScoreNote(response.score_note || null)
        setInterpretation(response.interpretation || null)
      } catch (failure) {
        if (controller.signal.aborted) return
        const status = failure instanceof BO1AyaApiError ? failure.status : -1
        setError(bo1AyaFingerprintErrorMessage(status))
      } finally {
        if (!controller.signal.aborted) {
          setLoading(false)
        }
      }
    })()

    return () => controller.abort()
  }, [garmentId, indexingStatus, attempt])

  return (
    <section
      className="bo1-aya-passport-section bo1-aya-passport-fingerprint"
      aria-labelledby={`${titleId}-fingerprint`}
    >
      <div className="bo1-aya-passport-section-head">
        <span>DISCOVER IN YOUR WARDROBE</span>
        <h3 id={`${titleId}-fingerprint`}>
          Similar Items
        </h3>
      </div>

      <p className="bo1-aya-fingerprint-disclaimer">
        {BO1_AYA_FINGERPRINT_DISCLAIMER}
      </p>

      {loading && (
        <p className="bo1-aya-fingerprint-status" role="status">
          Finding similar items…
        </p>
      )}

      {!loading && error && (
        <div className="bo1-aya-fingerprint-error" role="alert">
          <p>{customerText(error)}</p>
          <button type="button" onClick={() => setAttempt((a) => a + 1)}>
            Try Again
          </button>
        </div>
      )}

      {!loading && !error && candidates.length === 0 && (
        <div className="bo1-aya-fingerprint-empty" role="status">
          <p>No similar items were found in your saved wardrobe.</p>
        </div>
      )}

      {!loading && !error && candidates.length > 0 && (
        <>
          <div className="bo1-aya-fingerprint-grid" role="list">
            {candidates.map((candidate) => {
              const label = bo1AyaFingerprintCandidateLabel(candidate.garment)
              const score = bo1AyaFingerprintFormatScore(
                candidate.visual_similarity,
              )
              const categoryNotice = bo1AyaFingerprintCategoryNotice(
                candidate.same_category,
                candidate.garment.category,
              )
              return (
                <article
                  className="bo1-aya-fingerprint-card"
                  key={candidate.garment.garment_id}
                  role="listitem"
                >
                  <div className="bo1-aya-fingerprint-card-media">
                    <CandidateImage
                      garmentId={candidate.garment.garment_id}
                      alt={label}
                    />
                  </div>
                  <div className="bo1-aya-fingerprint-card-body">
                    <h4>{label}</h4>
                    <div className="bo1-aya-fingerprint-badges">
                      {score !== null && (
                        <details className="bo1-aya-fingerprint-score"><summary>Why these items look alike</summary>
                          Visual match score: <strong>{score}</strong>
                        </details>
                      )}
                      <span
                        className={`bo1-aya-fingerprint-relation relation-${candidate.relation}`}
                      >
                        {bo1AyaFingerprintRelationLabel(candidate.relation)}
                      </span>
                    </div>

                    {categoryNotice && (
                      <p className="bo1-aya-fingerprint-warning">
                        {categoryNotice}
                      </p>
                    )}

                    {candidate.reasons && candidate.reasons.length > 0 && (
                      <ul className="bo1-aya-fingerprint-reasons">
                        {candidate.reasons.map((reason, index) => (
                          <li key={index}>
                            {customerText(bo1AyaFingerprintTranslateReason(reason), "Review this possible match before confirming.")}
                          </li>
                        ))}
                      </ul>
                    )}

                    {onOpenPassport && (
                      <button
                        type="button"
                        className="bo1-aya-fingerprint-open-btn"
                        onClick={() =>
                          onOpenPassport(candidate.garment.garment_id)
                        }
                        aria-label={`Open item details for ${label}`}
                      >
                        View Item Details
                      </button>
                    )}
                  </div>
                </article>
              )
            })}
          </div>

          <p className="bo1-aya-fingerprint-note">
            {bo1AyaFingerprintTranslateReason(
              interpretation || scoreNote || "Similarity is a guide, not proof that two items are identical.",
            )}
          </p>
        </>
      )}
    </section>
  )
}
