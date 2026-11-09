import { customerText } from "../../services/bo1_aya_englishCopy"
import { useEffect, useRef, useState } from "react"
import { Network, Shirt } from "lucide-react"
import type {
  BO1AyaDuplicateRadarCandidate,
  BO1AyaDuplicateRadarResponse,
  BO1AyaGarment,
} from "../../types/bo1_aya_types"
import {
  BO1AyaApiError,
  bo1AyaWardrobeApi,
} from "../../services/bo1_aya_wardrobeApi"
import {
  bo1AyaDuplicateRadarPositions,
  bo1AyaRadarCandidateMatchesGarment,
  bo1AyaRadarErrorMessage,
  bo1AyaRadarRequestIsCurrent,
  bo1AyaRadarSourceMatchesCurrent,
} from "./bo1_aya_duplicateRadarPolicy"

type Props = {
  source: BO1AyaGarment
  imageUrl: (path: string) => string
  onClose: () => void
}

type VerifiedRadar = BO1AyaDuplicateRadarResponse & { staleCount: number }

function label(garment: { category: string; color: string | null }): string {
  return (
    [garment.color, garment.category].filter(Boolean).join(" ") ||
    garment.category
  )
}

function RadarImage({ src, alt }: { src: string | null; alt: string }) {
  const [unavailable, setUnavailable] = useState(false)
  if (!src || unavailable)
    return (
      <span className="bo1-aya-radar-image-fallback">
        <Shirt aria-label="Image unavailable" />
      </span>
    )
  return (
    <img
      src={src}
      alt={alt}
      loading="lazy"
      onError={() => setUnavailable(true)}
    />
  )
}

function relationLabel(
  relation: BO1AyaDuplicateRadarCandidate["relation"],
): string {
  const labels: Record<BO1AyaDuplicateRadarCandidate["relation"], string> = {
    probable_duplicate: "Probable duplicate",
    very_similar: "Very similar",
    distinct: "Distinct",
    uncertain: "Uncertain",
  }
  return labels[relation]
}

