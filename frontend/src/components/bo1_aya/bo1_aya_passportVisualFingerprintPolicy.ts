import type { BO1AyaDuplicateRadarCandidate } from "../../types/bo1_aya_types"
import { bo1AyaMaskPassportIds, bo1AyaTranslateAttributeValue } from "./bo1_aya_passportPolicy"

const uuidPattern = /^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$/i
const uuidMaskRegex = /\b[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}\b/gi

export const BO1_AYA_FINGERPRINT_DISCLAIMER =
  "La similarité CLIP mesure une proximité visuelle. Elle ne prouve pas que deux vêtements sont identiques."

export const bo1AyaFingerprintRelationLabels: Record<string, string> = {
  probable_duplicate: "Doublon visuel probable · à vérifier",
  very_similar: "Très similaire",
  distinct: "Distinct",
  uncertain: "Similarité incertaine",
}

export function bo1AyaFingerprintRelationLabel(relation: string): string {
  return bo1AyaFingerprintRelationLabels[relation] ?? "Relation non qualifiée"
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
    return "La recherche est indisponible pour cette pièce : son indexation est incomplète ou son vecteur est absent."
  }
  if (status === 503) {
    return "Le service vectoriel Qdrant est temporairement indisponible."
  }
  if (status === 404) {
    return "Ce vêtement n’a pas été retrouvé dans le dressing actif."
  }
  if (status === 0) {
    return "Connexion à l’API BO1 impossible. Vérifiez que le service local est démarré."
  }
  return "Impossible de charger les voisins visuels de cette pièce."
}

export function bo1AyaFingerprintCandidateLabel(garment: {
  category: string
  color: string | null
}): string {
  const cat = bo1AyaTranslateAttributeValue(garment.category?.trim() || "Vêtement")
  const rawColor = garment.color?.trim()
  const col = rawColor && rawColor.toLowerCase() !== "unknown" && rawColor.toLowerCase() !== "not_applicable"
    ? bo1AyaTranslateAttributeValue(rawColor)
    : ""
  const raw = col ? `${cat} · ${col}` : cat
  return raw.replace(uuidMaskRegex, "[identifiant masqué]")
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
  return `Catégorie différente (${cleaned}) : la proximité visuelle ne démontre pas l'identité.`
}

export function bo1AyaFingerprintTranslateReason(reason: string): string {
  if (typeof reason !== "string") return ""
  let text = reason.trim()
  const attributes: Record<string, string> = {
    category: "catégorie", color: "couleur", style: "style", season: "saison",
    pattern: "motif", sleeve_length: "longueur des manches", closure: "fermeture",
  }
  const attributeList = (list: string) => list.split(",").map((value) => attributes[value.trim()] ?? value.trim()).join(", ")
  text = text.replace(
    /CLIP cosine similarity is a visual-neighbour signal, not proof of identity\./gi,
    "La similarité cosinus CLIP est un signal de voisinage visuel, pas une preuve d'identité.",
  )
  text = text.replace(
    /Confirmed metadata conflicts:\s*([^.]+)\./gi,
    (_, attrs) => `Conflits de métadonnées confirmées : ${attributeList(attrs)}.`,
  )
  text = text.replace(
    /Unconfirmed attribute differences \(not decisive\):\s*([^.]+)\./gi,
    (_, attrs) => `Différences d'attributs non confirmées (non décisives) : ${attributeList(attrs)}.`,
  )
  text = text.replace(
    /Cosine score is below the provisional very-similar heuristic\./gi,
    "Le score cosinus est inférieur au seuil heuristique provisoire de grande similarité.",
  )
  text = text.replace(
    /High visual similarity and at least two matching confirmed attributes, including category\./gi,
    "Forte similarité visuelle et au moins deux attributs confirmés concordants, dont la catégorie.",
  )
  text = text.replace(
    /High visual similarity, but confirmed metadata is insufficient for a probable-duplicate label\./gi,
    "Forte similarité visuelle, mais les métadonnées confirmées sont insuffisantes pour qualifier un doublon probable.",
  )
  text = text.replace(
    /Visual similarity exceeds the provisional neighbour heuristic; identity remains unverified\./gi,
    "La similarité visuelle dépasse le seuil heuristique de voisinage ; l'identité reste non vérifiée.",
  )
  text = text.replace(
    /Visual similarity is elevated, but category metadata is unavailable\./gi,
    "La similarité visuelle est élevée, mais les métadonnées de catégorie sont indisponibles.",
  )
  text = text.replace(
    /Candidates are advisory visual neighbours, not proven duplicates\./gi,
    "Les candidats sont des voisins visuels à titre indicatif, pas des doublons avérés.",
  )
  text = text.replace(
    /Cosine similarity is a visual-neighbour score, not a probability\./gi,
    "La similarité cosinus est un score de proximité visuelle, pas une probabilité.",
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

