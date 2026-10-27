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
}
type LoadState = {
  kind: "loading" | "unavailable" | "error"
  message?: string
} | { kind: "ready"; garment: BO1AyaGarment }
const indexingLabels = {
  pending: "En attente",
  indexed: "Indexé",
  failed: "Échec",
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
          'button:not([disabled]), a[href], [tabindex]:not([tabindex="-1"])',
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
                message: "La réponse du vêtement est incohérente.",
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
                  "Cette fiche n’est plus disponible dans votre dressing.",
              }
            : {
                kind: "error",
                message:
                  failure instanceof BO1AyaApiError && failure.status === 0
                    ? "Connexion à l’API BO1 impossible. Réessayez lorsque le service est disponible."
                    : "Impossible de charger cette fiche. Réessayez.",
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
    fields.find((field) => field.key === "category")?.value ?? "Vêtement"
  const color = fields.find((field) => field.key === "color")?.value
  const name =
    color && color !== "Inconnu" && color !== "Sans objet"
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
          aria-label="Fermer le passeport"
        >
          <X aria-hidden="true" />
        </button>
        <header className="bo1-aya-passport-header">
          <span>VOTRE PIÈCE, EN DÉTAIL</span>
          <h2 id={titleId}>{garment ? name : "Votre pièce"}</h2>
        </header>
        {state.kind === "loading" && (
          <p className="bo1-aya-passport-state" role="status">
            Chargement de la fiche…
          </p>
        )}
        {(state.kind === "unavailable" || state.kind === "error") && (
          <div className="bo1-aya-passport-state" role="alert">
            <p>{state.message}</p>
            <div className="bo1-aya-passport-actions">
              {state.kind === "error" && (
                <button
                  type="button"
                  onClick={() => setAttempt((value) => value + 1)}
                >
                  Réessayer
                </button>
              )}
              <button type="button" onClick={onClose}>
                Retour au dressing
              </button>
            </div>
          </div>
        )}
        {garment && (
          <div className="bo1-aya-passport-content">
            <section
              className="bo1-aya-passport-identity"
              aria-label="Identité du vêtement"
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
                    <span>Photographie indisponible</span>
                  </div>
                )}
              </div>
              <div className="bo1-aya-passport-identity-copy">
                <span className="bo1-aya-passport-kicker">
                  Pièce du dressing
                </span>
                <h3>{name}</h3>
                <p>Les informations de votre dressing, réunies au même endroit.</p>
                {fashionReview && bo1AyaFashionReviewValid(fashionReview) && fashionReview.garment_id === activeId && fashionReview.status === "consumed" ?
                  <p>Collection confirmée : {bo1AyaRoomLabel(fashionReview.final_corner!)}</p> :
                  <p>{fashionReview === null ? "Aucun classement Fashion confirmé." : "Classement Fashion non vérifié dans cette vue."}</p>}
                <details className="bo1-aya-passport-index"><summary>État de la recherche visuelle</summary>
                  <span>Indexation déclarée dans SQLite</span>
                  <strong>{indexingLabels[garment.indexing_status]}</strong>
                  <small>
                    Ce statut ne vérifie pas la présence actuelle du vecteur
                    dans Qdrant.
                  </small>
                </details>
              </div>
            </section>
            <section
              className="bo1-aya-passport-section"
              aria-labelledby={`${titleId}-attributes`}
            >
              <div className="bo1-aya-passport-section-head">
                <span>01 / Identité</span>
                <h3 id={`${titleId}-attributes`}>Attributs enregistrés</h3>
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
                      <small>À renseigner</small>
                    ) : field.provenance === "confirmed" ? (
                      <small>Validé lors de l’enregistrement</small>
                    ) : field.provenance === "predicted" ? (
                      <small>Prédiction à vérifier</small>
                    ) : (
                      <small>Provenance non renseignée</small>
                    )}
                  </div>
                ))}
              </dl>
            </section>
            <details className="bo1-ux-advanced"><summary>Dates et passeport numérique</summary><section
              className="bo1-aya-passport-section"
              aria-labelledby={`${titleId}-lifecycle`}
            >
              <div className="bo1-aya-passport-section-head">
                <span>02 / Repères</span>
                <h3 id={`${titleId}-lifecycle`}>Dates disponibles</h3>
              </div>
              <dl className="bo1-aya-passport-dates">
                <div>
                  <dt>Ajout</dt>
                  <dd>{added ?? "Date non disponible"}</dd>
                </div>
                <div>
                  <dt>Dernière modification enregistrée</dt>
                  <dd>{updated ?? "Date non disponible"}</dd>
                </div>
              </dl>
              <p>
                Le détail des changements précédents n’est pas enregistré dans
                ce passeport.
              </p>
            </section>
            </details>
            {activeId && (
              <details className="bo1-ux-advanced"><summary>Articles similaires à cette pièce</summary>
              <BO1AyaPassportVisualFingerprint
                garmentId={activeId}
                indexingStatus={garment.indexing_status}
                onOpenPassport={onOpenPassport}
                titleId={titleId}
              />
              </details>
            )}
            <div className="bo1-aya-passport-actions">
              {onArrange && <button type="button" onClick={() => onArrange(garment)}>Ranger dans une collection</button>}
              {onTryOn && garment.image_url && <button type="button" onClick={() => onTryOn(garment)}>Essayer cette pièce</button>}
              {onDelete && <button type="button" onClick={() => onDelete(garment)}>Retirer du dressing</button>}
              <button
                type="button"
                onClick={() => onOpenExistingActions(garment)}
              >
                Autres actions et recherche similaire
              </button>
              {onAskAya && (
                <button
                  id="bo1-aya-passport-ask-aya-btn"
                  type="button"
                  className="bo1-aya-passport-ask-aya"
                  onClick={() => onAskAya(garment)}
                >
                  <Sparkles size={16} aria-hidden="true" />
                  Demander à Aya
                </button>
              )}
              <button type="button" onClick={onClose}>
                Fermer le passeport
              </button>
            </div>
          </div>
        )}
      </div>
    </div>
  )
}
