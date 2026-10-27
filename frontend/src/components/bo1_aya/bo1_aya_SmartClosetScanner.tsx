import { useEffect, useRef, useState, type ComponentType } from "react"
import {
  AlertTriangle,
  Check,
  ImagePlus,
  LoaderCircle,
  RotateCcw,
  ScanLine,
  Trash2,
  X,
} from "lucide-react"
import {
  BO1AyaApiError,
  bo1AyaWardrobeApi,
} from "../../services/bo1_aya_wardrobeApi"
import type {
  BO1AyaAnalysis,
  BO1AyaDuplicateCandidate,
  BO1AyaReviewedAttributes,
  BO1AyaGarment,
} from "../../types/bo1_aya_types"
import type { BO1AyaButtonProps } from "./bo1_aya_WardrobeCard"
import {
  BO1_ATTRIBUTE_CHOICES,
  bo1AyaAttributeTop1,
  bo1AyaGetUncertaintyMap,
  bo1AyaInitialAttributes,
  bo1AyaIsClosureApplicable,
  bo1AyaIsSleeveApplicable,
} from "./bo1_aya_suggestionPolicy"
import {
  BO1_AYA_SCANNER_CONCURRENCY,
  bo1AyaRelationLabel,
  bo1AyaRunLimited,
  bo1AyaScannerCanConfirm,
  bo1AyaScannerCanSelect,
  bo1AyaScannerReviewAttributes,
  bo1AyaScannerRequestIsCurrent,
  bo1AyaValidateScannerFile,
} from "./bo1_aya_scannerPolicy"
import "./bo1_aya_SmartClosetScanner.css"
import {
  bo1AyaScannerCategories as categories,
  bo1AyaScannerAttributeLabels as labels,
  bo1AyaScannerValueLabel,
  bo1AyaScannerReviewSummary,
  bo1AyaScannerValidateSuggestions,
  bo1AyaScannerAnalysisProgress,
} from "./bo1_aya_scannerReview"
import { bo1AyaFingerprintTranslateReason } from "./bo1_aya_passportVisualFingerprintPolicy"

type Status = "queued" | "analyzing" | "ready" | "analysis_error" | "adding" | "added" | "add_error" | "expired" | "ignored"
type AttributeKey = keyof BO1AyaReviewedAttributes
type Entry = {
  key: string
  file: File
  previewUrl: string | null
  status: Status
  selected: boolean
  analysis?: BO1AyaAnalysis
  attributes: BO1AyaReviewedAttributes
  confirmed: Set<AttributeKey>
  error?: string
}

type Props = {
  onSaved?: (item: BO1AyaGarment) => void
  extraOptions?: import("react").ReactNode
  onClose: () => void
  onAdded: () => Promise<void>
  imageUrl: (path: string) => string
  Button: ComponentType<BO1AyaButtonProps>
}

const attributeKeys: AttributeKey[] = [
  "category",
  "color",
  "style",
  "season",
  "pattern",
  "sleeve_length",
  "closure",
]
const reviewLabels = {
  pending: "À vérifier", confirmed: "Confirmé", corrected: "Corrigé et confirmé",
  unknown: "Inconnu", predicted: "Proposé par l’IA", not_applicable: "Sans objet",
}

function initialEntry(file: File, error?: string): Entry {
  return {
    key: crypto.randomUUID(),
    file,
    previewUrl: error ? null : URL.createObjectURL(file),
    status: error ? "analysis_error" : "queued",
    selected: false,
    attributes: {
      category: "",
      color: null,
      style: null,
      season: null,
      pattern: null,
      sleeve_length: null,
      closure: null,
    },
    confirmed: new Set(),
    error,
  }
}

