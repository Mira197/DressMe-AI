export const BO1_SEASON_CHOICES = [
  "spring", "summer", "autumn", "winter", "all_seasons",
  "spring+summer", "spring+autumn", "spring+winter", "summer+autumn", "summer+winter", "autumn+winter",
  "spring+summer+autumn", "spring+summer+winter", "spring+autumn+winter", "summer+autumn+winter",
] as const

export function bo1AyaSeasonLabel(value: string): string {
  return value === "all_seasons" ? "All Seasons" : value.split("+").map(part =>
    ["spring", "summer", "autumn", "winter"].includes(part) ? part[0].toUpperCase() + part.slice(1) : part,
  ).join(" + ")
}

export function bo1AyaSeasonMatches(
  itemSeason: string,
  selectedSeason: string,
): boolean {
  return (
    selectedSeason === "All" ||
    itemSeason === selectedSeason ||
    ((BO1_SEASON_CHOICES as readonly string[]).includes(itemSeason) &&
      (BO1_SEASON_CHOICES as readonly string[]).includes(selectedSeason) &&
      (selectedSeason === "all_seasons" ? itemSeason === "all_seasons" :
        selectedSeason.split("+").every(part => itemSeason === "all_seasons" || itemSeason.split("+").includes(part))))
  )
}
