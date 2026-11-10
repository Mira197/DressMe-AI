import { customerText } from "../../services/bo1_aya_englishCopy"
import { useEffect, useId, useRef, useState } from "react"
import { Shirt, Sparkles, X } from "lucide-react"
import {
  BO1AyaApiError,
  bo1AyaWardrobeApi,
} from "../../services/bo1_aya_wardrobeApi"
import type { BO1AyaGarment, BO1AyaFashionReview } from "../../types/bo1_aya_types"
import { bo1AyaFashionReviewValid } from "./bo1_aya_fashionUniversePolicy"
import { bo1AyaRoomLabel } from "./bo1_aya_fashionRoomsPolicy"
import {
  bo1AyaPassportAcceptDetail,
  bo1AyaPassportDate,
  bo1AyaPassportFields,
  bo1AyaPassportImagePath,
} from "./bo1_aya_passportPolicy"
import BO1AyaPassportVisualFingerprint from "./bo1_aya_PassportVisualFingerprint"
import BO1AyaSeasonEditor from "./bo1_aya_SeasonEditor"
import "./bo1_aya_DigitalGarmentPassport.css"

type Props = {
  garmentId: string
  fashionReview?: BO1AyaFashionReview | null
  onClose: () => void
  onOpenExistingActions: (garment: BO1AyaGarment) => void
  onOpenPassport?: (garmentId: string) => void
  /** Called when the user clicks « Demander à Aya »; receives the loaded garment. */
  onAskAya?: (garment: BO1AyaGarment) => void
  onArrange?: (garment: BO1AyaGarment) => void
  onTryOn?: (garment: BO1AyaGarment) => void
  onDelete?: (garment: BO1AyaGarment) => void
  onUpdated?: () => void
}
type LoadState = {
  kind: "loading" | "unavailable" | "error"
  message?: string
} | { kind: "ready"; garment: BO1AyaGarment }
const indexingLabels = {
  pending: "Pending",
  indexed: "Ready for search",
  failed: "Unavailable",
} as const

