import type {
  BO1AyaInsightsAttribute,
  BO1AyaWardrobeInsights,
} from "../types/bo1_aya_types"

export const bo1AyaInsightsAttributes = [
  "category",
  "color",
  "season",
  "style",
  "pattern",
  "sleeve_length",
  "closure",
] as const
const seasons = new Set(["spring", "summer", "autumn", "winter"])
const statuses = new Set(["pending", "indexed", "failed"])
const isRecord = (value: unknown): value is Record<string, unknown> =>
  value !== null && typeof value === "object" && !Array.isArray(value)
const integer = (value: unknown): value is number =>
  typeof value === "number" && Number.isSafeInteger(value) && value >= 0
const rate = (value: unknown): value is number | null =>
  value === null ||
  (typeof value === "number" &&
    Number.isFinite(value) &&
    value >= 0 &&
    value <= 1)
const near = (a: number, b: number) => Math.abs(a - b) < 1e-9
const strings = (value: unknown): value is string[] =>
  Array.isArray(value) && value.every((item) => typeof item === "string")
const attributes = (value: unknown): value is BO1AyaInsightsAttribute[] =>
  strings(value) &&
  value.every((item) =>
    bo1AyaInsightsAttributes.includes(item as BO1AyaInsightsAttribute),
  )
const uuid = /^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$/i

/** Reject inconsistent server statistics rather than quietly repairing or inventing them. */
export function bo1AyaParseWardrobeInsights(
  value: unknown,
): BO1AyaWardrobeInsights | null {
  if (
    !isRecord(value) ||
    value.schema_version !== 1 ||
    !isRecord(value.dna) ||
    !isRecord(value.xray)
  )
    return null
  const { dna, xray } = value
  if (
    !integer(dna.total_unique) ||
    !isRecord(dna.distributions) ||
    !isRecord(dna.coverage) ||
    !integer(dna.all_seasons_count) ||
    !rate(dna.overall_completeness_rate) ||
    !isRecord(dna.most_represented) ||
    !strings(dna.most_represented.category) ||
    !strings(dna.most_represented.color) ||
    !(
      dna.selected_season === null || seasons.has(String(dna.selected_season))
    ) ||
    !(
      dna.compatible_with_selected_season === null ||
      integer(dna.compatible_with_selected_season)
    )
  )
    return null
  let allKnown = 0
  let allApplicable = 0
  for (const name of bo1AyaInsightsAttributes) {
    const distribution = dna.distributions[name]
    const coverage = dna.coverage[name]
    if (
      !isRecord(distribution) ||
      !isRecord(coverage) ||
      !integer(coverage.known) ||
      !integer(coverage.missing_or_unknown) ||
      !integer(coverage.not_applicable) ||
      !integer(coverage.applicable) ||
      !rate(coverage.completeness_rate)
    )
      return null
    if (
      coverage.known + coverage.missing_or_unknown + coverage.not_applicable !==
        dna.total_unique ||
      coverage.applicable !== dna.total_unique - coverage.not_applicable ||
      Object.entries(distribution).some(
        ([key, count]) => !key.trim() || !integer(count) || count === 0,
      ) ||
      Object.values(distribution).reduce<number>(
        (sum, count) => sum + (count as number),
        0,
      ) !== coverage.known ||
      (coverage.applicable === 0
        ? coverage.completeness_rate !== null
        : typeof coverage.completeness_rate !== "number" ||
          !near(
            coverage.completeness_rate,
            coverage.known / coverage.applicable,
          ))
    )
      return null
    allKnown += coverage.known
    allApplicable += coverage.applicable
  }
  const seasonCounts = dna.distributions.season as Record<string, number>
  if (
    dna.all_seasons_count !== (seasonCounts.all_seasons ?? 0) ||
    (allApplicable === 0
      ? dna.overall_completeness_rate !== null
      : typeof dna.overall_completeness_rate !== "number" ||
        !near(dna.overall_completeness_rate, allKnown / allApplicable))
  )
    return null
  if (
    dna.selected_season === null
      ? dna.compatible_with_selected_season !== null
      : dna.compatible_with_selected_season !==
        (seasonCounts[String(dna.selected_season)] ?? 0) + dna.all_seasons_count
  )
    return null
  for (const name of ["category", "color"] as const) {
    const counts = dna.distributions[name] as Record<string, number>
    const max = Math.max(0, ...Object.values(counts))
    const expected = Object.keys(counts)
      .filter((key) => counts[key] === max)
      .sort()
    if (JSON.stringify(dna.most_represented[name]) !== JSON.stringify(expected))
      return null
  }
  if (
    !Array.isArray(xray.garment_quality) ||
    !integer(xray.missing_attribute_garments) ||
    !integer(xray.predicted_attribute_garments) ||
    !integer(xray.non_indexed_garments) ||
    !isRecord(xray.indexing_counts) ||
    !Array.isArray(xray.descriptive_concentrations) ||
    xray.duplicate_candidates !== null ||
    !strings(xray.unavailable_information)
  )
    return null
  const indexing = xray.indexing_counts as Record<string, unknown>
  if (
    !["pending", "indexed", "failed"].every((status) =>
      integer(indexing[status]),
    ) ||
    Number(indexing.pending) +
      Number(indexing.indexed) +
      Number(indexing.failed) !==
      dna.total_unique ||
    xray.non_indexed_garments !==
      Number(indexing.pending) + Number(indexing.failed)
  )
    return null
  const ids = new Set<string>()
  let missingGarments = 0
  let predictedGarments = 0
  let qualityNonIndexed = 0
  for (const row of xray.garment_quality) {
    if (
      !isRecord(row) ||
      typeof row.garment_id !== "string" ||
      !uuid.test(row.garment_id) ||
      ids.has(row.garment_id.toLowerCase()) ||
      !attributes(row.missing_or_unknown) ||
      !attributes(row.predicted_to_verify) ||
      !statuses.has(String(row.indexing_status))
    )
      return null
    ids.add(row.garment_id.toLowerCase())
    if (row.missing_or_unknown.length) missingGarments++
    if (row.predicted_to_verify.length) predictedGarments++
    if (row.indexing_status !== "indexed") qualityNonIndexed++
    if (
      !row.missing_or_unknown.length &&
      !row.predicted_to_verify.length &&
      row.indexing_status === "indexed"
    )
      return null
  }
  if (
    ids.size > dna.total_unique ||
    missingGarments !== xray.missing_attribute_garments ||
    predictedGarments !== xray.predicted_attribute_garments ||
    qualityNonIndexed !== xray.non_indexed_garments
  )
    return null
  for (const row of xray.descriptive_concentrations) {
    if (
      !isRecord(row) ||
      (row.attribute !== "category" && row.attribute !== "color") ||
      typeof row.value !== "string" ||
      !integer(row.count) ||
      !integer(row.denominator) ||
      row.denominator < 5 ||
      !rate(row.share) ||
      row.calibrated !== false ||
      row.denominator !==
        (dna.coverage[row.attribute] as Record<string, unknown>).known ||
      row.count !==
        (dna.distributions[row.attribute] as Record<string, unknown>)[
          row.value
        ] ||
      typeof row.share !== "number" ||
      !near(row.share, row.count / row.denominator) ||
      row.share < 0.7
    )
      return null
  }
  return value as unknown as BO1AyaWardrobeInsights
}
