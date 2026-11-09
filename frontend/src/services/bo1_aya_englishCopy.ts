/** Customer copy only. Never changes server statuses, identifiers or metadata. */
export const englishCopy = {
  studio: {
    create: "Create My 3D Item",
    preview: "Your 3D Preview",
    sample: "Sample 3D Preview",
    download: "Download 3D Model",
    journey: "Upload a Photo → Create Your 3D Item → Explore in 3D → Save or Download",
    limitation: "Your 3D preview is created from one photo. Some details on the sides and back may be estimated.",
  },
  retry: "Please try again.",
  unavailable: "This service is temporarily unavailable. Please try again later.",
} as const

export function englishError(status: number, detail?: string): string {
  if (status === 0) return "We could not connect. Check your connection and try again."
  if (status === 401 || status === 403) return "You do not have access to this action. Please check your session."
  if (status === 404) return "We could not find this item or request. Refresh and try again."
  if (status === 409) {
    const reason = typeof detail === "string" ? detail.toLowerCase() : ""
    if (reason.includes("deleted garment"))
      return "This item was deleted earlier and is being added back to your wardrobe."
    if (reason.includes("pending") && reason.includes("review"))
      return "This item already has a review in progress. Finish it or wait for it to expire before trying again."
    if (
      reason.includes("already exists") ||
      reason.includes("different garment data") ||
      reason.includes("active garment already exists")
    )
      return "This item is already in your wardrobe. No duplicate was created."
    return "This item or request has changed. Check its current status before trying again."
  }
  if (status === 410) return "This request has expired. Please start a new review."
  if (status === 413) return "This image is too large. Choose a file under 25 MB."
  if (status === 415) return "Choose a JPEG, PNG, or WEBP image."
  if (status === 400 || status === 422) return "Some details could not be accepted. Review your choices and any required confirmations."
  if (status === 429) return "There are too many requests right now. Please wait before trying again."
  return englishCopy.unavailable
}

/** A safety boundary, not a machine translator. Unknown foreign-language server
 * prose gets an honest fallback; no facts, numbers or approval are invented. */
export function customerText(value: string | null | undefined, fallback: string = englishCopy.unavailable): string {
  const french = /\b(?:votre|vous|aucun|aucune|veuillez|vêtement|vêtements|pièce|pièces|chargement|impossible|erreur|réessayez|confirmer|enregistré|enregistrée|suppression|dressing contient|je peux|j'ai|je suis|voici|souhaitez|cette|ces|une|dans|avec|pour|ajout|expirée|terminée)\b/i
  if (!value || french.test(value)) return fallback
  return value
    .replace(/TripoSR(?:\s+V[\w-]+)?/gi, "3D creation")
    .replace(/\b(?:V9-G|V9-X|V11|V7|V5|V9)\b/g, "")
    .replace(/\bGLB\b/g, "3D model")
    .replace(/\b(?:SQLite|Qdrant)\b/g, "wardrobe storage")
    .replace(/\bCLIP\b/g, "visual analysis")
    .replace(/\b(?:UV mapping|vertex colors|checkpoint|inference pipeline|inference)\b/gi, "preview details")
}

/** Explicit opt-in; never shown to a customer merely because Vite runs locally. */
export function developerCopyEnabled(): boolean {
  return typeof window !== "undefined" && Boolean(import.meta.env?.DEV) &&
    new URLSearchParams(window.location.search).get("developer") === "1"
}
