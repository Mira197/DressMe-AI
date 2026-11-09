import type { BO1AyaGarment, BO1AyaFashionReview } from "../../types/bo1_aya_types"
import { bo1AyaFashionChoice } from "./bo1_aya_fashionUniversePolicy"

/** Presentation catalogue copied from the approved prototype. Not a new taxonomy. */
export const BO1_AYA_FASHION_ROOMS = [
  {
    "id": "wardrobe",
    "name": "The Wardrobe Room",
    "short": "Your Wardrobe",
    "subtitle": "The pieces you love. A space of their own.",
    "note": "Rails, Knitwear & Everyday Favorites",
    "accent": "#865968",
    "corners": [
      [
        "Knit & Tops",
        "Tops & Knitwear",
        "Tops rail"
      ],
      [
        "Dress Avenue",
        "Dresses",
        "Dress rail"
      ],
      [
        "Outerwear Lab",
        "Jackets & Coats",
        "Outerwear collection"
      ],
      [
        "Denim & Bottoms",
        "Jeans & Bottoms",
        "Trouser shelf"
      ],
      [
        "Sport Corner",
        "Sportswear",
        "Sportswear display"
      ]
    ]
  },
  {
    "id": "beauty",
    "name": "The Beauty Room",
    "short": "Your Rituals",
    "subtitle": "A space for your everyday beauty rituals.",
    "note": "Fragrance, Skincare & Everyday Rituals",
    "accent": "#bb807c",
    "corners": [
      [
        "Perfume Bar",
        "Fragrances",
        "Fragrance shelf"
      ],
      [
        "Makeup Artist Studio",
        "Makeup",
        "Makeup drawer"
      ],
      [
        "Skincare Spa",
        "Skincare",
        "Skincare products"
      ],
      [
        "Nail Bar",
        "Nails",
        "Nail polish display"
      ],
      [
        "Hair Accessories",
        "Hair Accessories",
        "Hair Accessories"
      ]
    ]
  },
  {
    "id": "sneaker",
    "name": "The Sneaker Room",
    "short": "Every step, considered",
    "subtitle": "Your favorite pairs deserve a place on display.",
    "note": "Sneakers & Favorite Pairs",
    "accent": "#667365",
    "corners": [
      [
        "Sneaker Station",
        "Sneakers",
        "Sneaker shelves"
      ],
      [
        "Shoe Gallery",
        "Shoes",
        "Shoe display"
      ]
    ]
  },
  {
    "id": "accessories",
    "name": "The Accessories Room",
    "short": "The finishing touches",
    "subtitle": "Small details. A personal signature.",
    "note": "Bags, Jewelry & Accessories",
    "accent": "#9a7954",
    "corners": [
      [
        "Bag Boutique",
        "Bags",
        "Bag shelves"
      ],
      [
        "Jewelry Box",
        "Jewelry",
        "Jewelry display"
      ],
      [
        "Watch & Shades",
        "Watches & Sunglasses",
        "Watches and sunglasses display"
      ]
    ]
  }
] as const
export type BO1AyaRoomId = typeof BO1_AYA_FASHION_ROOMS[number]["id"]
export type BO1AyaRoom = typeof BO1_AYA_FASHION_ROOMS[number]
export type BO1AyaRoomMode = "showroom" | "gallery"
export type BO1AyaRoomsNavigation = { room: BO1AyaRoomId | null; selections: Partial<Record<BO1AyaRoomId, string>>; modes: Partial<Record<BO1AyaRoomId, BO1AyaRoomMode>> }
export type BO1AyaRoomsAction = { type: "home" } | { type: "room"; id: BO1AyaRoomId } | { type: "corner"; corner: string } | { type: "mode"; mode: BO1AyaRoomMode } | { type: "clear" }
export const bo1AyaRoomsInitial: BO1AyaRoomsNavigation = { room: null, selections: {}, modes: {} }
export function bo1AyaRoomForCorner(corner: string) { return BO1_AYA_FASHION_ROOMS.find(r => r.corners.some(c => c[0] === corner)) }
export function bo1AyaRoomLabel(corner: string) {
  for (const room of BO1_AYA_FASHION_ROOMS) {
    const choice = room.corners.find(c => c[0] === corner)
    if (choice) return choice[1]
  }
  return corner
}
export function bo1AyaRoomsNavigate(state: BO1AyaRoomsNavigation, action: BO1AyaRoomsAction): BO1AyaRoomsNavigation {
  if (action.type === "home") return { ...state, room: null }
  if (action.type === "room") return { ...state, room: action.id }
  if (action.type === "corner") {
    const room = bo1AyaRoomForCorner(action.corner)
    return room ? { ...state, room: room.id, selections: { ...state.selections, [room.id]: action.corner } } : state
  }
  if (!state.room) return state
  if (action.type === "mode") return { ...state, modes: { ...state.modes, [state.room]: action.mode } }
  const selections = { ...state.selections }; delete selections[state.room]
  return { ...state, selections }
}
/** Default corner inference from category when confirmed corner is not yet registered on server. */
export const BO1_AYA_CATEGORY_DEFAULT_CORNER: Record<string, string> = {
  // Wardrobe Studio
  t_shirt: "Knit & Tops", shirt: "Knit & Tops", sweater: "Knit & Tops", sweatshirt: "Knit & Tops",
  dress: "Dress Avenue",
  jacket: "Outerwear Lab", blazer: "Outerwear Lab", coat: "Outerwear Lab",
  trousers: "Denim & Bottoms", jeans: "Denim & Bottoms", shorts: "Denim & Bottoms", skirt: "Denim & Bottoms",
  sportswear: "Sport Corner",
  // The Sneaker Room
  sneakers: "Sneaker Station", shoes: "Shoe Gallery", boots: "Shoe Gallery",
  // The Beauty Room
  perfume: "Perfume Bar",
  lipstick: "Makeup Artist Studio", lip_gloss: "Makeup Artist Studio", makeup_palette: "Makeup Artist Studio", mascara: "Makeup Artist Studio",
  face_cream: "Skincare Spa", serum: "Skincare Spa",
  nail_polish: "Nail Bar",
  hair_clip: "Hair Accessories", headband: "Hair Accessories", scrunchie: "Hair Accessories",
  // The Accessories Room
  bag: "Bag Boutique", handbag: "Bag Boutique", tote: "Bag Boutique",
  earrings: "Jewelry Box", necklace: "Jewelry Box", bracelet: "Jewelry Box", ring: "Jewelry Box", jewelry: "Jewelry Box",
  watch: "Watch & Shades", sunglasses: "Watch & Shades", glasses: "Watch & Shades",
}

