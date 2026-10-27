import type { BO1AyaReviewedAttributes } from "../../types/bo1_aya_types"

export const BO1_AYA_SCANNER_MAX_FILE_BYTES = 25 * 1024 * 1024
export const BO1_AYA_SCANNER_CONCURRENCY = 2

export type BO1AyaScannerFile = Pick<File, "name" | "type" | "size">

export function bo1AyaValidateScannerFile(
  file: BO1AyaScannerFile,
): string | null {
  const allowed = new Map([
    ["image/jpeg", [".jpg", ".jpeg"]],
    ["image/png", [".png"]],
    ["image/webp", [".webp"]],
  ])
  const extensions = allowed.get(file.type)
  if (
    !extensions ||
    !extensions.some((extension) => file.name.toLowerCase().endsWith(extension))
  ) {
    return "Choisissez une image JPG, PNG ou WEBP valide."
  }
  if (file.size <= 0) return "Le fichier image est vide."
  if (file.size > BO1_AYA_SCANNER_MAX_FILE_BYTES)
    return "L’image dépasse la limite de 25 Mo."
  return null
}

/** Run independent jobs with a fixed ceiling and preserve input/result order. */
export async function bo1AyaRunLimited<T>(
  jobs: readonly (() => Promise<T>)[],
  limit: number,
): Promise<T[]> {
  if (!Number.isInteger(limit) || limit < 1)
    throw new RangeError("limit must be a positive integer")
  const results = new Array<T>(jobs.length)
  let cursor = 0
  const workers = Array.from(
    { length: Math.min(limit, jobs.length) },
    async () => {
      while (cursor < jobs.length) {
        const index = cursor++
        results[index] = await jobs[index]()
      }
    },
  )
  await Promise.all(workers)
  return results
}

export function bo1AyaScannerCanConfirm(
  status: string,
  selected: boolean,
  category: string,
  uncertainFields: readonly string[],
  expired: boolean,
): boolean {
  return selected && bo1AyaScannerCanSelect(status, category, uncertainFields, expired)
}

/** Review eligibility must not depend on an already checked selection box. */
export function bo1AyaScannerCanSelect(
  status: string,
  category: string,
  uncertainFields: readonly string[],
  expired: boolean,
): boolean {
  return (
    status === "ready" &&
    category.trim().length > 0 &&
    uncertainFields.length === 0 &&
    !expired
  )
}

/** An explicit click validates the displayed value, even if it did not change. */
export function bo1AyaScannerReviewAttributes(
  previous: BO1AyaReviewedAttributes,
  attributes: BO1AyaReviewedAttributes,
  confirmedFields: ReadonlySet<keyof BO1AyaReviewedAttributes>,
  reviewedKey: keyof BO1AyaReviewedAttributes,
) {
  const confirmed = new Set(confirmedFields)
  // Category edits can replace dependent suggestions; their old approval is invalid.
  for (const key of Object.keys(attributes) as (keyof BO1AyaReviewedAttributes)[]) {
    if (attributes[key] !== previous[key]) confirmed.delete(key)
  }
  confirmed.add(reviewedKey)
  return { attributes, confirmed, selected: false }
}

export function bo1AyaScannerRequestIsCurrent(
  active: boolean,
  requestToken: number,
  latestToken: number,
): boolean {
  return active && requestToken === latestToken
}

export function bo1AyaRelationLabel(relation: string): string {
  switch (relation) {
    case "probable_duplicate":
      return "Doublon probable (heuristique)"
    case "very_similar":
      return "Article très similaire"
    case "distinct":
      return "Visuellement distinct"
    default:
      return "Comparaison incertaine"
  }
}
