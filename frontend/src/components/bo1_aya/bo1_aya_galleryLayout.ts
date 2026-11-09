export type BO1AyaGalleryGarment = {
  metadata: { garment_id: string; category: string }
}

export type BO1AyaGalleryGroup<T> = { category: string; garments: T[] }

/** Stable grouping from API data; no decorative or synthetic garments. */
export function bo1AyaGroupGarments<T extends BO1AyaGalleryGarment>(
  garments: readonly T[],
): BO1AyaGalleryGroup<T>[] {
  const groups = new Map<string, T[]>()
  for (const garment of garments) {
    const category = garment.metadata.category.trim() || "Uncategorized"
    const group = groups.get(category) ?? []
    group.push(garment)
    groups.set(category, group)
  }
  return [...groups]
    .sort(([left], [right]) => left.localeCompare(right))
    .map(([category, items]) => ({
      category,
      garments: items,
    }))
}

/** Bounded pseudo-3D pose, independent from array size and safe for CSS variables. */
export function bo1AyaGalleryPose(index: number, focusIndex: number) {
  const distance = Math.min(Math.abs(index - focusIndex), 3)
  const side = index < focusIndex ? -1 : index > focusIndex ? 1 : 0
  return {
    rotateY: side * Math.min(7 + distance * 5, 22),
    translateY: distance * 9,
    scale: 1 - distance * 0.055,
    depth: distance === 0 ? 0 : -distance * 45,
  }
}
