/** Presentation only. Backend corner identifiers and safety decisions never change. */
export const bo1AyaCollectionLabels: Record<string, string> = {
  "Knit & Tops": "Hauts et mailles", "Denim & Bottoms": "Pantalons et jeans",
  "Dress Avenue": "Robes", "Outerwear Lab": "Vestes et manteaux",
  "Sneaker Station": "Baskets", "Shoe Gallery": "Chaussures", "Sport Corner": "Sport",
  "Perfume Bar": "Parfums", "Makeup Artist Studio": "Maquillage", "Skincare Spa": "Soins",
  "Bag Boutique": "Sacs", "Jewelry Box": "Bijoux", "Watch & Shades": "Montres et lunettes",
  "Nail Bar": "Manucure", "Hair Accessories": "Accessoires cheveux",
}
export const bo1AyaCollectionLabel = (corner: string) => bo1AyaCollectionLabels[corner] || corner
export type BO1AyaView = "classic" | "gallery" | "insights" | "immersive" | "fashion"
export type BO1AyaArrangeTarget = { id: string; token: string; analyze: true }
export function bo1AyaUniqueSavedIds(ids: string[]) { return [...new Set(ids.filter(Boolean))] }
export const bo1AyaAssistantVisible = (open: boolean, obstructed: boolean) => open && !obstructed
