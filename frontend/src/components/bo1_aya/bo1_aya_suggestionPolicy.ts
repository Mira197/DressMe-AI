import type {
  BO1AyaAnalysis,
  BO1AyaReviewedAttributes,
} from "../../types/bo1_aya_types"
import { BO1_SEASON_CHOICES } from "../../pages/bo1_aya_seasonPolicy"

export const BO1_ATTRIBUTE_CHOICES = {
  color: [
    "black",
    "white",
    "gray",
    "blue",
    "red",
    "beige",
    "brown",
    "green",
    "pink",
    "yellow",
    "purple",
    "orange",
    "gold",
    "silver",
  ],
  style: ["casual", "formal", "sporty", "streetwear"],
  season: BO1_SEASON_CHOICES,
  pattern: ["solid", "striped", "checked", "floral", "polka_dot"],
  sleeve_length: ["sleeveless", "short", "long", "not_applicable"],
  closure: ["zipper", "buttons", "open_front", "pullover", "not_applicable"],
} as const

export const BO1_SLEEVE_CATEGORIES = new Set([
  "t_shirt",
  "shirt",
  "sweater",
  "sweatshirt",
  "jacket",
  "blazer",
  "coat",
  "dress",
])

export const BO1_CLOSURE_CATEGORIES = new Set([
  "shirt",
  "sweater",
  "sweatshirt",
  "jacket",
  "blazer",
  "coat",
  "dress",
])

export function bo1AyaNormalizeCategory(
  category: string | null | undefined,
): string {
  if (!category) return ""
  return category
    .toLowerCase()
    .trim()
    .replace(/[-\s]+/g, "_")
}

export function bo1AyaIsSleeveApplicable(
  category: string | null | undefined,
): boolean {
  if (!category) return false
  return BO1_SLEEVE_CATEGORIES.has(bo1AyaNormalizeCategory(category))
}

export function bo1AyaIsClosureApplicable(
  category: string | null | undefined,
): boolean {
  if (!category) return false
  return BO1_CLOSURE_CATEGORIES.has(bo1AyaNormalizeCategory(category))
}

/** Automatic suggestions only: manual values remain available in existing controls. */
export function bo1AyaAutomaticAttributeApplicable(key: string, category: string | null | undefined): boolean {
  const value = bo1AyaNormalizeCategory(category)
  const clothing = new Set(["t_shirt","shirt","sweater","sweatshirt","jacket","blazer","coat","trousers","jeans","skirt","dress","shorts"])
  if (key === "season") return clothing.has(value) || new Set(["shoes","bag","accessory","earrings","necklace","bracelet","ring","watch","sunglasses","hair_clip","headband","scrunchie"]).has(value)
  if (key === "style" || key === "pattern") return clothing.has(value) || value === "shoes" || value === "bag"
  if (key === "color") return !new Set(["perfume","face_cream","serum","mascara"]).has(value)
  return true
}

export function bo1AyaCategoryTop1(analysis: BO1AyaAnalysis): string {
  const matchCat = analysis.category_matches?.[0]?.category
  if (typeof matchCat === "string" && matchCat.trim()) {
    return matchCat.trim()
  }
  if (
    typeof analysis.predicted_category === "string" &&
    analysis.predicted_category.trim()
  ) {
    return analysis.predicted_category.trim()
  }
  return ""
}

export function bo1AyaAttributeTop1(
  analysis: BO1AyaAnalysis,
  key: Exclude<keyof BO1AyaReviewedAttributes, "category">,
  categoryContext?: string,
): string | null {
  const category = categoryContext ?? bo1AyaCategoryTop1(analysis)
  if (!bo1AyaAutomaticAttributeApplicable(key, category)) return null

  if (key === "sleeve_length") {
    if (
      analysis.attribute_suggestions?.sleeve_length?.method ===
        "not_applicable" ||
      !bo1AyaIsSleeveApplicable(category)
    ) {
      return "not_applicable"
    }
  }

  if (key === "closure") {
    if (
      analysis.attribute_suggestions?.closure?.method === "not_applicable" ||
      !bo1AyaIsClosureApplicable(category)
    ) {
      return "not_applicable"
    }
  }

  const suggestion = analysis.attribute_suggestions?.[key]
  if (!suggestion) return null

  if (suggestion.method === "not_applicable") {
    return null
  }

  // Never turn a backend season abstention into a prefilled Top-1 prediction.
  if (key === "season") return suggestion.predicted && (BO1_ATTRIBUTE_CHOICES.season as readonly string[]).includes(suggestion.predicted) ? suggestion.predicted : null

  const candidate =
    suggestion.matches?.[0]?.value ?? suggestion.predicted ?? null
  if (!candidate) return null

  const allowed = BO1_ATTRIBUTE_CHOICES[key] as readonly string[]
  if (allowed.includes(candidate)) {
    return candidate
  }

  // Reject out-of-vocabulary candidate: keep Unknown
  return null
}

// Prefills each field with the best Top-1 suggestion from CLIP when applicable and valid.
export function bo1AyaInitialAttributes(
  analysis: BO1AyaAnalysis,
): BO1AyaReviewedAttributes {
  // An abstention requires an actual human category choice. The genuine Top-1
  // remains available via bo1AyaCategoryTop1, not silently approved or hidden.
  const category = analysis.abstained ? "" : bo1AyaCategoryTop1(analysis)
  return {
    category,
    color: bo1AyaAttributeTop1(analysis, "color", category),
    style: bo1AyaAttributeTop1(analysis, "style", category),
    season: bo1AyaAttributeTop1(analysis, "season", category),
    pattern: bo1AyaAttributeTop1(analysis, "pattern", category),
    sleeve_length: bo1AyaAttributeTop1(analysis, "sleeve_length", category),
    closure: bo1AyaAttributeTop1(analysis, "closure", category),
  }
}

