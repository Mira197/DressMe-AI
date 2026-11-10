import type { BO1AyaGarment } from "../../types/bo1_aya_types"

export const passportAttributes = [
  ["category", "Category"],
  ["color", "Color"],
  ["style", "Style"],
  ["season", "Season"],
  ["pattern", "Pattern"],
  ["sleeve_length", "Sleeve Length"],
  ["closure", "Closure"],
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
  jacket: "Jacket",
  coat: "Coat",
  shirt: "Shirt",
  top: "Top",
  t_shirt: "T-shirt",
  dress: "Dress",
  pants: "Trousers",
  bottoms: "Bottoms",
  shoes: "Shoes",
  accessories: "Accessories",
  sweater: "Sweater",
  cardigan: "Cardigan",
  skirt: "Skirt",
  jeans: "Jeans",
  outerwear: "Outerwear",
  sweatshirt: "Sweat-shirt",
  blazer: "Blazer",
  trousers: "Trousers",
  shorts: "Shorts",
  bag: "Bag",
  accessory: "Accessory",
  earrings: "Earrings", necklace: "Necklace", bracelet: "Bracelet", ring: "Ring",
  perfume: "Fragrance", lipstick: "Lipstick", lip_gloss: "Lip Gloss",
  makeup_palette: "Makeup Palette", mascara: "Mascara", face_cream: "Face Cream",
  serum: "Serum", nail_polish: "Nail Polish", watch: "Watch", sunglasses: "Sunglasses",
  hair_clip: "Hair Clip", headband: "Headband", scrunchie: "Scrunchie",

  // Couleurs
  black: "Black",
  white: "White",
  blue: "Blue",
  red: "Red",
  green: "Green",
  grey: "Gray",
  gray: "Gray",
  yellow: "Yellow",
  gold: "Gold Tone",
  silver: "Silver Tone",
  brown: "Brown",
  beige: "Beige",
  pink: "Pink",
  purple: "Purple",
  orange: "Orange",
  multicolor: "Multicolor",

  // Saisons
  spring: "Spring",
  summer: "Summer",
  autumn: "Autumn",
  winter: "Winter",
  all_seasons: "All Seasons",

  // Fermetures
  zipper: "Zipper",
  buttons: "Buttons",
  snap: "Snaps",
  drawstring: "Drawstring",
  velcro: "Velcro",
  hook: "Hook",
  pullover: "Pull-on",
  none: "None",
  open_front: "Open Front",

  // Longueur de manches
  long: "Long Sleeves",
  short: "Short Sleeves",
  sleeveless: "Sleeveless",
  three_quarter: "Three-Quarter Sleeves",

  // Motifs
  solid: "Solid",
  striped: "Striped",
  plaid: "Checked",
  floral: "Floral",
  dotted: "Polka Dot",
  printed: "Printed",
  checked: "Checked",
  polka_dot: "Polka Dot",

  // Styles
  casual: "Casual",
  formal: "Formal",
  business: "Business",
  sport: "Sportswear",
  chic: "Chic",
  vintage: "Vintage",
  sporty: "Sporty",
  streetwear: "Streetwear",
  unknown: "Unknown",
  not_applicable: "Not applicable",
}

export function bo1AyaMaskPassportIds(text: string): string {
  return text.replace(uuid, "[reference hidden]")
}

export function bo1AyaTranslateAttributeValue(raw: string): string {
  if (raw.includes("+") && raw.split("+").every(part => ["spring", "summer", "autumn", "winter"].includes(part)))
    return raw.split("+").map(part => part[0].toUpperCase() + part.slice(1)).join(" + ")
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
        ? "Unknown"
        : state === "not_applicable"
          ? "Not applicable"
          : normalized === "all_seasons"
            ? "All Seasons"
            : bo1AyaTranslateAttributeValue(
                normalized.replace(uuid, "[reference hidden]"),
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
  return new Intl.DateTimeFormat("en-US", {
    dateStyle: "long",
    timeZone: "UTC",
  }).format(new Date(value))
}
