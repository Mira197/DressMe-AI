import type { BO1AyaDuplicateRadarCandidate } from "../../types/bo1_aya_types"
import { bo1AyaMaskPassportIds, bo1AyaTranslateAttributeValue } from "./bo1_aya_passportPolicy"

const uuidPattern = /^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$/i
const uuidMaskRegex = /\b[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}\b/gi

export const BO1_AYA_FINGERPRINT_DISCLAIMER =
  "Visual similarity does not prove that two items are identical."

export const bo1AyaFingerprintRelationLabels: Record<string, string> = {
  probable_duplicate: "Possible duplicate · please review",
  very_similar: "Very similar",
  distinct: "Distinct",
  uncertain: "Uncertain match",
}

export function bo1AyaFingerprintRelationLabel(relation: string): string {
  return bo1AyaFingerprintRelationLabels[relation] ?? "Match not assessed"
}

/** Formats only verified numeric cosine similarity; never converts to a probability or percentage. */
export function bo1AyaFingerprintFormatScore(score: unknown): string | null {
  if (typeof score !== "number" || !Number.isFinite(score) || score < -1 || score > 1) {
    return null
  }
  return score.toFixed(3)
}

export function bo1AyaFingerprintErrorMessage(status: number): string {
  if (status === 409) {
    return "This item is not ready for visual search yet."
  }
  if (status === 503) {
    return "Visual search is temporarily unavailable."
  }
  if (status === 404) {
    return "This item could not be found in your current wardrobe."
  }
  if (status === 0) {
    return "We could not connect. Please try again when the service is available."
  }
  return "We could not load similar items for this piece."
}

export function bo1AyaFingerprintCandidateLabel(garment: {
  category: string
  color: string | null
}): string {
  const cat = bo1AyaTranslateAttributeValue(garment.category?.trim() || "Item ")
  const rawColor = garment.color?.trim()
  const col = rawColor && rawColor.toLowerCase() !== "unknown" && rawColor.toLowerCase() !== "not_applicable"
    ? bo1AyaTranslateAttributeValue(rawColor)
    : ""
  const raw = col ? `${cat} · ${col}` : cat
  return raw.replace(uuidMaskRegex, "[reference hidden]")
}

export function bo1AyaFingerprintSafeImagePath(garmentId: string): string | null {
  if (!uuidPattern.test(garmentId)) return null
  return `/api/bo1-aya/garments/${garmentId.toLowerCase()}/image`
}

export function bo1AyaFingerprintCategoryNotice(
  sameCategory: boolean,
  candidateCategory: string,
): string | null {
  if (sameCategory) return null
  const cleaned = bo1AyaTranslateAttributeValue(candidateCategory)
  return `Different category (${cleaned}): looking alike does not make these the same item.`
}

export function bo1AyaFingerprintTranslateReason(reason: string): string {
  if (typeof reason !== "string") return ""
  let text = reason.trim()
  const attributes: Record<string, string> = {
    category: "category", color: "color", style: "style", season: "season",
    pattern: "pattern", sleeve_length: "sleeve length", closure: "closure",
  }
  const attributeList = (list: string) => list.split(",").map((value) => attributes[value.trim()] ?? value.trim()).join(", ")
  text = text.replace(
    /CLIP cosine similarity is a visual-neighbour signal, not proof of identity\./gi,
    "Visual similarity is a guide, not proof of identity.",
  )
  text = text.replace(
    /Confirmed metadata conflicts:\s*([^.]+)\./gi,
    (_, attrs) => `Confirmed details differ: ${attributeList(attrs)}.`,
  )
  text = text.replace(
    /Unconfirmed attribute differences \(not decisive\):\s*([^.]+)\./gi,
    (_, attrs) => `Unconfirmed details differ: ${attributeList(attrs)}.`,
  )
  text = text.replace(
    /Cosine score is below the provisional very-similar heuristic\./gi,
    "The visual match is below the current similarity guideline.",
  )
  text = text.replace(
    /High visual similarity and at least two matching confirmed attributes, including category\./gi,
    "Strong visual match with at least two matching confirmed details, including category.",
  )
  text = text.replace(
    /High visual similarity, but confirmed metadata is insufficient for a probable-duplicate label\./gi,
    "Strong visual match, but not enough confirmed details to suggest a likely duplicate.",
  )
  text = text.replace(
    /Visual similarity exceeds the provisional neighbour heuristic; identity remains unverified\./gi,
    "These items look similar, but their identity has not been verified.",
  )
  text = text.replace(
    /Visual similarity is elevated, but category metadata is unavailable\./gi,
    "Strong visual match, but category information is unavailable.",
  )
  text = text.replace(
    /Candidates are advisory visual neighbours, not proven duplicates\./gi,
    "These are suggested matches, not confirmed duplicates.",
  )
  text = text.replace(
    /Cosine similarity is a visual-neighbour score, not a probability\./gi,
    "A visual match score measures resemblance, not certainty.",
  )
  return bo1AyaMaskPassportIds(text)
}

export function bo1AyaFingerprintValidateCandidate(candidate: unknown): candidate is BO1AyaDuplicateRadarCandidate {
  if (!candidate || typeof candidate !== "object" || Array.isArray(candidate)) return false
  const c = candidate as Record<string, unknown>
  if (!c.garment || typeof c.garment !== "object") return false
  const g = c.garment as Record<string, unknown>
  if (typeof g.garment_id !== "string" || !uuidPattern.test(g.garment_id)) return false
  if (typeof g.category !== "string" || !g.category.trim()) return false
  if (typeof c.visual_similarity !== "number" || !Number.isFinite(c.visual_similarity)) return false
  if (typeof c.same_category !== "boolean") return false
  if (typeof c.relation !== "string") return false
  return true
}

