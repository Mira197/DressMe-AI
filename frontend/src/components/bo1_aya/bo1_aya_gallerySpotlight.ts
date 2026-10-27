import type {
  BO1AyaGallerySelection,
  BO1AyaGarment,
} from "../../types/bo1_aya_types"

export type BO1AyaGallerySpotlightState = {
  sessionId: string
  requestId: string
  status: "searching" | "settled"
  selection: BO1AyaGallerySelection | null
}

export function bo1AyaStartGallerySpotlight(
  sessionId: string,
  requestId: string,
): BO1AyaGallerySpotlightState {
  return { sessionId, requestId, status: "searching", selection: null }
}

export function bo1AyaResolveGallerySpotlight(
  current: BO1AyaGallerySpotlightState | null,
  sessionId: string,
  requestId: string,
  selection: BO1AyaGallerySelection | null,
): BO1AyaGallerySpotlightState | null {
  if (
    !current ||
    current.sessionId !== sessionId ||
    current.requestId !== requestId ||
    current.status !== "searching"
  )
    return current
  if (selection === null) return null
  return { ...current, status: "settled", selection }
}

export function bo1AyaGallerySpotlightCounts(
  selection: BO1AyaGallerySelection,
  garments: readonly BO1AyaGarment[],
  visibleGarments: readonly BO1AyaGarment[],
): {
  presentCount: number
  visibleCount: number
  missingCount: number
  hiddenCount: number
} {
  const resultIds = new Set(selection.garment_ids)
  const presentIds = new Set(
    garments
      .filter((garment) => resultIds.has(garment.metadata.garment_id))
      .map((garment) => garment.metadata.garment_id),
  )
  const visibleIds = new Set(
    visibleGarments
      .filter((garment) => presentIds.has(garment.metadata.garment_id))
      .map((garment) => garment.metadata.garment_id),
  )
  return {
    presentCount: presentIds.size,
    visibleCount: visibleIds.size,
    missingCount: Math.max(0, selection.match_count - presentIds.size),
    hiddenCount: Math.max(0, presentIds.size - visibleIds.size),
  }
}
