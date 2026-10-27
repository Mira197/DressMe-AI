import type {
  BO1AyaDuplicateRadarCandidate,
  BO1AyaGarment,
} from "../../types/bo1_aya_types"

export type BO1AyaRadarPoint = { x: number; y: number }

export function bo1AyaRadarSourceMatchesCurrent(
  source: BO1AyaGarment,
  current: BO1AyaGarment,
): boolean {
  return (
    source.metadata.garment_id.toLowerCase() ===
      current.metadata.garment_id.toLowerCase() &&
    source.updated_at === current.updated_at &&
    current.indexing_status === "indexed"
  )
}

/** Stable constellation geometry for actual backend neighbors; it creates no edges or scores. */
export function bo1AyaDuplicateRadarPositions(
  count: number,
): BO1AyaRadarPoint[] {
  if (!Number.isInteger(count) || count < 0) return []
  if (count === 0) return []
  if (count === 1) return [{ x: 83, y: 50 }]
  const start = -90
  return Array.from({ length: count }, (_, index) => {
    const angle = ((start + (360 * index) / count) * Math.PI) / 180
    return {
      x: Math.round(50 + 34 * Math.cos(angle)),
      y: Math.round(50 + 34 * Math.sin(angle)),
    }
  })
}

/** Reject a radar hit if its confirmed metadata changed after the search completed. */
export function bo1AyaRadarCandidateMatchesGarment(
  candidate: BO1AyaDuplicateRadarCandidate,
  current: BO1AyaGarment,
): boolean {
  const fields = [
    "category",
    "color",
    "style",
    "season",
    "pattern",
    "sleeve_length",
    "closure",
  ] as const
  if (
    current.indexing_status !== "indexed" ||
    candidate.garment.garment_id.toLowerCase() !==
      current.metadata.garment_id.toLowerCase()
  )
    return false
  if (
    fields.some((field) => candidate.garment[field] !== current.metadata[field])
  )
    return false
  const expected = candidate.garment.attribute_provenance
  const actual = current.metadata.attribute_provenance
  const keys = new Set([...Object.keys(expected), ...Object.keys(actual)])
  return [...keys].every((key) => expected[key] === actual[key])
}

export function bo1AyaRadarRequestIsCurrent(
  requestSourceId: string,
  activeSourceId: string | null,
  requestVersion: number,
  activeVersion: number,
): boolean {
  return activeSourceId === requestSourceId && requestVersion === activeVersion
}

export function bo1AyaRadarErrorMessage(status: number): string {
  if (status === 404)
    return "L’API BO1 ne retrouve pas ce vêtement dans le dressing actif. Actualisez la galerie ; s’il reste visible, vérifiez que la page et l’API utilisent le même serveur BO1."
  if (status === 409)
    return "Ce vêtement n’est pas encore indexé pour le Duplicate Radar."
  if (status === 503)
    return "Le service de similarité est temporairement indisponible. Réessayez plus tard."
  if (status === 0)
    return "Impossible de joindre l’API BO1. Vérifiez que le service local est démarré."
  return "Le Duplicate Radar n’a pas pu charger des résultats vérifiés. Réessayez."
}
