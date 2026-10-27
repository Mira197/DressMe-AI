import type { BO1AyaGarment } from "../../types/bo1_aya_types"

export const passportAttributes = [
  ["category", "Catégorie"],
  ["color", "Couleur"],
  ["style", "Style"],
  ["season", "Saison"],
  ["pattern", "Motif"],
  ["sleeve_length", "Longueur des manches"],
  ["closure", "Fermeture"],
] as const

export type PassportField = {
  key: typeof passportAttributes[number][0]
  label: string
  value: string
  state: "known" | "unknown" | "not_applicable"
  provenance: "confirmed" | "predicted" | "unrecorded"
}

const uuid =
  /\b[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}\b/gi
const uuidExact =
  /^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$/i

export const attributeValueTranslations: Record<string, string> = {
  // Catégories
  jacket: "Veste",
  coat: "Manteau",
  shirt: "Chemise",
  top: "Haut",
  t_shirt: "T-shirt",
  dress: "Robe",
  pants: "Pantalon",
  bottoms: "Bas",
  shoes: "Chaussures",
  accessories: "Accessoires",
  sweater: "Pull",
  cardigan: "Gilet",
  skirt: "Jupe",
  jeans: "Jean",
  outerwear: "Vêtements d'extérieur",
  sweatshirt: "Sweat-shirt",
  blazer: "Blazer",
  trousers: "Pantalon",
  shorts: "Short",
  bag: "Sac",
  accessory: "Accessoire",

  // Couleurs
  black: "Noir",
  white: "Blanc",
  blue: "Bleu",
  red: "Rouge",
  green: "Vert",
  grey: "Gris",
  gray: "Gris",
  yellow: "Jaune",
  brown: "Marron",
  beige: "Beige",
  pink: "Rose",
  purple: "Violet",
  orange: "Orange",
  multicolor: "Multicolore",

  // Saisons
  spring: "Printemps",
  summer: "Été",
  autumn: "Automne",
  winter: "Hiver",
  all_seasons: "Toutes saisons",

  // Fermetures
  zipper: "Fermeture éclair",
  buttons: "Boutons",
  snap: "Boutons-pression",
  drawstring: "Cordon de serrage",
  velcro: "Velcro",
  hook: "Agrafe",
  pullover: "À enfiler",
  none: "Aucune",
  open_front: "Ouvert sur le devant",

  // Longueur de manches
  long: "Manches longues",
  short: "Manches courtes",
  sleeveless: "Sans manches",
  three_quarter: "Manches 3/4",

  // Motifs
  solid: "Uni",
  striped: "Rayé",
  plaid: "À carreaux",
  floral: "Floral",
  dotted: "À pois",
  printed: "Imprimé",
  checked: "À carreaux",
  polka_dot: "À pois",

  // Styles
  casual: "Décontracté",
  formal: "Formel",
  business: "Professionnel",
  sport: "Sportswear",
  chic: "Chic",
  vintage: "Vintage",
  sporty: "Sportif",
  streetwear: "Mode urbaine",
  unknown: "Inconnu",
  not_applicable: "Sans objet",
}

export function bo1AyaMaskPassportIds(text: string): string {
  return text.replace(uuid, "[identifiant masqué]")
}

export function bo1AyaTranslateAttributeValue(raw: string): string {
  const safe = bo1AyaMaskPassportIds(raw.trim())
  const normalized = safe.toLowerCase()
  if (Object.prototype.hasOwnProperty.call(attributeValueTranslations, normalized)) {
    return attributeValueTranslations[normalized]
  }
  const keyWithUnderscores = normalized.replace(/\s+/g, "_")
  if (Object.prototype.hasOwnProperty.call(attributeValueTranslations, keyWithUnderscores)) {
    return attributeValueTranslations[keyWithUnderscores]
  }
  return safe.replace(/_/g, " ")
}

/** Display only stored values, never technical identifiers or implied confirmations. */
export function bo1AyaPassportFields(garment: BO1AyaGarment): PassportField[] {
  return passportAttributes.map(([key, label]) => {
    const raw = garment.metadata[key]
    const normalized = typeof raw === "string" ? raw.trim() : ""
    const state =
      !normalized || normalized.toLowerCase() === "unknown"
        ? "unknown"
        : normalized.toLowerCase() === "not_applicable"
          ? "not_applicable"
          : "known"
    const value =
      state === "unknown"
        ? "Inconnu"
        : state === "not_applicable"
          ? "Sans objet"
          : normalized === "all_seasons"
            ? "Toutes saisons"
            : bo1AyaTranslateAttributeValue(
                normalized.replace(uuid, "[identifiant masqué]"),
              )
    const source = garment.metadata.attribute_provenance?.[key]
    return {
      key,
      label,
      value,
      state,
      provenance:
        source === "confirmed" || source === "predicted"
          ? source
          : "unrecorded",
    }
  })
}

export function bo1AyaPassportAcceptDetail(
  id: string,
  value: BO1AyaGarment,
): boolean {
  return (
    uuidExact.test(id) &&
    value !== null &&
    typeof value === "object" &&
    value.metadata !== null &&
    typeof value.metadata === "object" &&
    typeof value.metadata.garment_id === "string" &&
    value.metadata.garment_id.toLowerCase() === id.toLowerCase() &&
    typeof value.metadata.category === "string" &&
    ["pending", "indexed", "failed"].includes(value.indexing_status)
  )
}

export function bo1AyaPassportImagePath(
  id: string,
  path: string | null | undefined,
): string | null {
  if (!uuidExact.test(id) || !path) return null
  return path.toLowerCase() ===
    `/api/bo1-aya/garments/${id.toLowerCase()}/image`
    ? path
    : null
}

export function bo1AyaPassportDate(
  value: string | null | undefined,
): string | null {
  if (!value || !Number.isFinite(Date.parse(value))) return null
  return new Intl.DateTimeFormat("fr-FR", {
    dateStyle: "long",
    timeZone: "UTC",
  }).format(new Date(value))
}
