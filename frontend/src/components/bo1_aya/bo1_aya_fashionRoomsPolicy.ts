import type { BO1AyaGarment, BO1AyaFashionReview } from "../../types/bo1_aya_types"
import { bo1AyaFashionChoice } from "./bo1_aya_fashionUniversePolicy"

/** Presentation catalogue copied from the approved prototype. Not a new taxonomy. */
export const BO1_AYA_FASHION_ROOMS = [
  {
    "id": "wardrobe",
    "name": "The Wardrobe Room",
    "short": "Votre vestiaire",
    "subtitle": "Les pièces que vous aimez. L’espace qu’elles méritent.",
    "note": "Portants, mailles & silhouettes",
    "accent": "#865968",
    "corners": [
      [
        "Knit & Tops",
        "Tops & Knitwear",
        "Portant des hauts"
      ],
      [
        "Dress Avenue",
        "Dresses",
        "Portant des robes"
      ],
      [
        "Outerwear Lab",
        "Jackets & Coats",
        "Vestiaire des manteaux"
      ],
      [
        "Denim & Bottoms",
        "Jeans & Bottoms",
        "Étagère des pantalons"
      ],
      [
        "Sport Corner",
        "Sportswear",
        "Zone sportswear"
      ]
    ]
  },
  {
    "id": "beauty",
    "name": "The Beauty Room",
    "short": "Vos rituels",
    "subtitle": "Une coiffeuse pour les petits rituels, rien qu’à vous.",
    "note": "Parfums, soins & petits rituels",
    "accent": "#bb807c",
    "corners": [
      [
        "Perfume Bar",
        "Parfums",
        "Étagère à parfums"
      ],
      [
        "Makeup Artist Studio",
        "Maquillage",
        "Tiroir de maquillage"
      ],
      [
        "Skincare Spa",
        "Soins",
        "Produits de soin"
      ],
      [
        "Nail Bar",
        "Manucure",
        "Présentoir de vernis"
      ],
      [
        "Hair Accessories",
        "Accessoires cheveux",
        "Accessoires cheveux"
      ]
    ]
  },
  {
    "id": "sneaker",
    "name": "The Sneaker Room",
    "short": "À chaque pas",
    "subtitle": "Les belles paires ne restent pas dans leurs boîtes.",
    "note": "Sneaker wall & belles paires",
    "accent": "#667365",
    "corners": [
      [
        "Sneaker Station",
        "Sneakers",
        "Niches sneakers"
      ],
      [
        "Shoe Gallery",
        "Chaussures",
        "Présentoir chaussures"
      ]
    ]
  },
  {
    "id": "accessories",
    "name": "The Accessories Room",
    "short": "Les détails précieux",
    "subtitle": "Les détails qui transforment une silhouette.",
    "note": "Sacs, bijoux & objets précieux",
    "accent": "#9a7954",
    "corners": [
      [
        "Bag Boutique",
        "Sacs",
        "Étagères à sacs"
      ],
      [
        "Jewelry Box",
        "Bijoux",
        "Vitrine à bijoux"
      ],
      [
        "Watch & Shades",
        "Montres & lunettes",
        "Présentoir montres et lunettes"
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
/** Only authoritative consumed assignments for currently visible articles enter a room. */
export function bo1AyaRoomsGroups(items: BO1AyaGarment[], assignments: ReadonlyMap<string, BO1AyaFashionReview | null>) {
  const groups = new Map<string, BO1AyaGarment[]>(BO1_AYA_FASHION_ROOMS.flatMap(r => r.corners.map(c => [c[0], []] as [string, BO1AyaGarment[]])))
  const seen = new Set<string>()
  for (const item of items) {
    const id = item.metadata.garment_id, result = assignments.get(id)
    if (seen.has(id) || result?.status !== "consumed" || result.garment_id !== id || !result.confirmed_at ||
      !bo1AyaFashionChoice(result.final_universe, result.final_corner) || !groups.has(result.final_corner!)) continue
    groups.get(result.final_corner!)!.push(item); seen.add(id)
  }
  return groups
}
export type BO1AyaRoomsStatus = "loading" | "error" | "partial" | "ready"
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