export default function BO1AyaDigitalGarmentPassport({
  garmentId,
  fashionReview,
  onClose,
  onOpenExistingActions,
  onOpenPassport,
  onAskAya,
  onArrange,
  onTryOn,
  onDelete,
  onUpdated,
}: Props) {
  const [state, setState] = useState<LoadState>({ kind: "loading" })
  const [attempt, setAttempt] = useState(0)
  const [photoMissing, setPhotoMissing] = useState(false)
  const titleId = useId()
  const panel = useRef<HTMLDivElement>(null)
  const closeButton = useRef<HTMLButtonElement>(null)
  const onCloseRef = useRef(onClose)
  onCloseRef.current = onClose

  useEffect(() => {
    const previousFocus =
      document.activeElement instanceof HTMLElement
        ? document.activeElement
        : null
    closeButton.current?.focus()
    const onKeyDown = (event: KeyboardEvent) => {
      if (event.key === "Escape") {
        event.preventDefault()
        onCloseRef.current()
        return
      }
      if (event.key !== "Tab" || !panel.current) return
      const focusable = [
        ...panel.current.querySelectorAll<HTMLElement>(
          'button:not([disabled]), select:not([disabled]), a[href], [tabindex]:not([tabindex="-1"])',
        ),
      ]
      if (!focusable.length) return
      const first = focusable[0],
        last = focusable[focusable.length - 1]
      if (event.shiftKey && document.activeElement === first) {
        event.preventDefault()
        last.focus()
      } else if (!event.shiftKey && document.activeElement === last) {
        event.preventDefault()
        first.focus()
      }
    }
    document.addEventListener("keydown", onKeyDown)
    return () => {
      document.removeEventListener("keydown", onKeyDown)
      previousFocus?.focus()
    }
  }, [])

  useEffect(() => {
    const controller = new AbortController()
    setState({ kind: "loading" })
    setPhotoMissing(false)
    void bo1AyaWardrobeApi.getGarment(garmentId, controller.signal)
      .then((garment) => {
        if (controller.signal.aborted) return
        setState(
          bo1AyaPassportAcceptDetail(garmentId, garment)
            ? { kind: "ready", garment }
            : {
                kind: "error",
                message: "We could not verify this item's details.",
              },
        )
      })
      .catch((failure: unknown) => {
        if (controller.signal.aborted) return
        setState(
          failure instanceof BO1AyaApiError && failure.status === 404
            ? {
                kind: "unavailable",
                message:
                  "This item is no longer available in your wardrobe.",
              }
            : {
                kind: "error",
                message:
                  failure instanceof BO1AyaApiError && failure.status === 0
                    ? "We could not connect. Please try again when the service is available."
                    : "We could not load this item. Please try again.",
              },
        )
      })
    return () => controller.abort()
  }, [garmentId, attempt])

  const garment = state.kind === "ready" ? state.garment : null
  // activeId: ID validé par le backend — évite d'interpoler garmentId brut dans le JSX
  const activeId = garment?.metadata.garment_id ?? null
  const fields = garment ? bo1AyaPassportFields(garment) : []
  const category =
    fields.find((field) => field.key === "category")?.value ?? "Item "
  const color = fields.find((field) => field.key === "color")?.value
  const name =
    color && color !== "Unknown" && color !== "Not applicable"
      ? `${category} · ${color}`
      : category
  const imagePath = activeId
    ? bo1AyaPassportImagePath(activeId, garment!.image_url)
    : null
  const added = bo1AyaPassportDate(garment?.metadata.created_at)
  const updated = bo1AyaPassportDate(garment?.updated_at)

  return (
    <div
      className="bo1-aya-passport-backdrop"
      onMouseDown={(event) => {
        if (event.target === event.currentTarget) onClose()
      }}
    >
      <div
        ref={panel}
        className="bo1-aya-passport"
        role="dialog" aria-modal="true"
        aria-labelledby={titleId}
      >
        <button
          ref={closeButton}
          type="button"
          className="bo1-aya-passport-close"
          onClick={onClose}
          aria-label="Close item details"
        >
          <X aria-hidden="true" />
        </button>
        <header className="bo1-aya-passport-header">
          <span>A CLOSER LOOK</span>
          <h2 id={titleId}>{garment ? name : "Your item"}</h2>
        </header>
        {state.kind === "loading" && (
          <p className="bo1-aya-passport-state" role="status">
            Loading item details…
          </p>
        )}
        {(state.kind === "unavailable" || state.kind === "error") && (
          <div className="bo1-aya-passport-state" role="alert">
            <p>{customerText(state.message)}</p>
            <div className="bo1-aya-passport-actions">
              {state.kind === "error" && (
                <button
                  type="button"
                  onClick={() => setAttempt((value) => value + 1)}
                >
                  Try Again
                </button>
              )}
              <button type="button" onClick={onClose}>
                Back to My Wardrobe
              </button>
            </div>
          </div>
        )}
        {garment && (
          <div className="bo1-aya-passport-content">
            <section
              className="bo1-aya-passport-identity"
              aria-label="Item details"
            >
              <div className="bo1-aya-passport-photo">
                {imagePath && !photoMissing ? (
                  <img
                    src={bo1AyaWardrobeApi.imageUrl(imagePath)}
                    alt={name}
                    onError={() => setPhotoMissing(true)}
                  />
                ) : (
                  <div className="bo1-aya-passport-photo-fallback">
                    <Shirt aria-hidden="true" />
                    <span>Photo unavailable</span>
                  </div>
                )}
              </div>
              <div className="bo1-aya-passport-identity-copy">
                <span className="bo1-aya-passport-kicker">
                  Wardrobe item
                </span>
                <h3>{name}</h3>
                <p>Everything about your item, in one place.</p>
                {fashionReview && bo1AyaFashionReviewValid(fashionReview) && fashionReview.garment_id === activeId && fashionReview.status === "consumed" ?
                  <p>Confirmed collection: {bo1AyaRoomLabel(fashionReview.final_corner!)}</p> :
                  <p>{fashionReview === null ? "No collection has been confirmed yet." : "This item's collection has not been verified."}</p>}
                <details className="bo1-aya-passport-index"><summary>Visual search availability</summary>
                  <span>Recorded search status</span>
                  <strong>{indexingLabels[garment.indexing_status]}</strong>
                  <small>
                    This status may not reflect the item's current search availability.
                  </small>
                </details>
              </div>
            </section>
            <section
              className="bo1-aya-passport-section"
              aria-labelledby={`${titleId}-attributes`}
            >
              <div className="bo1-aya-passport-section-head">
                <span>01 / Your Item</span>
                <h3 id={`${titleId}-attributes`}>Saved attributes</h3>
              </div>
              <dl className="bo1-aya-passport-grid">
                {fields.map((field) => (
                  <div
                    key={field.key}
                    className={`bo1-aya-passport-field is-${field.state}`}
                  >
                    <dt>{field.label}</dt>
                    <dd>{field.value}</dd>
                    {field.state === "unknown" ? (
                      <small>Not provided</small>
                    ) : field.provenance === "confirmed" ? (
                      <small>Confirmed by you</small>
                    ) : field.provenance === "predicted" ? (
                      <small>Suggested — please review</small>
                    ) : (
                      <small>Source not recorded</small>
                    )}
                  </div>
                ))}
              </dl>
              <BO1AyaSeasonEditor key={garment.updated_at} garment={garment} onSaved={item => { setState({kind: "ready", garment: item}); onUpdated?.() }} />
            </section>
            <details className="bo1-ux-advanced"><summary>Dates and item history</summary><section
              className="bo1-aya-passport-section"
              aria-labelledby={`${titleId}-lifecycle`}
            >
              <div className="bo1-aya-passport-section-head">
                <span>02 / At a Glance</span>
                <h3 id={`${titleId}-lifecycle`}>Item Dates</h3>
              </div>
              <dl className="bo1-aya-passport-dates">
                <div>
                  <dt>Added</dt>
                  <dd>{added ?? "Date unavailable"}</dd>
                </div>
                <div>
                  <dt>Last updated</dt>
                  <dd>{updated ?? "Date unavailable"}</dd>
                </div>
              </dl>
              <p>
                Earlier changes are not recorded in this item history.
              </p>
            </section>
            </details>
            {activeId && (
              <details className="bo1-ux-advanced"><summary>Similar items</summary>
              <BO1AyaPassportVisualFingerprint
                garmentId={activeId}
                indexingStatus={garment.indexing_status}
                onOpenPassport={onOpenPassport}
                titleId={titleId}
              />
              </details>
            )}
            <div className="bo1-aya-passport-actions">
              {onArrange && <button type="button" onClick={() => onArrange(garment)}>Choose a Collection</button>}
              {onTryOn && garment.image_url && <button type="button" onClick={() => onTryOn(garment)}>Try This On</button>}
              {onDelete && <button type="button" onClick={() => onDelete(garment)}>Remove from Wardrobe</button>}
              <button
                type="button"
                onClick={() => onOpenExistingActions(garment)}
              >
                More Actions & Similar Items
              </button>
              {onAskAya && (
                <button
                  id="bo1-aya-passport-ask-aya-btn"
                  type="button"
                  className="bo1-aya-passport-ask-aya"
                  onClick={() => onAskAya(garment)}
                >
                  <Sparkles size={16} aria-hidden="true" />
                  Ask My Stylist ✨
                </button>
              )}
              <button type="button" onClick={onClose}>
                Close Details
              </button>
            </div>
          </div>
        )}
      </div>
    </div>
  )
}