export function bo1AyaInferCornerForGarment(garment: BO1AyaGarment): { corner: string; provisional: boolean } | null {
  const cat = (garment.metadata.category || "").trim().toLowerCase().replace(/[- ]/g, "_")
  const corner = BO1_AYA_CATEGORY_DEFAULT_CORNER[cat]
  if (corner && bo1AyaRoomForCorner(corner)) {
    return { corner, provisional: true }
  }
  return null
}

export type BO1AyaDisplayGarment = {
  garment: BO1AyaGarment
  isProvisional: boolean
  corner: string
}

/** Authoritative consumed assignments for currently visible articles enter a room. */
export function bo1AyaRoomsGroups(items: BO1AyaGarment[], assignments: ReadonlyMap<string, BO1AyaFashionReview | null>) {
  const groups = new Map<string, BO1AyaGarment[]>(BO1_AYA_FASHION_ROOMS.flatMap(r => r.corners.map(c => [c[0], []] as [string, BO1AyaGarment[]])))
  const seen = new Set<string>()

  // 1. First pass: authoritative confirmed pieces
  for (const item of items) {
    const id = item.metadata.garment_id, result = assignments.get(id)
    if (seen.has(id) || result?.status !== "consumed" || result.garment_id !== id || !result.confirmed_at ||
      !bo1AyaFashionChoice(result.final_universe, result.final_corner) || !groups.has(result.final_corner!)) continue
    groups.get(result.final_corner!)!.push(item); seen.add(id)
  }

  return groups
}

/** Confirmed items in this corner */
export function bo1AyaCornerConfirmedCount(corner: string, items: readonly BO1AyaGarment[], assignments: ReadonlyMap<string, BO1AyaFashionReview | null>): number {
  return items.filter(item => {
    const res = assignments.get(item.metadata.garment_id)
    return res?.status === "consumed" && res.final_corner === corner
  }).length
}

export type BO1AyaRoomsStatus = "loading" | "error" | "partial" | "ready"
/** A successful null lookup is unassigned; category guesses never establish ownership of a collection. */
export function bo1AyaRoomsUnassigned(items: BO1AyaGarment[], assignments: ReadonlyMap<string, BO1AyaFashionReview | null>, failures: readonly string[]) {
  const failed = new Set(failures)
  return items.filter(item => {
    const id = item.metadata.garment_id
    if (failed.has(id)) return false
    return assignments.has(id) && assignments.get(id) === null
  })
}
export function bo1AyaRoomsStatus(items: BO1AyaGarment[], assignments: ReadonlyMap<string, BO1AyaFashionReview | null>, failures: string[], loading: boolean, error: string | null): BO1AyaRoomsStatus {
  if (error) return "error"
  if (loading) return "loading"
  const visible = new Set(items.map(i => i.metadata.garment_id))
  const failed = failures.filter(id => visible.has(id))
  if (failed.length && items.length && failed.length >= visible.size) return "error"
  if (failed.length) return "partial"
  if (items.some(i => !assignments.has(i.metadata.garment_id))) return "loading"
  return "ready"
}
export const BO1_AYA_ROOM_ZONES: Record<BO1AyaRoomId, readonly (readonly number[])[]> = {
  wardrobe:[[8,16,23,60],[34,16,23,60],[60,16,25,60],[8,80,36,15],[50,80,35,15]],
  beauty:[[6,19,24,33],[33,74,35,21],[70,19,24,33],[7,61,23,33],[70,61,24,33]],
  sneaker:[[8,17,53,74],[67,17,26,74]], accessories:[[7,18,35,73],[46,42,22,49],[72,18,21,73]],
}