export default function BO1AyaDuplicateRadar({
  source,
  imageUrl,
  onClose,
}: Props) {
  const [radar, setRadar] = useState<VerifiedRadar | null>(null)
  const [loading, setLoading] = useState(true)
  const [error, setError] = useState<string | null>(null)
  const [activeId, setActiveId] = useState<string | null>(null)
  const [attempt, setAttempt] = useState(0)
  const requestVersion = useRef(0)

  useEffect(() => {
    const controller = new AbortController()
    const version = ++requestVersion.current
    const sourceId = source.metadata.garment_id
    let mounted = true
    const current = () =>
      mounted &&
      !controller.signal.aborted &&
      bo1AyaRadarRequestIsCurrent(
        sourceId,
        source.metadata.garment_id,
        version,
        requestVersion.current,
      )

    setLoading(true)
    setError(null)
    setRadar(null)
    setActiveId(null)

    void (async () => {
      try {
        const response = await bo1AyaWardrobeApi.duplicateRadar(
          sourceId,
          5,
          controller.signal,
        )
        const currentSource = await bo1AyaWardrobeApi.getGarment(
          sourceId,
          controller.signal,
        )
        if (!bo1AyaRadarSourceMatchesCurrent(source, currentSource)) {
          throw new BO1AyaApiError(
            "The selected item changed during your search. Search again for the current item.",
            409,
          )
        }
        const checked = await Promise.all(
          response.candidates.map(async (candidate) => {
            try {
              const currentGarment = await bo1AyaWardrobeApi.getGarment(
                candidate.garment.garment_id,
                controller.signal,
              )
              return bo1AyaRadarCandidateMatchesGarment(
                candidate,
                currentGarment,
              )
                ? candidate
                : null
            } catch (failure) {
              if (failure instanceof BO1AyaApiError && failure.status === 404)
                return null
              throw failure
            }
          }),
        )
        if (!current()) return
        const candidates = checked.filter(
          (candidate): candidate is BO1AyaDuplicateRadarCandidate =>
            candidate !== null,
        )
        setRadar({
          ...response,
          candidates,
          staleCount: checked.length - candidates.length,
        })
      } catch (failure) {
        if (!current()) return
        const status = failure instanceof BO1AyaApiError ? failure.status : -1
        setError(
          status === 409 &&
            failure instanceof Error &&
            failure.message.includes("changed")
            ? failure.message
            : bo1AyaRadarErrorMessage(status),
        )
      } finally {
        if (current()) setLoading(false)
      }
    })()

    return () => {
      mounted = false
      controller.abort()
    }
  }, [source, attempt])

  const selectedCandidate =
    radar?.candidates.find(
      (candidate) => candidate.garment.garment_id === activeId,
    ) ?? null
  const positions = bo1AyaDuplicateRadarPositions(radar?.candidates.length ?? 0)
  const sourceImage = source.image_url ? imageUrl(source.image_url) : null

  return (
    <section
      className="bo1-aya-radar"
      aria-label="Duplicate Radar"
      aria-busy={loading}
    >
      <header className="bo1-aya-radar-heading">
        <div>
          <span className="bo1-aya-gallery-kicker">IN YOUR WARDROBE</span>
          <h2>
            <Network aria-hidden="true" /> Similar Items
          </h2>
          <p>
            Similar items to explore, not confirmed duplicates.
          </p>
        </div>
        <button type="button" className="bo1-aya-radar-close" onClick={onClose}>
          Back to Gallery
        </button>
      </header>

      {loading && (
        <p className="bo1-aya-radar-status" role="status">
          Finding similar items…
        </p>
      )}
      {error && (
        <div className="bo1-aya-radar-error" role="alert">
          <p>{customerText(error)}</p>
          <button
            type="button"
            onClick={() => setAttempt((value) => value + 1)}
          >
            Try Again
          </button>
        </div>
      )}
      {!loading && !error && radar && (
        <>
          {radar.staleCount > 0 && (
            <p className="bo1-aya-radar-status" role="status">
              {radar.staleCount} neighbor(s) changed or disappeared during
              verification and were hidden.
            </p>
          )}
          {radar.candidates.length === 0 && (
            <div className="bo1-aya-radar-empty" role="status">
              {radar.staleCount > 0
                ? "No neighbors remain available after current-record verification."
                : "No current visual neighbors were returned for this garment."}
            </div>
          )}
          {radar.candidates.length > 0 && (
            <>
              <div
                className="bo1-aya-radar-stage"
                aria-label={`${radar.candidates.length} verified visual neighbor(s)`}
              >
                <svg
                  className="bo1-aya-radar-links"
                  viewBox="0 0 100 100"
                  preserveAspectRatio="none"
                  aria-hidden="true"
                >
                  {radar.candidates.map((candidate, index) => (
                    <line
                      key={candidate.garment.garment_id}
                      x1="50"
                      y1="50"
                      x2={positions[index].x}
                      y2={positions[index].y}
                      className={`relation-${candidate.relation}`}
                    />
                  ))}
                </svg>
                <article
                  className="bo1-aya-radar-source"
                  aria-label={`Source garment: ${label(source.metadata)}`}
                >
                  <span className="bo1-aya-radar-source-image">
                    <RadarImage
                      src={sourceImage}
                      alt={label(source.metadata)}
                    />
                  </span>
                  <strong>{label(source.metadata)}</strong>
                  <small>Selected garment</small>
                </article>
                {radar.candidates.map((candidate, index) => (
                  <button
                    type="button"
                    key={candidate.garment.garment_id}
                    className={`bo1-aya-radar-node relation-${candidate.relation}${
                      activeId === candidate.garment.garment_id
                        ? " is-active"
                        : ""
                    }`}
                    style={{
                      left: `${positions[index].x}%`,
                      top: `${positions[index].y}%`,
                    }}
                    aria-pressed={activeId === candidate.garment.garment_id}
                    aria-label={`${label(candidate.garment)} ; ${relationLabel(candidate.relation)}`}
                    onClick={() => setActiveId(candidate.garment.garment_id)}
                  >
                    <span className="bo1-aya-radar-node-image">
                      <RadarImage
                        src={imageUrl(
                          `/api/bo1-aya/garments/${encodeURIComponent(candidate.garment.garment_id)}/image`,
                        )}
                        alt=""
                      />
                    </span>
                    <strong>{label(candidate.garment)}</strong>
                    <small>
                      {relationLabel(candidate.relation)}
                    </small>
                  </button>
                ))}
              </div>
              {selectedCandidate && (
                <aside
                  className="bo1-aya-radar-inspector"
                  aria-label="Selected neighbor details"
                >
                  <div className="bo1-aya-radar-inspector-image">
                    <RadarImage
                      src={imageUrl(
                        `/api/bo1-aya/garments/${encodeURIComponent(selectedCandidate.garment.garment_id)}/image`,
                      )}
                      alt={label(selectedCandidate.garment)}
                    />
                  </div>
                  <div className="bo1-aya-radar-inspector-copy">
                    <span className="bo1-aya-gallery-kicker">
                      {relationLabel(selectedCandidate.relation)}
                    </span>
                    <h3>{label(selectedCandidate.garment)}</h3>
                    <details className="bo1-ux-advanced"><summary>Why these items look alike</summary><p>
                      Visual match score:{" "}
                      <strong>
                        {selectedCandidate.visual_similarity.toFixed(3)}
                      </strong>
                    </p></details>
                    <dl>
                      {([
                        "category",
                        "color",
                        "style",
                        "pattern",
                        "sleeve_length",
                        "closure",
                      ] as const)
                        .filter(
                          (field) =>
                            selectedCandidate.compared_attributes[field],
                        )
                        .map((field) => {
                          const comparison =
                            selectedCandidate.compared_attributes[field]
                          return (
                            <div key={field}>
                              <dt>{field.replace(/_/g, " ")}</dt>
                              <dd
                                className={
                                  comparison.matches
                                    ? "is-match"
                                    : "is-conflict"
                                }
                              >
                                {comparison.incoming_value} →{" "}
                                {comparison.candidate_value} ·{" "}
                                {comparison.matches ? "match" : "differs"}
                                {comparison.reliable
                                  ? " · confirmed details"
                                  : " · unconfirmed"}
                              </dd>
                            </div>
                          )
                        })}
                    </dl>
                    <ul>
                      {selectedCandidate.reasons.map((reason, index) => (
                        <li key={`${index}-${reason}`}>{customerText(reason, "Please review this possible match before confirming.")}</li>
                      ))}
                    </ul>
                    <p className="bo1-aya-radar-caveat">
                      This is an advisory visual relationship; it does not
                      confirm identity or trigger a wardrobe change.
                    </p>
                  </div>
                </aside>
              )}
              <details className="bo1-aya-radar-footnote"><summary>About this comparison</summary><p>
                {customerText(radar.interpretation, "Suggested matches are not confirmed duplicates.")} {customerText(radar.score_note, "Visual match scores indicate resemblance, not certainty.")}
              </p></details>
            </>
          )}
        </>
      )}
    </section>
  )
}
