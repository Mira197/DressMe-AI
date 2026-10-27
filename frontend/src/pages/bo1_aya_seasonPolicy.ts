export function bo1AyaSeasonLabel(value: string): string {
  return value === "all_seasons" ? "All Seasons / Toutes saisons" : value
}

export function bo1AyaSeasonMatches(
  itemSeason: string,
  selectedSeason: string,
): boolean {
  return (
    selectedSeason === "All" ||
    itemSeason === selectedSeason ||
    (itemSeason === "all_seasons" &&
      ["spring", "summer", "autumn", "winter"].includes(selectedSeason))
  )
}
