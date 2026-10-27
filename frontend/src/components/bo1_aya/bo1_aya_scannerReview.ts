import type { BO1AyaAnalysis, BO1AyaReviewedAttributes } from "../../types/bo1_aya_types"
import { BO1_ATTRIBUTE_CHOICES, bo1AyaGetUncertaintyMap, bo1AyaInitialAttributes } from "./bo1_aya_suggestionPolicy"

export type BO1AyaScannerAttribute = keyof BO1AyaReviewedAttributes
export const bo1AyaScannerCategories = [
  "t_shirt", "shirt", "sweater", "sweatshirt", "jacket", "blazer", "coat",
  "trousers", "jeans", "skirt", "dress", "shorts", "shoes", "bag", "accessory",
] as const
export const bo1AyaScannerAttributeLabels: Record<BO1AyaScannerAttribute, string> = {
  category: "Catégorie", color: "Couleur", style: "Style", season: "Saison",
  pattern: "Motif", sleeve_length: "Manches", closure: "Fermeture",
}
const values: Record<string, string> = {
  t_shirt: "T-shirt", shirt: "Chemise", sweater: "Pull", sweatshirt: "Sweat",
  jacket: "Veste", blazer: "Blazer", coat: "Manteau", trousers: "Pantalon",
  jeans: "Jean", skirt: "Jupe", dress: "Robe", shorts: "Short", shoes: "Chaussures",
  bag: "Sac", accessory: "Accessoire", black: "Noir", white: "Blanc", gray: "Gris",
  blue: "Bleu", red: "Rouge", beige: "Beige", brown: "Marron", green: "Vert",
  pink: "Rose", yellow: "Jaune", purple: "Violet", orange: "Orange",
  casual: "Décontracté", formal: "Habillé", sporty: "Sportif", streetwear: "Urbain",
  spring: "Printemps", summer: "Été", autumn: "Automne", winter: "Hiver",
  all_seasons: "Toutes saisons", solid: "Uni", striped: "Rayé", checked: "À carreaux",
  floral: "Fleuri", polka_dot: "À pois", sleeveless: "Sans manches", short: "Courtes",
  long: "Longues", zipper: "Fermeture éclair", buttons: "Boutons", open_front: "Ouverte",
  pullover: "À enfiler", not_applicable: "Sans objet",
}
export function bo1AyaScannerValueLabel(value: string | null) {
  return value ? values[value] ?? "Valeur non reconnue" : "Inconnu"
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
  const reviewed = keys.filter(key => fields[key] === "corrected" || fields[key] === "confirmed").length
  const total = keys.filter(key => fields[key] !== "not_applicable").length
  return { fields, reviewable, reviewed, total, unknown: keys.filter(key => fields[key] === "unknown").length }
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
    for (const key of bo1AyaScannerReviewSummary(analysis, attributes, confirmed).reviewable) confirmed.add(key)
  }
  return { confirmed, selected: false }
}

export function bo1AyaScannerAnalysisProgress(statuses: readonly string[]) {
  const completed = statuses.filter(status => status !== "queued" && status !== "analyzing").length
  return { completed, total: statuses.length }
}