export default function BO1AyaSmartClosetScanner({
  onClose,
  onAdded,
  imageUrl,
  Button,
  onSaved,
  extraOptions,
}: Props) {
  const [entries, setEntries] = useState<Entry[]>([])
  const entriesRef = useRef(entries)
  entriesRef.current = entries
  const [busy, setBusy] = useState(false)
  const [addingBatch, setAddingBatch] = useState(false)
  const [removedCount, setRemovedCount] = useState(0)
  const dialogRef = useRef<HTMLElement>(null)
  const onCloseRef = useRef(onClose)
  onCloseRef.current = onClose
  const [now, setNow] = useState(Date.now())
  const activeRef = useRef(true)
  const runRef = useRef(0)
  const tokenRef = useRef(new Map<string, number>())
  const controllersRef = useRef(new Map<string, AbortController>())
  const addLockRef = useRef(false)

  useEffect(() => {
    activeRef.current = true
    const previousFocus =
      document.activeElement instanceof HTMLElement
        ? document.activeElement
        : null
    dialogRef.current
      ?.querySelector<HTMLElement>("button, input, select")
      ?.focus()
    const timer = window.setInterval(() => setNow(Date.now()), 5_000)
    function handleKeydown(event: KeyboardEvent) {
      if (event.key === "Escape" && !addLockRef.current) onCloseRef.current()
      if (event.key !== "Tab" || !dialogRef.current) return
      const focusable = [
        ...dialogRef.current.querySelectorAll<HTMLElement>(
          'button:not(:disabled), input:not(:disabled), select:not(:disabled), [tabindex]:not([tabindex="-1"])',
        ),
      ]
      if (!focusable.length) return
      const first = focusable[0]
      const last = focusable[focusable.length - 1]
      if (event.shiftKey && document.activeElement === first) {
        event.preventDefault()
        last.focus()
      } else if (!event.shiftKey && document.activeElement === last) {
        event.preventDefault()
        first.focus()
      }
    }
    document.addEventListener("keydown", handleKeydown)
    return () => {
      activeRef.current = false
      runRef.current += 1
      controllersRef.current.forEach((controller) => controller.abort())
      controllersRef.current.clear()
      window.clearInterval(timer)
      document.removeEventListener("keydown", handleKeydown)
      entriesRef.current.forEach((entry) => {
        if (entry.previewUrl) URL.revokeObjectURL(entry.previewUrl)
      })
      previousFocus?.focus()
    }
  }, [])

  function updateEntry(key: string, update: (entry: Entry) => Entry) {
    setEntries((current) =>
      current.map((entry) => (entry.key === key ? update(entry) : entry)),
    )
  }

  async function analyzeBatch(targets: Entry[]) {
    if (!targets.length || !activeRef.current) return
    const run = ++runRef.current
    const tokens = new Map<string, number>()
    for (const entry of targets) {
      const token = (tokenRef.current.get(entry.key) ?? 0) + 1
      tokenRef.current.set(entry.key, token)
      tokens.set(entry.key, token)
      controllersRef.current.get(entry.key)?.abort()
      updateEntry(entry.key, (current) => ({
        ...current,
        status: "queued",
        error: undefined,
        selected: false,
        confirmed: new Set(),
        analysis: undefined,
      }))
    }
    setBusy(true)
    await bo1AyaRunLimited(
      targets.map((entry) => async () => {
        const token = tokens.get(entry.key)!
        if (
          !bo1AyaScannerRequestIsCurrent(
            activeRef.current,
            run,
            runRef.current,
          ) ||
          tokenRef.current.get(entry.key) !== token
        )
          return
        const controller = new AbortController()
        controllersRef.current.set(entry.key, controller)
        updateEntry(entry.key, (current) => ({
          ...current,
          status: "analyzing",
        }))
        try {
          const analysis = await bo1AyaWardrobeApi.analyzeImage(
            entry.file,
            controller.signal,
          )
          if (
            !bo1AyaScannerRequestIsCurrent(
              activeRef.current,
              run,
              runRef.current,
            ) ||
            tokenRef.current.get(entry.key) !== token
          )
            return
          const attributes = bo1AyaInitialAttributes(analysis)
          const confirmed = new Set<AttributeKey>()
          updateEntry(entry.key, (current) => ({
            ...current,
            status: "ready",
            analysis,
            attributes,
            confirmed,
            error: undefined,
          }))
        } catch (failure) {
          if (
            !bo1AyaScannerRequestIsCurrent(
              activeRef.current,
              token,
              tokenRef.current.get(entry.key) ?? -1,
            ) ||
            controller.signal.aborted
          )
            return
          updateEntry(entry.key, (current) => ({
            ...current,
            status: "analysis_error",
            error:
              failure instanceof BO1AyaApiError
                ? `Analyse impossible (HTTP ${failure.status}). Réessayez ou vérifiez le serveur BO1.`
                : "Analyse impossible. Vérifiez la connexion au serveur BO1.",
          }))
        } finally {
          if (controllersRef.current.get(entry.key) === controller)
            controllersRef.current.delete(entry.key)
        }
      }),
      BO1_AYA_SCANNER_CONCURRENCY,
    )
    if (activeRef.current && run === runRef.current) setBusy(false)
  }

  function selectFiles(files: FileList | null) {
    if (!files || busy) return
    const newEntries = Array.from(files).map((file) =>
      initialEntry(file, bo1AyaValidateScannerFile(file) ?? undefined),
    )
    setEntries((current) => [...current, ...newEntries])
    void analyzeBatch(newEntries.filter((entry) => entry.status === "queued"))
  }

  function removeEntry(entry: Entry) {
    controllersRef.current.get(entry.key)?.abort()
    controllersRef.current.delete(entry.key)
    tokenRef.current.set(entry.key, (tokenRef.current.get(entry.key) ?? 0) + 1)
    if (entry.previewUrl) URL.revokeObjectURL(entry.previewUrl)
    setEntries((current) => current.filter((item) => item.key !== entry.key))
    if (entry.status !== "added") setRemovedCount((count) => count + 1)
  }

  function retryAnalysis(entry: Entry) {
    if (busy || entry.status === "added" || entry.status === "ignored") return
    void analyzeBatch([entry])
  }

  function editAttribute(
    entry: Entry,
    key: AttributeKey,
    value: string | null,
  ) {
    if (busy || entry.status !== "ready" || isExpired(entry)) return
    const next = { ...entry.attributes, [key]: value }
    if (key === "category") {
      if (!bo1AyaIsSleeveApplicable(value))
        next.sleeve_length = "not_applicable"
      else if (next.sleeve_length === "not_applicable" && entry.analysis)
        next.sleeve_length = bo1AyaAttributeTop1(
          entry.analysis,
          "sleeve_length",
          value ?? "",
        )
      if (!bo1AyaIsClosureApplicable(value)) next.closure = "not_applicable"
      else if (next.closure === "not_applicable" && entry.analysis)
        next.closure = bo1AyaAttributeTop1(
          entry.analysis,
          "closure",
          value ?? "",
        )
    }
    updateEntry(entry.key, (current) => ({
      ...current,
      ...bo1AyaScannerReviewAttributes(current.attributes, next, current.confirmed, key),
    }))
  }

  async function confirmSelected() {
    if (addLockRef.current) return
    const selected = entries.filter((entry) => entry.selected && entry.analysis)
    if (!selected.length) return
    addLockRef.current = true
    setAddingBatch(true)
    setBusy(true)
    let refresh = false
    try {
      for (const entry of selected) {
        if (!activeRef.current) break
        const uncertainty = bo1AyaGetUncertaintyMap(
          entry.analysis!,
          entry.attributes,
        )
        const unconfirmed = attributeKeys.filter(
          (key) => uncertainty[key].isUncertain && !entry.confirmed.has(key),
        )
        const expired = Boolean(
          entry.analysis?.expires_at &&
            Date.parse(entry.analysis.expires_at) <= Date.now(),
        )
        if (expired) {
          updateEntry(entry.key, (current) => ({
            ...current,
            status: "expired",
            error: "Analyse expirée. Relancez l’analyse avant de confirmer.",
          }))
          continue
        }
        if (
          !bo1AyaScannerCanConfirm(
            entry.status,
            entry.selected,
            entry.attributes.category,
            unconfirmed,
            false,
          )
        )
          continue
        updateEntry(entry.key, (current) => ({
          ...current,
          status: "adding",
          error: undefined,
        }))
        try {
          refresh = true
          const saved = await bo1AyaWardrobeApi.confirmAdd(
            entry.analysis!.analysis_id,
            {
              category: entry.attributes.category.trim(),
              color: entry.attributes.color?.trim() || null,
              style: entry.attributes.style?.trim() || null,
              season: entry.attributes.season || null,
              pattern: entry.attributes.pattern,
              sleeve_length: entry.attributes.sleeve_length,
              closure: entry.attributes.closure,
            },
          )
          if (!activeRef.current) continue
          onSaved?.(saved)
          if (saved.indexing_status === "indexed") {
            updateEntry(entry.key, (current) => ({
              ...current,
              status: "added",
              selected: false,
              error: undefined,
            }))
          } else {
            updateEntry(entry.key, (current) => ({
              ...current,
              status: "add_error",
              error: `Métadonnées enregistrées, indexation Qdrant ${saved.indexing_status}. Vous pouvez retenter : la route est idempotente.`,
            }))
          }
        } catch (failure) {
          if (!activeRef.current) break
          const message = failure instanceof BO1AyaApiError
            ? `Ajout impossible (HTTP ${failure.status}).`
            : "Ajout impossible. Vérifiez la connexion au serveur BO1."
          if (
            failure instanceof BO1AyaApiError &&
            (failure.status === 410 || failure.status === 404)
          ) {
            updateEntry(entry.key, (current) => ({
              ...current,
              status: "expired",
              error:
                "Analyse expirée ou déjà consommée. Relancez l’analyse avant de confirmer.",
            }))
          } else {
            updateEntry(entry.key, (current) => ({
              ...current,
              status: "add_error",
              error: `${message} Résultat à vérifier dans le dressing avant une nouvelle tentative.`,
            }))
          }
        }
      }
    } finally {
      if (refresh) await onAdded()
      addLockRef.current = false
      if (activeRef.current) {
        setAddingBatch(false)
        setBusy(false)
      }
    }
  }

  function isExpired(entry: Entry) {
    return Boolean(
      entry.analysis?.expires_at &&
        Date.parse(entry.analysis.expires_at) <= Math.max(now, Date.now()),
    )
  }

  function validateSuggestions(entry: Entry) {
    if (busy || !entry.analysis || isExpired(entry)) return
    updateEntry(entry.key, (current) => {
      if (current.analysis?.analysis_id !== entry.analysis?.analysis_id) return current
      return { ...current, ...bo1AyaScannerValidateSuggestions(
        current.analysis!, current.attributes, current.confirmed, current.status, Date.now(),
      ) }
    })
  }

  function uncertainFields(entry: Entry) {
    if (!entry.analysis) return []
    const map = bo1AyaGetUncertaintyMap(entry.analysis, entry.attributes)
    return attributeKeys.filter(
      (key) => map[key].isUncertain && !entry.confirmed.has(key),
    )
  }

  const selectedCount = entries.filter(
    (entry) =>
      entry.selected &&
      entry.analysis &&
      bo1AyaScannerCanConfirm(
        entry.status,
        true,
        entry.attributes.category,
        uncertainFields(entry),
        isExpired(entry),
      ),
  ).length
  const addedCount = entries.filter((entry) => entry.status === "added").length
  const ignoredCount =
    removedCount + entries.filter((entry) => entry.status === "ignored").length
  const errorCount = entries.filter((entry) =>
    ["analysis_error", "add_error", "expired"].includes(entry.status) || (entry.status === "ready" && isExpired(entry)),
  ).length
  const progress = bo1AyaScannerAnalysisProgress(entries.map(entry => entry.status))

  function renderAttribute(entry: Entry, key: AttributeKey) {
    const state = bo1AyaScannerReviewSummary(entry.analysis!, entry.attributes, entry.confirmed).fields[key]
    const value = entry.attributes[key]
    const map = entry.analysis
      ? bo1AyaGetUncertaintyMap(entry.analysis, entry.attributes)
      : null
    const uncertain = Boolean(
      map?.[key].isUncertain && !entry.confirmed.has(key),
    )
    const applicable =
      key === "sleeve_length"
        ? bo1AyaIsSleeveApplicable(entry.attributes.category)
        : key === "closure"
          ? bo1AyaIsClosureApplicable(entry.attributes.category)
          : true
    const disabled =
      busy ||
      entry.status === "added" ||
      entry.status === "ignored" ||
      isExpired(entry) ||
      !applicable
    const reviewControl = state === "pending" ? (
      <button
        type="button"
        className="bo1-aya-scanner-validate"
        disabled={disabled || entry.status !== "ready" || isExpired(entry)}
        aria-label={`Valider ${labels[key]} pour ${entry.file.name}`}
        onClick={() => {
          if (busy || Date.parse(entry.analysis?.expires_at ?? "") <= Date.now()) return
          updateEntry(entry.key, (current) => ({
          ...current,
          ...bo1AyaScannerReviewAttributes(
            current.attributes, current.attributes, current.confirmed, key,
          ),
        }))}}
      >
        Valider cette valeur
      </button>
    ) : null
    const stateBadge = <small className={`bo1-aya-scanner-field-state is-${state}`} role="status">{reviewLabels[state]}</small>
    if (key === "category")
      return (
        <div className="bo1-aya-scanner-field" key={key}>
          <label htmlFor={`${entry.key}-${key}`}>{labels[key]}</label>
          {stateBadge}
          {uncertain && (
            <small className="bo1-aya-scanner-warning" role="status">
              Ambiguë — vérification requise
            </small>
          )}
          <input
            id={`${entry.key}-${key}`}
            list={`${entry.key}-category-options`}
            maxLength={80}
            placeholder="Choisir ou écrire une catégorie"
            value={entry.attributes.category}
            disabled={disabled}
            onChange={(event) => editAttribute(entry, key, event.target.value)}
            aria-label={`Catégorie pour ${entry.file.name}`}
          />
          <datalist id={`${entry.key}-category-options`}>
            {categories.map((category) => (
              <option key={category} value={category}>
                {bo1AyaScannerValueLabel(category)}
              </option>
            ))}
          </datalist>
          {reviewControl}
        </div>
      )
    const options: readonly string[] =
      key === "color"
        ? BO1_ATTRIBUTE_CHOICES.color
        : key === "style"
          ? BO1_ATTRIBUTE_CHOICES.style
          : key === "season"
            ? BO1_ATTRIBUTE_CHOICES.season
            : key === "pattern"
              ? BO1_ATTRIBUTE_CHOICES.pattern
              : key === "sleeve_length"
                ? applicable
                  ? BO1_ATTRIBUTE_CHOICES.sleeve_length
                  : ["not_applicable"]
                : applicable
                  ? BO1_ATTRIBUTE_CHOICES.closure
                  : ["not_applicable"]
    return (
      <div className="bo1-aya-scanner-field" key={key}>
        <label htmlFor={`${entry.key}-${key}`}>{labels[key]}</label>
        {stateBadge}
        {uncertain && (
          <small className="bo1-aya-scanner-warning" role="status">
            Suggestion incertaine — validez ou corrigez
          </small>
        )}
        <select
          id={`${entry.key}-${key}`}
          value={value ?? ""}
          disabled={disabled}
          onChange={(event) =>
            editAttribute(entry, key, event.target.value || null)
          }
          aria-label={`${labels[key]} pour ${entry.file.name}`}
        >
          {applicable && <option value="">Inconnu</option>}
          {options.map((option) => (
            <option key={option} value={option}>
              {bo1AyaScannerValueLabel(option)}
            </option>
          ))}
        </select>
        {reviewControl}
      </div>
    )
  }

  function duplicateImage(candidate: BO1AyaDuplicateCandidate) {
    return imageUrl(`/api/bo1-aya/garments/${encodeURIComponent(candidate.garment.garment_id)}/image`)
  }

  return (
    <div className="bo1-aya-scanner-backdrop" role="presentation">
      <section
        ref={dialogRef}
        className="bo1-aya-scanner"
        role="dialog"
        aria-modal="true"
        aria-labelledby="bo1-aya-scanner-title"
      >
        <header className="bo1-aya-scanner-header">
          <div>
            <span className="bo1-aya-scanner-eyebrow">
              <ScanLine size={15} /> AYA · VOTRE DRESSING INTELLIGENT
            </span>
            <h2 id="bo1-aya-scanner-title">Ajouter une pièce</h2>
            <p>
              Importez vos photos, vérifiez les suggestions, puis confirmez chaque ajout.
            </p>
            <div className="bo1-aya-scanner-global-progress">
              <span>{entries.length} photos · {progress.completed}/{progress.total} analyses terminées</span>
              <progress aria-label="Progression des analyses" value={progress.completed} max={Math.max(1, progress.total)} />
            </div>
          </div>
          <button
            type="button"
            className="bo1-aya-scanner-close"
            disabled={addingBatch}
            onClick={onClose}
            aria-label="Fermer le scanner"
          >
            <X />
          </button>
        </header>
        {extraOptions}
        <div className="bo1-aya-scanner-content">
          <label className="bo1-aya-scanner-dropzone">
            <ImagePlus size={24} />
            <strong>Choisir des photos de vêtements</strong>
            <span>
              JPG, PNG ou WEBP · 25 Mo maximum par photo · {BO1_AYA_SCANNER_CONCURRENCY} analyses simultanées
            </span>
            <input
              type="file" multiple accept="image/jpeg,image/png,image/webp,.jpg,.jpeg,.png,.webp"
              disabled={busy}
              onChange={(event) => {
                selectFiles(event.target.files)
                event.currentTarget.value = ""
              }}
            />
          </label>
          <div className="bo1-aya-scanner-summary" aria-live="polite">
            <span>{entries.length} photos</span>
            <span>{addedCount} ajoutés</span>
            <span>{ignoredCount} ignorés / retirés</span>
            <span>{errorCount} en erreur / expirés</span>
          </div>
          {entries.length === 0 && (
            <p className="bo1-aya-scanner-empty">
              Vos photos apparaîtront ici. L’analyse seule n’enregistre aucun vêtement.
            </p>
          )}
          <div className="bo1-aya-scanner-list">
            {entries.map((entry) => {
              const expired = isExpired(entry)
              const uncertain = uncertainFields(entry)
              const canSelect = bo1AyaScannerCanSelect(
                entry.status,
                entry.attributes.category,
                uncertain,
                expired,
              )
              const candidates = entry.analysis?.duplicate_candidates ?? []
              const review = entry.analysis
                ? bo1AyaScannerReviewSummary(entry.analysis, entry.attributes, entry.confirmed) : null
              return (
                <article className={`bo1-aya-scanner-card is-${entry.status}`} key={entry.key}>
                  <div className="bo1-aya-scanner-cardtop">
                    {entry.previewUrl ? (
                      <img
                        className="bo1-aya-scanner-preview"
                        src={entry.previewUrl}
                        alt={`Aperçu de ${entry.file.name}`}
                      />
                    ) : (
                      <div className="bo1-aya-scanner-preview bo1-aya-scanner-no-image">
                        <ImagePlus />
                      </div>
                    )}
                    <div className="bo1-aya-scanner-file">
                      <strong>{entry.file.name}</strong>
                      <StatusBadge entry={entry} expired={expired} />
                      {entry.analysis?.expires_at && (
                        <small>
                          Analyse valable jusqu’à{" "}
                          {new Date(
                            entry.analysis.expires_at,
                          ).toLocaleTimeString()}
                        </small>
                      )}
                      {entry.error && <p role="alert">{entry.error}</p>}
                    </div>
                    <div className="bo1-aya-scanner-row-actions">
                      {entry.status === "analysis_error" && (
                        <Button
                          variant="outline"
                          disabled={busy}
                          onClick={() => retryAnalysis(entry)}
                        >
                          <RotateCcw size={15} /> Réessayer l’analyse
                        </Button>
                      )}
                      {(entry.status === "expired" ||
                        (entry.status === "ready" && expired)) && (
                        <Button
                          variant="outline"
                          disabled={busy}
                          onClick={() => retryAnalysis(entry)}
                        >
                          <RotateCcw size={15} /> Relancer l’analyse
                        </Button>
                      )}
                      {entry.status === "ready" && !entry.selected && (
                        <Button
                          variant="ghost"
                          onClick={() =>
                            updateEntry(entry.key, (current) => ({
                              ...current,
                              status: "ignored",
                            }))
                          }
                        >
                          Ignorer
                        </Button>
                      )}
                      {entry.status !== "added" && (
                        <button
                          type="button"
                          className="bo1-aya-scanner-remove"
                          disabled={addingBatch}
                          aria-label={`Retirer ${entry.file.name}`}
                          onClick={() => removeEntry(entry)}
                        >
                          <Trash2 size={16} />
                        </button>
                      )}
                    </div>
                  </div>
                  {entry.status === "ready" && entry.analysis && (
                    <>
                      <div className="bo1-aya-scanner-review-heading">
                        <h3>Vérifier les suggestions</h3>
                        <span>Vos choix restent modifiables avant l’ajout.</span>
                      </div>
                      <div className="bo1-aya-scanner-review-toolbar">
                        <div className="bo1-aya-scanner-review-progress" aria-live="polite">
                          <span>{review!.reviewed}/{review!.total} attributs validés par vous · {review!.unknown} inconnus</span>
                          <progress aria-label={`Validation des attributs de ${entry.file.name}`} value={review!.reviewed} max={Math.max(1, review!.total)} />
                        </div>
                        <div>
                          <button
                            type="button" className="bo1-aya-scanner-validate-all"
                            disabled={busy || expired || !review!.reviewable.length}
                            onClick={() => validateSuggestions(entry)}
                            aria-describedby={`${entry.key}-review-help`}
                          >Tout valider les suggestions</button>
                          <small id={`${entry.key}-review-help`}>
                            {expired ? "Analyse expirée : relancez-la."
                              : review!.reviewable.length ? `${review!.reviewable.length} suggestions incertaines validables pour cette pièce uniquement. Aucun ajout automatique.`
                              : "Aucune suggestion incertaine validable. Les inconnus restent à compléter si nécessaire."}
                          </small>
                        </div>
                      </div>
                      <div className="bo1-aya-scanner-fields">
                        {attributeKeys.filter(key => ["category", "color", "season"].includes(key)).map((key) =>
                          renderAttribute(entry, key),
                        )}
                      </div>
                      <details className="bo1-ux-advanced"><summary>Vérifier les autres caractéristiques</summary><div className="bo1-aya-scanner-fields">
                        {attributeKeys.filter(key => !["category", "color", "season"].includes(key)).map(key => renderAttribute(entry, key))}
                      </div></details>
                      {uncertain.length > 0 && (
                        <p className="bo1-aya-scanner-warning" role="status">
                          {uncertain.length} suggestion(s) à vérifier : validez-les ou corrigez-les avant de sélectionner cette pièce.
                          Les attributs facultatifs peuvent rester inconnus. Une catégorie est obligatoire.
                        </p>
                      )}
                      {candidates.length > 0 && (
                        <section
                          className="bo1-aya-scanner-radar"
                          aria-label="Alertes Duplicate Radar"
                        >
                          <div className="bo1-aya-scanner-radar-title">
                            <AlertTriangle size={17} />
                            <div>
                              <strong>
                                {candidates.length} pièce(s) ressemblante(s) à examiner
                              </strong>
                              <small>
                                Alerte consultative : examinez les pièces similaires avant l’ajout. Ni probabilité ni preuve de doublon.
                              </small>
                            </div>
                          </div>
                          {candidates.map((candidate) => (
                            <div
                              className="bo1-aya-scanner-candidate"
                              key={candidate.garment.garment_id}
                            >
                              <div className="bo1-aya-scanner-compare-images">
                                {entry.previewUrl && (
                                  <img
                                    src={entry.previewUrl}
                                    alt="Nouveau vêtement"
                                  />
                                )}
                                <img
                                  src={duplicateImage(candidate)}
                                  alt={`Vêtement existant : ${bo1AyaScannerValueLabel(candidate.garment.category)}, ${bo1AyaScannerValueLabel(candidate.garment.color)}`}
                                />
                              </div>
                              <div className="bo1-aya-scanner-candidate-copy">
                                <strong>
                                  {bo1AyaRelationLabel(candidate.relation)}
                                </strong>
                                <span>
                                  {bo1AyaScannerValueLabel(candidate.garment.color)} · {bo1AyaScannerValueLabel(candidate.garment.category)}
                                </span>
                                <details><summary>Détails de la comparaison</summary><small>
                                  Similarité cosinus CLIP :{" "}
                                  {candidate.visual_similarity.toFixed(3)}
                                  {candidate.uncertain ? " · incertain" : ""}
                                </small></details>
                                <small>{candidate.reasons.map(bo1AyaFingerprintTranslateReason).join(" ")}</small>
                              </div>
                            </div>
                          ))}
                        </section>
                      )}
                      {entry.analysis.duplicate_check_status === "unavailable" && (
                        <p
                          className="bo1-aya-scanner-radar-unavailable"
                          role="status"
                        >
                          Nous n’avons pas pu vérifier les articles similaires. Vérifiez votre dressing avant d’ajouter cette pièce.
                        </p>
                      )}
                      {expired && (
                        <p className="bo1-aya-scanner-warning" role="alert">
                          Cette analyse a expiré. Relancez l’analyse pour continuer.
                        </p>
                      )}
                      {entry.status === "ready" && (
                        <label className="bo1-aya-scanner-select">
                          <input
                            type="checkbox"
                            checked={entry.selected}
                            disabled={busy || !canSelect}
                            onChange={(event) =>
                              updateEntry(entry.key, (current) => ({
                                ...current,
                                selected: event.target.checked,
                              }))
                            }
                          />
                          J’ai vérifié ce vêtement et je souhaite l’ajouter
                        </label>
                      )}
                    </>
                  )}
                  {entry.status === "add_error" && (
                    <Button
                      variant="outline"
                      disabled={busy}
                      onClick={() =>
                        updateEntry(entry.key, (current) => ({
                          ...current,
                          status: "ready",
                          selected: false,
                        }))
                      }
                    >
                      <RotateCcw size={15} /> Préparer une nouvelle tentative d’ajout
                    </Button>
                  )}
                  {entry.status === "added" && (
                    <p className="bo1-aya-scanner-success" role="status">
                      <Check size={16} /> Vêtement ajouté et indexé avec succès.
                    </p>
                  )}
                  {entry.status === "ignored" && (
                    <p className="bo1-aya-scanner-muted">
                      Vêtement ignoré ; rien n’a été enregistré.
                    </p>
                  )}
                </article>
              )
            })}
          </div>
        </div>
        <footer className="bo1-aya-scanner-footer">
          <span>
            {busy ? (
              <>
                <LoaderCircle className="bo1-aya-scanner-spin" size={16} />{" "}
                Traitement des demandes individuelles…
              </>
            ) : (
              `${selectedCount} pièce(s) vérifiée(s) prête(s) à ajouter`
            )}
          </span>
          <div>
            <Button variant="ghost" disabled={busy} onClick={onClose}>
              Fermer
            </Button>
            <Button
              disabled={busy || selectedCount === 0}
              onClick={() => void confirmSelected()}
            >
              Ajouter les pièces vérifiées
            </Button>
          </div>
        </footer>
      </section>
    </div>
  )
}

function StatusBadge({ entry, expired }: { entry: Entry; expired: boolean }) {
  const status = expired && entry.status === "ready" ? "expired" : entry.status
  const labels: Record<Status, string> = {
    queued: "En attente",
    analyzing: "Analyse en cours",
    ready: "Prêt à vérifier",
    analysis_error: "Échec de l’analyse",
    adding: "Ajout en cours",
    added: "Ajout terminé",
    add_error: "Ajout à vérifier",
    expired: "Analyse expirée",
    ignored: "Ignoré",
  }
  return (
    <span className={`bo1-aya-scanner-status is-${status}`} role="status">
      {labels[status]}
    </span>
  )
}
