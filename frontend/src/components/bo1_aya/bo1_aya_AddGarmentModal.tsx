import { customerText, developerCopyEnabled } from "../../services/bo1_aya_englishCopy"
import {
  useEffect,
  useRef,
  useState,
  type ComponentType,
  type ReactNode,
} from "react"
import { ImagePlus, Upload } from "lucide-react"
import { bo1AyaWardrobeApi } from "../../services/bo1_aya_wardrobeApi"
import type {
  BO1AyaAnalysis,
  BO1AyaReviewedAttributes,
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

type Props = {
  onClose: () => void
  onAdded: () => Promise<void>
  Modal: ComponentType<{
    title: string
    children: ReactNode
    onClose: () => void
    wide?: boolean
  }>
  Button: ComponentType<BO1AyaButtonProps>
}

export default function BO1AyaAddGarmentModal({
  onClose,
  onAdded,
  Modal,
  Button,
}: Props) {
  const [preview, setPreview] = useState<string | null>(null)
  const [analysis, setAnalysis] = useState<BO1AyaAnalysis | null>(null)
  const [attributes, setAttributes] = useState<BO1AyaReviewedAttributes>({
    category: "",
    color: null,
    style: null,
    season: null,
    pattern: null,
    sleeve_length: null,
    closure: null,
  })
  const [confirmedFields, setConfirmedFields] =
    useState<Set<keyof BO1AyaReviewedAttributes>>(new Set())
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState<string | null>(null)
  const [savedGarmentId, setSavedGarmentId] = useState<string | null>(null)

  const submittingRef = useRef(false)
  const analyzingRef = useRef(false)
  const requestIdRef = useRef(0)

  useEffect(
    () => () => {
      if (preview) URL.revokeObjectURL(preview)
    },
    [preview],
  )

  async function select(file: File | undefined) {
    if (!file || busy || submittingRef.current || savedGarmentId) return
    const currentReqId = ++requestIdRef.current
    analyzingRef.current = true
    setError(null)
    setBusy(true)

    // Reset predictions and validations from previous image
    setAnalysis(null)
    setConfirmedFields(new Set())
    setAttributes({
      category: "",
      color: null,
      style: null,
      season: null,
      pattern: null,
      sleeve_length: null,
      closure: null,
    })

    const nextPreview = URL.createObjectURL(file)
    setPreview((prev) => {
      if (prev) URL.revokeObjectURL(prev)
      return nextPreview
    })

    try {
      const result = await bo1AyaWardrobeApi.analyzeImage(file)
      // Discard stale response if a new image was chosen in the meantime
      if (requestIdRef.current !== currentReqId) return

      const initialAttrs = bo1AyaInitialAttributes(result)
      setAnalysis(result)
      setAttributes(initialAttrs)

      // Auto-confirm attributes that were already validated by the backend or are not applicable
      const initialConfirmed = new Set<keyof BO1AyaReviewedAttributes>()
      const map = bo1AyaGetUncertaintyMap(result, initialAttrs)
      for (const key of Object.keys(map) as (keyof BO1AyaReviewedAttributes)[]) {
        if (!map[key].isUncertain) {
          initialConfirmed.add(key)
        }
      }
      setConfirmedFields(initialConfirmed)
    } catch (failure) {
      if (requestIdRef.current !== currentReqId) return
      setError(
        failure instanceof Error ? failure.message : "Analyse impossible",
      )
    } finally {
      if (requestIdRef.current === currentReqId) {
        analyzingRef.current = false
        setBusy(false)
      }
    }
  }

  function confirmField(key: keyof BO1AyaReviewedAttributes) {
    setConfirmedFields((old) => new Set([...old, key]))
  }

  function acceptAllSuggestions() {
    if (!analysis) return
    const allKeys: (keyof BO1AyaReviewedAttributes)[] = [
      "category",
      "color",
      "style",
      "season",
      "pattern",
      "sleeve_length",
      "closure",
    ]
    setConfirmedFields(new Set(allKeys))
  }

  function onCategoryChange(newCategory: string) {
    setAttributes((old) => {
      let nextSleeve = old.sleeve_length
      let nextClosure = old.closure
      if (!bo1AyaIsSleeveApplicable(newCategory)) {
        nextSleeve = "not_applicable"
      } else if (nextSleeve === "not_applicable" && analysis) {
        nextSleeve = bo1AyaAttributeTop1(analysis, "sleeve_length", newCategory)
      }
      if (!bo1AyaIsClosureApplicable(newCategory)) {
        nextClosure = "not_applicable"
      } else if (nextClosure === "not_applicable" && analysis) {
        nextClosure = bo1AyaAttributeTop1(analysis, "closure", newCategory)
      }
      return {
        ...old,
        category: newCategory,
        sleeve_length: nextSleeve,
        closure: nextClosure,
      }
    })
    setConfirmedFields((old) => new Set([...old, "category"]))
  }

  function onAttributeChange(
    key: Exclude<keyof BO1AyaReviewedAttributes, "category">,
    value: string | null,
  ) {
    setAttributes((old) => ({ ...old, [key]: value }))
    setConfirmedFields((old) => new Set([...old, key]))
  }

  async function confirm() {
    if (
      !analysis ||
      !attributes.category.trim() ||
      busy ||
      submittingRef.current ||
      savedGarmentId
    )
      return

    // Guard against unapproved uncertain proposals
    const map = bo1AyaGetUncertaintyMap(analysis, attributes)
    const unconfirmed = (Object.keys(
      map,
    ) as (keyof BO1AyaReviewedAttributes)[]).filter(
      (k) => map[k].isUncertain && !confirmedFields.has(k),
    )
    if (unconfirmed.length > 0) {
      setError(
        "Review or edit the highlighted suggestions before adding this item.",
      )
      return
    }

    submittingRef.current = true
    setBusy(true)
    setError(null)
    try {
      const saved = await bo1AyaWardrobeApi.confirmAdd(analysis.analysis_id, {
        category: attributes.category.trim(),
        color: attributes.color?.trim() || null,
        style: attributes.style?.trim() || null,
        season: attributes.season?.trim() as any || null,
        pattern: attributes.pattern as any,
        sleeve_length: attributes.sleeve_length as any,
        closure: attributes.closure as any,
      })
      setSavedGarmentId(saved.metadata.garment_id)
      if (saved.indexing_status !== "indexed") {
        setError(
          `Item saved. Search availability: ${saved.indexing_status}. Please check again before searching.`,
        )
        await onAdded()
        return
      }
      const checked = await bo1AyaWardrobeApi.getGarment(
        saved.metadata.garment_id,
      )
      if (checked.indexing_status !== "indexed")
        throw new Error("Search availability has not been confirmed")
      await onAdded()
      onClose()
    } catch (failure) {
      // Preserve user modifications and validations on recoverable error
      setError(
        failure instanceof Error
          ? failure.message
          : "Enregistrement impossible",
      )
    } finally {
      submittingRef.current = false
      setBusy(false)
    }
  }

  const uncertaintyMap = analysis
    ? bo1AyaGetUncertaintyMap(analysis, attributes)
    : null
  const unconfirmedKeys = uncertaintyMap
    ? (Object.keys(uncertaintyMap) as (keyof BO1AyaReviewedAttributes)[]).filter(
        (k) => uncertaintyMap[k].isUncertain && !confirmedFields.has(k),
      )
    : []
  const hasUnconfirmedUncertain = unconfirmedKeys.length > 0

  const sleeveApplicable = bo1AyaIsSleeveApplicable(attributes.category)
  const closureApplicable = bo1AyaIsClosureApplicable(attributes.category)

  const choices: Record<Exclude<keyof BO1AyaReviewedAttributes, "category">, readonly string[]> =
    {
      color: BO1_ATTRIBUTE_CHOICES.color,
      style: BO1_ATTRIBUTE_CHOICES.style,
      season: BO1_ATTRIBUTE_CHOICES.season,
      pattern: BO1_ATTRIBUTE_CHOICES.pattern,
      sleeve_length: sleeveApplicable
        ? BO1_ATTRIBUTE_CHOICES.sleeve_length
        : ["not_applicable"],
      closure: closureApplicable
        ? BO1_ATTRIBUTE_CHOICES.closure
        : ["not_applicable"],
    }

  const renderField = (
    key: Exclude<keyof BO1AyaReviewedAttributes, "category">,
    label: string,
  ) => {
    const info = uncertaintyMap ? uncertaintyMap[key] : null
    const isConfirmed = confirmedFields.has(key)
    const needsConfirmation = Boolean(info?.isUncertain && !isConfirmed)
    const isDisabled =
      busy ||
      !!savedGarmentId ||
      (key === "sleeve_length" && !sleeveApplicable) ||
      (key === "closure" && !closureApplicable)

    return (
      <label className="form-label" key={key}>
        {label}
        <select
          value={attributes[key] ?? ""}
          disabled={isDisabled}
          onChange={(event) =>
            onAttributeChange(key, event.target.value || null)
          }
        >
          {!(key === "sleeve_length" && !sleeveApplicable) &&
            !(key === "closure" && !closureApplicable) && (
              <option value="">Unknown</option>
            )}
          {choices[key].map((value) => (
            <option key={value} value={value}>
              {key === "season" ? value === "all_seasons" ? "All Seasons" : value.split("+").map(part => part[0].toUpperCase() + part.slice(1)).join(" + ") : value === "all_seasons"
                ? "All Seasons"
                : value === "not_applicable"
                  ? "Not applicable"
                  : value}
            </option>
          ))}
        </select>
        {key === "season" && <small>{analysis?.attribute_suggestions?.season?.explanation || "Choose actual seasonal use, including multiple seasons. Fabric thickness and lining cannot be verified from a photo alone."}</small>}
        {needsConfirmation && (
          <div
            style={{
              display: "flex",
              alignItems: "center",
              justifyContent: "space-between",
              gap: "6px",
              marginTop: "3px",
            }}
          >
            <small
              style={{
                color: "var(--burgundy)",
                fontSize: "0.68rem",
                fontWeight: 500,
              }}
              role="status"
            >
              {customerText(info?.warning, "Suggested — please review")}
            </small>
            <button
              type="button"
              disabled={busy || !!savedGarmentId}
              onClick={() => confirmField(key)}
              style={{
                padding: "2px 8px",
                fontSize: "0.68rem",
                border: "1px solid var(--rose)",
                borderRadius: "6px",
                background: "white",
                color: "var(--wine)",
                cursor: "pointer",
              }}
            >
              Confirm
            </button>
          </div>
        )}
        {info?.isUncertain && isConfirmed && (
          <div style={{ marginTop: "3px" }}>
            <small style={{ color: "#2e7d32", fontSize: "0.68rem" }}>
              ✓ Confirmed
            </small>
          </div>
        )}
        {info?.backendValidated && (
          <div style={{ marginTop: "3px" }}>
            <small style={{ color: "#2e7d32", fontSize: "0.68rem" }}>
              ✓ Suggested
            </small>
          </div>
        )}
        {!info?.isApplicable && (
          <div style={{ marginTop: "3px" }}>
            <small style={{ color: "var(--taupe)", fontSize: "0.68rem" }}>
              Not applicable to this category
            </small>
          </div>
        )}
      </label>
    )
  }

  return (
    <Modal title="Add something you love" onClose={onClose} wide>
      <div className="upload-preview" style={{ height: "min(38vh, 360px)" }}>
        {preview ? (
          <img
            src={preview}
            alt="Full preview of your selected item"
            style={{ objectFit: "contain" }}
          />
        ) : (
          <ImagePlus />
        )}
      </div>
      <label className="upload-btn">
        <Upload /> {analysis ? "Analyze another photo" : "Upload garment photo"}
        <input
          type="file"
          accept="image/jpeg,image/png,image/webp"
          disabled={busy || !!savedGarmentId}
          onChange={(event) => void select(event.target.files?.[0])}
        />
      </label>
      {busy && <p role="status">Analyzing or saving your item…</p>}
      {error && <p role="alert">{customerText(error)}</p>}
      {savedGarmentId && (
        <p role="status">
          Garment saved. Refresh the wardrobe if the update is not visible yet.
        </p>
      )}
      {analysis && (
        <>
          <p>AI suggestions — review or correct every field before saving.</p>

          <div
            style={{
              background: "rgba(244, 220, 215, 0.45)",
              border: "1px solid var(--blush)",
              borderRadius: "10px",
              padding: "10px 14px",
              margin: "10px 0",
              display: "flex",
              alignItems: "center",
              justifyContent: "space-between",
              gap: "10px",
              flexWrap: "wrap",
            }}
          >
            <span style={{ fontSize: "0.78rem", color: "var(--wine)" }}>
              {hasUnconfirmedUncertain ? (
                <>
                  <strong>
                    {unconfirmedKeys.length} suggestion(s) to review:
                  </strong>{" "}
                  Review the highlighted fields or confirm them together.
                </>
              ) : (
                <>
                  <strong>All suggestions have been reviewed.</strong> You can now confirm this addition to your wardrobe.
                </>
              )}
            </span>
            {hasUnconfirmedUncertain && (
              <button
                type="button"
                onClick={acceptAllSuggestions}
                disabled={busy || !!savedGarmentId}
                style={{
                  padding: "5px 12px",
                  fontSize: "0.75rem",
                  borderRadius: "8px",
                  border: "1px solid var(--rose)",
                  background: "var(--wine)",
                  color: "white",
                  cursor: "pointer",
                  fontWeight: 500,
                }}
              >
                Confirm All Suggestions
              </button>
            )}
          </div>

          <div className="form-grid">
            <label className="form-label">
              Category
              <input
                value={attributes.category}
                disabled={busy || !!savedGarmentId}
                onChange={(event) => onCategoryChange(event.target.value)}
                maxLength={80}
                placeholder="Choose a category"
              />
              {uncertaintyMap?.category?.isUncertain &&
                !confirmedFields.has("category") && (
                  <div
                    style={{
                      display: "flex",
                      alignItems: "center",
                      justifyContent: "space-between",
                      gap: "6px",
                      marginTop: "3px",
                    }}
                  >
                    <small
                      style={{
                        color: "var(--burgundy)",
                        fontSize: "0.68rem",
                        fontWeight: 500,
                      }}
                      role="status"
                    >
                      {customerText(uncertaintyMap.category.warning,
                        "Suggested — please review")}
                    </small>
                    <button
                      type="button"
                      disabled={busy || !!savedGarmentId}
                      onClick={() => confirmField("category")}
                      style={{
                        padding: "2px 8px",
                        fontSize: "0.68rem",
                        border: "1px solid var(--rose)",
                        borderRadius: "6px",
                        background: "white",
                        color: "var(--wine)",
                        cursor: "pointer",
                      }}
                    >
                      Confirm
                    </button>
                  </div>
                )}
              {uncertaintyMap?.category?.isUncertain &&
                confirmedFields.has("category") && (
                  <div style={{ marginTop: "3px" }}>
                    <small style={{ color: "#2e7d32", fontSize: "0.68rem" }}>
                      ✓ Category confirmed
                    </small>
                  </div>
                )}
              {uncertaintyMap?.category?.backendValidated && (
                <div style={{ marginTop: "3px" }}>
                  <small style={{ color: "#2e7d32", fontSize: "0.68rem" }}>
                    ✓ Suggested
                  </small>
                </div>
              )}
            </label>
            {renderField("color", "Color")}
            {renderField("style", "Style")}
            {renderField("season", "Season")}
            {renderField("pattern", "Pattern")}
            {renderField("sleeve_length", "Sleeve length")}
            {renderField("closure", "Closure")}
          </div>

          <details hidden={!developerCopyEnabled()}>
            <summary>Suggestion Details</summary>
            <small>
              Three suggested categories, ranked by visual match:{" "}
              {analysis.category_matches
                .map((match) => `${match.category} ${match.score.toFixed(3)}`)
                .join(" · ")}
              . Ambiguous: {String(analysis.ambiguous)}; abstained:{" "}
              {String(analysis.abstained)}.
            </small>
            {Object.entries(analysis.attribute_suggestions ?? {}).map(
              ([name, suggestion]) =>
                suggestion && (
                  <div key={name}>
                    <small>
                      {name}: Top‑1 {suggestion.matches[0]?.value ?? "Unknown"};
                      validated {suggestion.predicted ?? "Unknown"}; margin{" "}
                      {suggestion.score_margin.toFixed(3)}; {suggestion.method};{" "}
                      {suggestion.matches
                        .map(
                          (match) => `${match.value} ${match.score.toFixed(3)}`,
                        )
                        .join(" · ")}
                    </small>
                  </div>
                ),
            )}
          </details>

          {hasUnconfirmedUncertain && (
            <p
              role="status"
              style={{
                fontSize: "0.78rem",
                color: "var(--burgundy)",
                margin: "8px 0 2px",
              }}
            >
              Review or edit the highlighted suggestions before adding this item.
            </p>
          )}

          <Button
            className="full"
            disabled={
              busy ||
              !!savedGarmentId ||
              !attributes.category.trim() ||
              hasUnconfirmedUncertain
            }
            onClick={() => void confirm()}
          >
            Confirm Add to My Wardrobe
          </Button>
        </>
      )}
    </Modal>
  )
}