export function bo1AyaUncertainColor(analysis: BO1AyaAnalysis): string | null {
  const suggestion = analysis.attribute_suggestions?.color
  return suggestion && !suggestion.predicted
    ? (suggestion.matches[0]?.value ?? null)
    : null
}

export type BO1AttributeUncertaintyInfo = {
  key: keyof BO1AyaReviewedAttributes
  proposedValue: string | null
  currentValue: string | null
  isUncertain: boolean
  isApplicable: boolean
  backendValidated: boolean
  scoreMargin?: number
  warning?: string
}

export function bo1AyaGetUncertaintyMap(
  analysis: BO1AyaAnalysis,
  attributes: BO1AyaReviewedAttributes,
): Record<keyof BO1AyaReviewedAttributes, BO1AttributeUncertaintyInfo> {
  const categoryTop1 = bo1AyaCategoryTop1(analysis)
  const categoryUncertain = Boolean(
    analysis.ambiguous ||
      analysis.abstained ||
      (analysis.category_matches?.length > 1 &&
        analysis.category_matches[0].score -
          analysis.category_matches[1].score <
          0.05),
  )
  const categoryMargin =
    analysis.category_matches?.length > 1
      ? analysis.category_matches[0].score - analysis.category_matches[1].score
      : undefined

  const categoryInfo: BO1AttributeUncertaintyInfo = {
    key: "category",
    proposedValue: categoryTop1,
    currentValue: attributes.category,
    isUncertain: categoryUncertain && Boolean(attributes.category),
    isApplicable: true,
    backendValidated:
      !analysis.abstained &&
      !analysis.ambiguous &&
      analysis.predicted_category === attributes.category,
    scoreMargin: categoryMargin,
    warning: categoryUncertain ? "Suggested — please review" : undefined,
  }

  return {
    category: categoryInfo,
    color: getAttrInfo(
      "color",
      attributes.color,
      analysis,
      attributes.category,
    ),
    style: getAttrInfo(
      "style",
      attributes.style,
      analysis,
      attributes.category,
    ),
    season: getAttrInfo(
      "season",
      attributes.season,
      analysis,
      attributes.category,
    ),
    pattern: getAttrInfo(
      "pattern",
      attributes.pattern,
      analysis,
      attributes.category,
    ),
    sleeve_length: getAttrInfo(
      "sleeve_length",
      attributes.sleeve_length,
      analysis,
      attributes.category,
    ),
    closure: getAttrInfo(
      "closure",
      attributes.closure,
      analysis,
      attributes.category,
    ),
  }
}

function getAttrInfo(
  key: Exclude<keyof BO1AyaReviewedAttributes, "category">,
  currentValue: string | null,
  analysis: BO1AyaAnalysis,
  currentCategory: string,
): BO1AttributeUncertaintyInfo {
  const category = currentCategory || bo1AyaCategoryTop1(analysis)
  let isApplicable = true
  if (key === "sleeve_length") {
    isApplicable =
      analysis.attribute_suggestions?.sleeve_length?.method !==
        "not_applicable" && bo1AyaIsSleeveApplicable(category)
  } else if (key === "closure") {
    isApplicable =
      analysis.attribute_suggestions?.closure?.method !== "not_applicable" &&
      bo1AyaIsClosureApplicable(category)
  }

  if (!isApplicable) {
    return {
      key,
      proposedValue: "not_applicable",
      currentValue,
      isUncertain: false,
      isApplicable: false,
      backendValidated: true,
    }
  }

  const sug = analysis.attribute_suggestions?.[key]
  const proposedValue = bo1AyaAttributeTop1(analysis, key, category)

  if (!proposedValue) {
    return {
      key,
      proposedValue: null,
      currentValue,
      isUncertain: false,
      isApplicable: true,
      backendValidated: false,
    }
  }

  const backendValidated = Boolean(
    sug?.predicted === proposedValue && !sug?.ambiguous,
  )
  // An attribute is uncertain if the backend did not validate it and the current value is the AI proposal
  const isUncertain = !backendValidated && currentValue === proposedValue
  const scoreMargin = sug?.score_margin

  let warning: string | undefined
  if (isUncertain) {
    warning = "Suggested — please review"
    if (typeof scoreMargin === "number" && scoreMargin < 0.03) {
      warning = "Uncertain suggestion — please review"
    }
  }

  return {
    key,
    proposedValue,
    currentValue,
    isUncertain,
    isApplicable: true,
    backendValidated,
    scoreMargin,
    warning,
  }
}

export function bo1AyaHasUnconfirmedUncertainFields(
  analysis: BO1AyaAnalysis | null,
  attributes: BO1AyaReviewedAttributes,
  confirmedFields: Set<keyof BO1AyaReviewedAttributes>,
): boolean {
  if (!analysis) return false
  const map = bo1AyaGetUncertaintyMap(analysis, attributes)
  return (Object.keys(map) as (keyof BO1AyaReviewedAttributes)[]).some(
    (key) => map[key].isUncertain && !confirmedFields.has(key),
  )
}
