import { customerText } from "../../services/bo1_aya_englishCopy"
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
  bo1AyaAutomaticAttributeApplicable,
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
  bo1AyaScannerBlockingReason,
} from "./bo1_aya_scannerReview"
import { bo1AyaFingerprintTranslateReason } from "./bo1_aya_passportVisualFingerprintPolicy"

type Status = "queued" | "analyzing" | "ready" | "analysis_error" | "adding" | "added" | "already_added" | "add_error" | "expired" | "ignored"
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
  existingGarmentId?: string
  savedItem?: BO1AyaGarment
}

type Props = {
  onViewSaved?: (id: string) => Promise<void>
  onSaved?: (item: BO1AyaGarment) => void
  extraOptions?: import("react").ReactNode
  postAddContent?: import("react").ReactNode
  postAddComplete?: boolean
  onBatchSettled?: () => void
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
  pending: "Please review", confirmed: "Confirmed", corrected: "Edited and confirmed",
  unknown: "Unknown", predicted: "Suggested", not_applicable: "Not applicable",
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
  postAddContent, postAddComplete = false,
  onBatchSettled,
  onViewSaved,
}: Props) {
  const [entries, setEntries] = useState<Entry[]>([])
  const entriesRef = useRef(entries)
  entriesRef.current = entries
  const [activeIndex, setActiveIndex] = useState(0)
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
          'button:not(:disabled), input:not(:disabled), select:not(:disabled), summary, [tabindex]:not([tabindex="-1"])',
        ),
      ].filter(element => element.getClientRects().length > 0)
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
                ? `Analyse impossible (HTTP ${failure.status}). Please try again or check service availability.`
                : "We could not analyze this image. Please check your connection.",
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
      for (const dependent of ["color", "style", "season", "pattern"] as const) {
        if (!bo1AyaAutomaticAttributeApplicable(dependent, value)) next[dependent] = null
      }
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
            error: "This analysis expired. Analyze the photo again before confirming.",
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
          if (saved.addition_outcome !== "existing" && saved.addition_outcome !== "restored") onSaved?.(saved)
          if (saved.indexing_status === "indexed") {
            updateEntry(entry.key, (current) => ({
              ...current,
              status: saved.addition_outcome === "existing" ? "already_added" : "added",
              savedItem: saved,
              selected: false,
              error: undefined,
            }))
          } else {
            updateEntry(entry.key, (current) => ({
              ...current,
              status: "add_error",
              error: `Item saved. Search status: ${saved.indexing_status}. You can safely retry this request without adding the same item twice.`,
            }))
          }
        } catch (failure) {
          if (!activeRef.current) break
          const message = failure instanceof BO1AyaApiError
            ? failure.message
            : "We could not add this item. Please check your connection."
          if (
            failure instanceof BO1AyaApiError &&
            (failure.status === 410 || failure.status === 404)
          ) {
            updateEntry(entry.key, (current) => ({
              ...current,
              status: "expired",
              error:
                "This analysis expired or was already used. Analyze the photo again before confirming.",
            }))
          } else {
            let existingGarmentId =
              failure instanceof BO1AyaApiError &&
              failure.status === 409
                ? failure.existingGarmentId
                : undefined
            let savedItem: BO1AyaGarment | undefined
            if (existingGarmentId) {
              try { savedItem = await bo1AyaWardrobeApi.getGarment(existingGarmentId) }
              catch { existingGarmentId = undefined }
            }
            updateEntry(entry.key, (current) => ({
              ...current,
              status: existingGarmentId ? "already_added" : "add_error",
              existingGarmentId,
              savedItem,
              selected: false,
              error: existingGarmentId
                ? undefined
                : `${message} Check your wardrobe before trying again.`,
            }))
          }
        }
      }
    } finally {
      try {
        if (refresh) await onAdded()
      } finally {
        addLockRef.current = false
        if (activeRef.current) {
          setAddingBatch(false)
          setBusy(false)
          onBatchSettled?.()
        }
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
  const activeEntry = entries[Math.min(activeIndex, entries.length - 1)]
  const addDisabledReason = busy ? "Wait while reviewed items are saved." : selectedCount > 0 ? null : !activeEntry ? "Upload a photo to begin." :
    bo1AyaScannerBlockingReason(activeEntry.status, activeEntry.attributes.category, uncertainFields(activeEntry), isExpired(activeEntry), activeEntry.selected)
  const settled = entries.some(entry => ["added", "already_added"].includes(entry.status)) && entries.every(entry => ["added", "already_added", "ignored"].includes(entry.status))
  const [navigationError, setNavigationError] = useState<string | null>(null)
  async function viewSaved(id: string) {
    setNavigationError(null)
    try {
      if (onViewSaved) await onViewSaved(id)
      else { await bo1AyaWardrobeApi.getGarment(id); await onAdded(); onClose() }
    } catch {
      setNavigationError("We could not find this item in your wardrobe. Check your connection and try again.")
    }
  }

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
    const reviewControl = state === "pending" || state === "predicted" ? (
      <button
        type="button"
        className="bo1-aya-scanner-validate"
        disabled={disabled || entry.status !== "ready" || isExpired(entry)}
        aria-label={`Confirm ${labels[key]} for ${entry.file.name}`}
        onClick={() => {
          if (busy || Date.parse(entry.analysis?.expires_at ?? "") <= Date.now()) return
          updateEntry(entry.key, (current) => ({
          ...current,
          ...bo1AyaScannerReviewAttributes(
            current.attributes, current.attributes, current.confirmed, key,
          ),
        }))}}
      >
        Confirm This Value
      </button>
    ) : null
    const stateBadge = <small className={`bo1-aya-scanner-field-state is-${state}`} role="status">{reviewLabels[state]}</small>
    if (key === "category")
      return (
        <div className="bo1-aya-scanner-field" key={key}>
          <label htmlFor={`${entry.key}-${key}`}>{labels[key]} <small>Required</small></label>
          {stateBadge}
          {entry.analysis?.abstained && <small className="bo1-aya-scanner-warning" role="status">
            Review or edit the suggested category.
          </small>}
          {uncertain && (
            <small className="bo1-aya-scanner-warning" role="status">
              Ambiguous suggestion — please review
            </small>
          )}
          <input
            id={`${entry.key}-${key}`}
            list={`${entry.key}-category-options`}
            maxLength={80}
            placeholder="Choose or enter a category"
            value={entry.attributes.category}
            disabled={disabled}
            onChange={(event) => editAttribute(entry, key, event.target.value)}
            aria-label={`Category for ${entry.file.name}`}
          />
          <datalist id={`${entry.key}-category-options`}>
            {categories.map((category) => (
              <option key={category} value={category}>
                {bo1AyaScannerValueLabel(category)}
              </option>
            ))}
          </datalist>
          {entry.analysis?.abstained && <details><summary>View Category Suggestions</summary>
            {entry.analysis.category_matches.map(match => <small key={match.category}>
              {bo1AyaScannerValueLabel(match.category)} · visual match score {match.score.toFixed(3)} (not a measure of certainty)
            </small>)}
          </details>}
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
        <label htmlFor={`${entry.key}-${key}`}>{labels[key]} <small>{applicable ? "Optional" : "Not applicable"}</small></label>
        {stateBadge}
        {uncertain && (
          <small className="bo1-aya-scanner-warning" role="status">
            Uncertain suggestion — confirm or edit
          </small>
        )}
        <select
          id={`${entry.key}-${key}`}
          value={value ?? ""}
          disabled={disabled}
          onChange={(event) =>
            editAttribute(entry, key, event.target.value || null)
          }
          aria-label={`${labels[key]} for ${entry.file.name}`}
        >
          {applicable && <option value="">Unknown</option>}
          {options.map((option) => (
            <option key={option} value={option}>
              {bo1AyaScannerValueLabel(option)}
            </option>
          ))}
        </select>
        {key === "season" && <small>{entry.analysis?.attribute_suggestions?.season?.explanation || "Confirm actual seasonal use. Fabric thickness, lining and climate suitability cannot be verified from a photo alone."}</small>}
        {reviewControl}
        {uncertain && <button type="button" className="bo1-aya-scanner-validate" disabled={disabled} onClick={() => editAttribute(entry, key, null)}>Leave {labels[key]} Unknown</button>}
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
        className={`bo1-aya-scanner${postAddContent ? " bo1-aya-scanner-post-add" : ""}${settled && !postAddContent ? " bo1-aya-scanner-settled" : ""}`}
        role="dialog"
        aria-modal="true"
        aria-labelledby="bo1-aya-scanner-title"
      >
        <header className="bo1-aya-scanner-header">
          <div>
            <span className="bo1-aya-scanner-eyebrow">
              <ScanLine size={15} /> AYA · YOUR SMART WARDROBE
            </span>
            <h2 id="bo1-aya-scanner-title">
              {postAddContent ? (postAddComplete ? "Your Closet Just Got Better!" : "Let's Find Its Perfect Spot!") : settled ? "Your Wardrobe" : "Add an Item"}
            </h2>
            {!postAddComplete && !settled && <p>
              {postAddContent
                ? "Every piece deserves its own little place."
                : "Upload your photos, review the suggestions, and confirm each item."}
            </p>}
            {!postAddContent && !settled && (
              <div className="bo1-aya-scanner-global-progress">
                <span>{entries.length} photos · {progress.completed}/{progress.total} analyses complete</span>
                <progress aria-label="Photo review progress" value={progress.completed} max={Math.max(1, progress.total)} />
              </div>
            )}
          </div>
          <button
            type="button"
            className="bo1-aya-scanner-close"
            disabled={addingBatch}
            onClick={onClose}
            aria-label="Close photo import"
          >
            <X />
          </button>
        </header>
        {!settled && extraOptions}
        {navigationError && <p role="alert">{navigationError}</p>}
        {postAddContent ? (
          <div className="bo1-aya-scanner-content bo1-aya-scanner-post-add">
            {postAddContent}
          </div>
        ) : (
          <div className="bo1-aya-scanner-content">
            <label className="bo1-aya-scanner-dropzone" hidden={settled}>
              <ImagePlus size={24} />
              <strong>Choose item photos</strong>
              <span>
                JPEG, PNG, or WEBP · Up to 25 MB per photo · {BO1_AYA_SCANNER_CONCURRENCY} photos processing at once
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
            <div className="bo1-aya-scanner-summary" aria-live="polite" hidden={settled}>
              <span>{entries.length} photos</span>
              <span>{addedCount} added</span>
              <span>{ignoredCount} skipped or removed</span>
              <span>{errorCount} need attention</span>
            </div>
            {entries.length === 0 && (
              <p className="bo1-aya-scanner-empty">
                Your photos will appear here. Analyzing a photo does not save an item.
              </p>
            )}
            {entries.length > 0 && (
              <>
                <div className="bo1-aya-scanner-filmstrip" role="tablist" aria-label="Uploaded Photos" hidden={entries.length === 1}>
                  {entries.map((entry, idx) => {
                    const isCur = idx === Math.min(activeIndex, entries.length - 1)
                    const isExp = isExpired(entry)
                    return (
                      <button
                        type="button"
                        key={entry.key}
                        role="tab"
                        aria-selected={isCur}
                        aria-label={`Photo ${idx + 1} : ${entry.file.name}`}
                        className={`bo1-aya-scanner-thumb ${isCur ? "is-active" : ""} is-${entry.status}`}
                        onClick={() => setActiveIndex(idx)}
                      >
                        {entry.previewUrl ? (
                          <img src={entry.previewUrl} alt="" />
                        ) : (
                          <div className="bo1-aya-scanner-thumb-empty"><ImagePlus size={16} /></div>
                        )}
                        <span className="bo1-aya-scanner-thumb-badge">
                          {["added", "already_added"].includes(entry.status) || entry.status === "ready" && !isExp ? "✓" : entry.status === "analyzing" || entry.status === "adding" ? "…" : "!"}
                        </span>
                      </button>
                    )
                  })}
                </div>

                {(() => {
                  const safeIndex = Math.min(activeIndex, entries.length - 1)
                  const entry = entries[safeIndex]
                  if (!entry) return null
                  if (["added", "already_added"].includes(entry.status) && entry.savedItem) {
                    const item = entry.savedItem
                    const existing = entry.status === "already_added"
                    const restored = item.addition_outcome === "restored"
                    return <article className="bo1-aya-scanner-saved" key={entry.key}>
                      <img src={item.image_url ? imageUrl(item.image_url) : entry.previewUrl ?? ""} alt={`${item.metadata.color ?? ""} ${item.metadata.category}`} />
                      <div>
                        <h3>{existing ? "This Piece Is Already in Your Closet" : restored ? "Welcome Back to Your Wardrobe!" : "Added to Your Wardrobe"}</h3>
                        <p>{existing ? "Good news! You already have this item saved. No duplicate was created." : restored ? "Your piece has been restored to your closet." : "Your piece is saved and ready to enjoy."}</p>
                        <strong>{[item.metadata.color, item.metadata.category].filter(Boolean).map(bo1AyaScannerValueLabel).join(" ")}</strong>
                        <Button disabled={busy} onClick={() => void viewSaved(item.metadata.garment_id)}>View in My Wardrobe</Button>
                        <Button variant="outline" disabled={busy} onClick={() => {
                          setEntries(current => current.filter(value => value.key !== entry.key))
                          setActiveIndex(0); setNavigationError(null)
                        }}>Add Another Item</Button>
                        {entries.length > 1 && <div className="bo1-aya-scanner-nav-strip">
                          <Button disabled={safeIndex === 0} onClick={() => setActiveIndex(safeIndex - 1)}>Previous Item</Button>
                          <span>Item {safeIndex + 1} of {entries.length}</span>
                          <Button disabled={safeIndex === entries.length - 1} onClick={() => setActiveIndex(safeIndex + 1)}>Next Item</Button>
                        </div>}
                      </div>
                    </article>
                  }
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
                      <div className="bo1-aya-scanner-single-layout">
                        <div className="bo1-aya-scanner-preview-col">
                          {entry.previewUrl ? (
                            <img
                              className="bo1-aya-scanner-large-preview"
                              src={entry.previewUrl}
                              alt={`Preview of ${entry.file.name}`}
                            />
                          ) : (
                            <div className="bo1-aya-scanner-large-preview bo1-aya-scanner-no-image">
                              <ImagePlus size={40} />
                            </div>
                          )}
                          <div className="bo1-aya-scanner-file">
                            <strong>{entry.file.name}</strong>
                            <StatusBadge entry={entry} expired={expired} />
                            {entry.analysis?.expires_at && (
                              <small>
                                Review available until{" "}
                                {new Date(
                                  entry.analysis.expires_at,
                                ).toLocaleTimeString()}
                              </small>
                            )}
                            {entry.error && <p role="alert">{customerText(entry.error)}</p>}
                          </div>
                          <div className="bo1-aya-scanner-row-actions">
                            {entry.status === "analysis_error" && (
                              <Button
                                variant="outline"
                                disabled={busy}
                                onClick={() => retryAnalysis(entry)}
                              >
                                <RotateCcw size={15} /> Analyze Again
                              </Button>
                            )}
                            {(entry.status === "expired" ||
                              (entry.status === "ready" && expired)) && (
                              <Button
                                variant="outline"
                                disabled={busy}
                                onClick={() => retryAnalysis(entry)}
                              >
                                <RotateCcw size={15} /> Analyze Again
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
                                Skip
                              </Button>
                            )}
                            {entry.status !== "added" && (
                              <button
                                type="button"
                                className="bo1-aya-scanner-remove"
                                disabled={addingBatch}
                                aria-label={`Retirer ${entry.file.name}`}
                                onClick={() => {
                                  removeEntry(entry)
                                  if (safeIndex > 0) setActiveIndex(safeIndex - 1)
                                }}
                              >
                                <Trash2 size={16} />
                              </button>
                            )}
                          </div>
                        </div>

                        <div className="bo1-aya-scanner-form-col">
                          {entry.status === "ready" && entry.analysis && (
                            <>
                              <div className="bo1-aya-scanner-review-heading">
                                <h3>Review Suggestions</h3>
                                <span>1. Choose a category. 2. Confirm or correct uncertain suggestions you keep; optional details may stay Unknown. 3. Tick the item-review checkbox, then add.</span>
                              </div>
                              <div className="bo1-aya-scanner-review-toolbar">
                                <div className="bo1-aya-scanner-review-progress" aria-live="polite">
                                  <span>{review!.reviewed}/{review!.valued} provided values confirmed · {review!.optionalUnknown} optional details unknown</span>
                                  <progress aria-label={`Provided values confirmed for ${entry.file.name}`} value={review!.reviewed} max={Math.max(1, review!.valued)} />
                                </div>
                                <div>
                                  <button
                                    type="button" className="bo1-aya-scanner-validate-all"
                                    disabled={busy || expired || !review!.confirmable.length}
                                    onClick={() => validateSuggestions(entry)}
                                    aria-describedby={`${entry.key}-review-help`}
                                  >Confirm All Suggestions</button>
                                  <small id={`${entry.key}-review-help`}>
                                    {expired ? "This analysis expired. Analyze the photo again."
                                      : review!.confirmable.length ? `Confirms ${review!.confirmable.map(key => labels[key]).join(", ")} for this item only. Unknown values stay Unknown. You must still tick the review checkbox and click Add Reviewed Items.`
                                      : "No unconfirmed suggestions remain. Optional Unknown values do not block adding. Tick the review checkbox when ready."}
                                  </small>
                                </div>
                              </div>
                              <p className="bo1-aya-scanner-next-step" role="status"><strong>Next step: </strong>{bo1AyaScannerBlockingReason(entry.status, entry.attributes.category, uncertain, expired, entry.selected) ?? "Ready — click Add Reviewed Items. Nothing has been saved yet."}</p>
                              <div className="bo1-aya-scanner-fields bo1-aya-scanner-fields-primary">
                                {attributeKeys.filter(key => ["category", "color", "season"].includes(key)).map((key) =>
                                  renderAttribute(entry, key),
                                )}
                              </div>
                              <details className="bo1-ux-advanced bo1-aya-scanner-secondary-details">
                                <summary>Review Other Details (Optional){uncertain.some(key => !["category", "color", "season"].includes(key)) ? " — suggestions need review if kept" : ""}</summary>
                                <div className="bo1-aya-scanner-fields">
                                  {attributeKeys.filter(key => !["category", "color", "season"].includes(key)).map(key => renderAttribute(entry, key))}
                                </div>
                              </details>
                              {uncertain.length > 0 && (
                                <p className="bo1-aya-scanner-warning" role="status">
                                  {uncertain.length} suggestion(s) need your review. Confirm or edit them before selecting this item. Optional details can stay unknown. A category is required.
                                </p>
                              )}
                              {candidates.length > 0 && (
                                <section
                                  className="bo1-aya-scanner-radar bo1-aya-scanner-radar-compact"
                                  aria-label="Alertes Duplicate Radar"
                                >
                                  <div className="bo1-aya-scanner-radar-title">
                                    <AlertTriangle size={17} />
                                    <div>
                                      <strong>
                                        {candidates.filter(c => ["probable_duplicate", "very_similar"].includes(c.relation)).length > 0
                                          ? "Similar Items to Review"
                                          : `${candidates.length} visual match(es) checked`}
                                      </strong>
                                      <small>
                                        Please review similar items before adding this piece.
                                      </small>
                                    </div>
                                  </div>
                                  {candidates.filter(c => ["probable_duplicate", "very_similar"].includes(c.relation)).slice(0, 2).map((candidate) => (
                                    <div
                                      className="bo1-aya-scanner-candidate"
                                      key={candidate.garment.garment_id}
                                    >
                                      <div className="bo1-aya-scanner-compare-images">
                                        {entry.previewUrl && (
                                          <img
                                            src={entry.previewUrl}
                                            alt="New item"
                                          />
                                        )}
                                        <img
                                          src={duplicateImage(candidate)}
                                          alt={`Existing item: ${bo1AyaScannerValueLabel(candidate.garment.category)}, ${bo1AyaScannerValueLabel(candidate.garment.color)}`}
                                        />
                                      </div>
                                      <div className="bo1-aya-scanner-candidate-copy">
                                        <strong>
                                          {bo1AyaRelationLabel(candidate.relation)}
                                        </strong>
                                        <span>
                                          {bo1AyaScannerValueLabel(candidate.garment.color)} · {bo1AyaScannerValueLabel(candidate.garment.category)}
                                        </span>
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
                                  We could not check similar items. Please review your wardrobe before adding this piece.
                                </p>
                              )}
                              {expired && (
                                <p className="bo1-aya-scanner-warning" role="alert">
                                  This analysis expired. Analyze the photo again to continue.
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
                                  I have reviewed this item and want to add it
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
                              <RotateCcw size={15} /> Prepare Another Attempt
                            </Button>
                          )}
                          {entry.status === "added" && (
                            <p className="bo1-aya-scanner-success" role="status">
                              <Check size={16} /> Item added and ready for search.
                            </p>
                          )}
                          {entry.status === "ignored" && (
                            <p className="bo1-aya-scanner-muted">
                              Item skipped. Nothing was saved.
                            </p>
                          )}

                          <div className="bo1-aya-scanner-nav-strip" hidden={entries.length === 1}>
                            <Button
                              variant="outline"
                              disabled={safeIndex === 0}
                              onClick={() => setActiveIndex(safeIndex - 1)}
                            >
                              ← Previous Item
                            </Button>
                            <span>Item {safeIndex + 1} of {entries.length}</span>
                            <Button
                              variant="outline"
                              disabled={safeIndex === entries.length - 1}
                              onClick={() => setActiveIndex(safeIndex + 1)}
                            >
                              Next Item →
                            </Button>
                          </div>
                        </div>
                      </div>
                    </article>
                  )
                })()}
              </>
            )}
          </div>
        )}
        {!postAddContent && !settled && <footer className="bo1-aya-scanner-footer">
          {addDisabledReason && <p className="bo1-aya-scanner-next-step" role="status"><strong>Why Add is disabled: </strong>{addDisabledReason}</p>}
          <span>
            {busy ? (
              <>
                <LoaderCircle className="bo1-aya-scanner-spin" size={16} />{" "}
                Saving each reviewed item…
              </>
            ) : (
              `${selectedCount} reviewed item(s) ready to add`
            )}
          </span>
          <div>
            <Button variant="ghost" disabled={busy} onClick={onClose}>
              Close
            </Button>
            <Button
              disabled={busy || selectedCount === 0}
              onClick={() => void confirmSelected()}
            >
              Add Reviewed Items
            </Button>
          </div>
        </footer>}
      </section>
    </div>
  )
}

function StatusBadge({ entry, expired }: { entry: Entry; expired: boolean }) {
  const status = expired && entry.status === "ready" ? "expired" : entry.status
  const labels: Record<Status, string> = {
    queued: "Pending",
    analyzing: "Analyse en cours",
    ready: "Ready to Review",
    analysis_error: "Analysis Failed",
    adding: "Ajout en cours",
    added: "Item Added",
    already_added: "Already Saved",
    add_error: "Check This Addition",
    expired: "Analysis Expired",
    ignored: "Skipped",
  }
  return (
    <span className={`bo1-aya-scanner-status is-${status}`} role="status">
      {labels[status]}
    </span>
  )
}
