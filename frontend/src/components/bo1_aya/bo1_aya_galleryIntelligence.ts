/** Deterministic views of confirmed BO1 metadata. No image inference or synthetic garments. */
export type BO1AyaSmartGarment = {
  metadata: {
    garment_id: string
    category: string
    color: string | null
    season: string | null
  }
}

export type BO1AyaGalleryMode = "overview" | "color" | "season" | "category"
export type BO1AyaSmartGroup<T> = { key: string; garments: T[] }

export const BO1_AYA_CATEGORY_LABELS: Record<string, string> = {
  jacket: "Outerwear",
  coat: "Outerwear",
  blazer: "Outerwear",
  shirt: "Tops",
  top: "Tops",
  cardigan: "Tops",
  sweater: "Tops",
  trousers: "Bottoms",
  pants: "Bottoms",
  jeans: "Bottoms",
  skirt: "Bottoms",
  dress: "Dresses",
  shoes: "Shoes",
  sneakers: "Shoes",
  bag: "Accessories",
}

export const BO1_AYA_UI_CATEGORIES = [
  "Tops",
  "Bottoms",
  "Dresses",
  "Outerwear",
  "Shoes",
  "Accessories",
  "Other",
] as const
export const BO1_AYA_SEASONS = [
  "spring",
  "summer",
  "autumn",
  "winter",
  "all_seasons",
  "Unknown",
] as const

export function bo1AyaUniqueGarments<T extends BO1AyaSmartGarment>(
  garments: readonly T[],
): T[] {
  const seen = new Set<string>()
  return garments.filter((garment) => {
    const id = garment.metadata.garment_id
    if (seen.has(id)) return false
    seen.add(id)
    return true
  })
}

export function bo1AyaColorKey(garment: BO1AyaSmartGarment): string {
  return garment.metadata.color?.trim().toLowerCase() || "Unknown"
}

export function bo1AyaSeasonKey(garment: BO1AyaSmartGarment): string {
  const season = garment.metadata.season?.trim().toLowerCase()
  return season && (BO1_AYA_SEASONS as readonly string[]).includes(season)
    ? season
    : "Unknown"
}

export function bo1AyaCategoryKey(garment: BO1AyaSmartGarment): string {
  const key = garment.metadata.category.trim().toLowerCase()
  const galleryOnly: Record<string, string> = {
    t_shirt: "Tops",
    sweatshirt: "Tops",
    shorts: "Bottoms",
    accessory: "Accessories",
  }
  return BO1_AYA_CATEGORY_LABELS[key] || galleryOnly[key] || "Other"
}

export function bo1AyaSeasonCompatible(
  garment: BO1AyaSmartGarment,
  selectedSeason: string,
): boolean {
  const season = bo1AyaSeasonKey(garment)
  return (
    season === selectedSeason ||
    (season === "all_seasons" &&
      ["spring", "summer", "autumn", "winter"].includes(selectedSeason))
  )
}

export function bo1AyaSmartGroups<T extends BO1AyaSmartGarment>(
  garments: readonly T[],
  mode: Exclude<BO1AyaGalleryMode, "overview">,
): BO1AyaSmartGroup<T>[] {
  const unique = bo1AyaUniqueGarments(garments)
  const keyFor =
    mode === "color"
      ? bo1AyaColorKey
      : mode === "season"
        ? bo1AyaSeasonKey
        : bo1AyaCategoryKey
  const groups = new Map<string, T[]>()
  for (const garment of unique) {
    const key = keyFor(garment)
    const group = groups.get(key) ?? []
    group.push(garment)
    groups.set(key, group)
  }
  const order: readonly string[] | null =
    mode === "season"
      ? BO1_AYA_SEASONS
      : mode === "category"
        ? BO1_AYA_UI_CATEGORIES
        : null
  return [...groups]
    .sort(([left], [right]) =>
      order
        ? order.indexOf(left) - order.indexOf(right)
        : left === "Unknown"
          ? 1
          : right === "Unknown"
            ? -1
            : left.localeCompare(right),
    )
    .map(([key, items]) => ({ key, garments: items }))
}

export function bo1AyaVisibleGarments<T extends BO1AyaSmartGarment>(
  garments: readonly T[],
  mode: BO1AyaGalleryMode,
  activeGroup: string | null,
): T[] {
  const unique = bo1AyaUniqueGarments(garments)
  if (mode === "overview" || activeGroup === null) return unique
  if (mode === "season")
    return unique.filter((garment) =>
      bo1AyaSeasonCompatible(garment, activeGroup),
    )
  const keyFor = mode === "color" ? bo1AyaColorKey : bo1AyaCategoryKey
  return unique.filter((garment) => keyFor(garment) === activeGroup)
}

export function bo1AyaSelectedGarment<T extends BO1AyaSmartGarment>(
  visible: readonly T[],
  requestedId: string | null,
): T | undefined {
  return (
    visible.find((garment) => garment.metadata.garment_id === requestedId) ??
    visible[0]
  )
}

export function bo1AyaColorTint(key: string): string {
  const tint: Record<string, string> = {
    black: "#e5dfe2",
    white: "#fffdf9",
    gray: "#e9e8eb",
    blue: "#e4ebf5",
    red: "#f5e1e2",
    beige: "#f4e9dc",
    brown: "#ebdfd7",
    green: "#e3ede4",
    pink: "#f7e6ed",
    yellow: "#f7f0dd",
    purple: "#ede5f2",
    orange: "#f7e9dd",
  }
  return tint[key] || "#f4e9e8"
}
