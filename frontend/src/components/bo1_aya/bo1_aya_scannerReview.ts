import type { BO1AyaAnalysis, BO1AyaReviewedAttributes } from "../../types/bo1_aya_types"
import { BO1_ATTRIBUTE_CHOICES, bo1AyaGetUncertaintyMap, bo1AyaInitialAttributes } from "./bo1_aya_suggestionPolicy"

export type BO1AyaScannerAttribute = keyof BO1AyaReviewedAttributes
export const bo1AyaScannerCategories = [
  "t_shirt", "shirt", "sweater", "sweatshirt", "jacket", "blazer", "coat",
  "trousers", "jeans", "skirt", "dress", "shorts", "shoes", "bag", "accessory",
  "earrings", "necklace", "bracelet", "ring", "perfume", "lipstick", "lip_gloss",
  "makeup_palette", "mascara", "face_cream", "serum", "nail_polish", "watch",
  "sunglasses", "hair_clip", "headband", "scrunchie",
] as const
export const bo1AyaScannerAttributeLabels: Record<BO1AyaScannerAttribute, string> = {
  category: "Category", color: "Color", style: "Style", season: "Season",
  pattern: "Pattern", sleeve_length: "Sleeves", closure: "Closure",
}
const values: Record<string, string> = {
  t_shirt: "T-shirt", shirt: "Shirt", sweater: "Sweater", sweatshirt: "Sweat",
  jacket: "Jacket", blazer: "Blazer", coat: "Coat", trousers: "Trousers",
  jeans: "Jeans", skirt: "Skirt", dress: "Dress", shorts: "Shorts", shoes: "Shoes",
  bag: "Bag", accessory: "Accessory", black: "Black", white: "White", gray: "Gray",
  earrings: "Earrings", necklace: "Necklace", bracelet: "Bracelet", ring: "Ring",
  perfume: "Fragrance", lipstick: "Lipstick", lip_gloss: "Lip Gloss",
  makeup_palette: "Makeup Palette", mascara: "Mascara", face_cream: "Face Cream",
  serum: "Serum", nail_polish: "Nail Polish", watch: "Watch", sunglasses: "Sunglasses",
  hair_clip: "Hair Clip", headband: "Headband", scrunchie: "Scrunchie",
  gold: "Gold Tone", silver: "Silver Tone",
  blue: "Blue", red: "Red", beige: "Beige", brown: "Brown", green: "Green",
  pink: "Pink", yellow: "Yellow", purple: "Purple", orange: "Orange",
  casual: "Casual", formal: "Formal", sporty: "Sporty", streetwear: "Urbain",
  spring: "Spring", summer: "Summer", autumn: "Autumn", winter: "Winter",
  all_seasons: "All Seasons", solid: "Solid", striped: "Striped", checked: "Checked",
  floral: "Floral", polka_dot: "Polka Dot", sleeveless: "Sleeveless", short: "Courtes",
  long: "Longues", zipper: "Zipper", buttons: "Buttons", open_front: "Ouverte",
  pullover: "Pull-on", not_applicable: "Not applicable",
}
export function bo1AyaScannerValueLabel(value: string | null) {
  if (value?.includes("+")) return value.split("+").map(part => values[part] ?? "Unknown").join(" + ")
  return value ? values[value] ?? "Value not recognized" : "Unknown"
}
export function bo1AyaScannerValidValue(key: BO1AyaScannerAttribute, value: string | null) {
  const choices: readonly string[] = key === "category" ? bo1AyaScannerCategories : BO1_ATTRIBUTE_CHOICES[key]
  return Boolean(value && value !== "not_applicable" && choices.includes(value))
}

/** UI-only review state. Never rewrites model suggestions or persisted provenance. */
export function bo1AyaScannerReviewSummary(
  analysis: BO1AyaAnalysis,
  attributes: BO1AyaReviewedAttributes,
  confirmed: ReadonlySet<BO1AyaScannerAttribute>,
) {
  const map = bo1AyaGetUncertaintyMap(analysis, attributes)
  const initial = bo1AyaInitialAttributes(analysis)
  const keys = Object.keys(map) as BO1AyaScannerAttribute[]
  const fields = Object.fromEntries(keys.map(key => {
    const valid = bo1AyaScannerValidValue(key, attributes[key])
    const state = !map[key].isApplicable ? "not_applicable"
      : !valid ? "unknown"
      : confirmed.has(key) ? attributes[key] !== initial[key] ? "corrected" : "confirmed"
      : map[key].isUncertain ? "pending" : "predicted"
    return [key, state]
  })) as Record<BO1AyaScannerAttribute, "not_applicable" | "unknown" | "corrected" | "confirmed" | "pending" | "predicted">
  const reviewable = keys.filter(key => fields[key] === "pending")
  const confirmable = keys.filter(key => ["pending", "predicted"].includes(fields[key]) && attributes[key] === initial[key])
  const valued = keys.filter(key => bo1AyaScannerValidValue(key, attributes[key])).length
  const reviewed = keys.filter(key => fields[key] === "corrected" || fields[key] === "confirmed").length
  const total = keys.filter(key => fields[key] !== "not_applicable").length
  return { fields, reviewable, confirmable, valued, reviewed, total, unknown: keys.filter(key => fields[key] === "unknown").length,
    optionalUnknown: keys.filter(key => key !== "category" && fields[key] === "unknown").length }
}

/** One explicit action, one draft only; selection is deliberately revoked. No I/O. */
export function bo1AyaScannerValidateSuggestions(
  analysis: BO1AyaAnalysis,
  attributes: BO1AyaReviewedAttributes,
  confirmedFields: ReadonlySet<BO1AyaScannerAttribute>,
  status: string,
  now: number,
) {
  const confirmed = new Set(confirmedFields)
  const live = status === "ready" && (!analysis.expires_at || Date.parse(analysis.expires_at) > now)
  if (live) {
    for (const key of bo1AyaScannerReviewSummary(analysis, attributes, confirmed).confirmable) confirmed.add(key)
  }
  return { confirmed, selected: false }
}

export function bo1AyaScannerAnalysisProgress(statuses: readonly string[]) {
  const completed = statuses.filter(status => status !== "queued" && status !== "analyzing").length
  return { completed, total: statuses.length }
}

/** Why this item cannot yet be submitted; optional Unknown values never block. */
export function bo1AyaScannerBlockingReason(status: string, category: string, pending: readonly BO1AyaScannerAttribute[], expired: boolean, selected: boolean): string | null {
  if (expired || status === "expired") return "This analysis expired. Analyze the photo again."
  if (status === "queued" || status === "analyzing") return "Wait for photo analysis to finish."
  if (status === "analysis_error") return "Photo analysis failed. Analyze the photo again."
  if (status === "ignored") return "This item is skipped. Restore it to review and add it."
  if (status !== "ready") return "This item is not ready to add. Check its status."
  if (!category.trim()) return "Choose a Category (required)."
  if (pending.length) return `Confirm or correct ${pending.map(key => bo1AyaScannerAttributeLabels[key]).join(", ")}. Optional values can be set to Unknown instead.`
  if (!selected) return 'Tick "I have reviewed this item and want to add it" to enable Add Reviewed Items.'
  return null
}
