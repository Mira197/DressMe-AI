/** Presentation only. Backend corner identifiers and safety decisions never change. */
export const bo1AyaCollectionLabels: Record<string, string> = {
  "Knit & Tops": "Tops & Knitwear", "Denim & Bottoms": "Trousers & Jeans",
  "Dress Avenue": "Dresses", "Outerwear Lab": "Jackets & Coats",
  "Sneaker Station": "Sneakers", "Shoe Gallery": "Shoes", "Sport Corner": "Sport",
  "Perfume Bar": "Fragrances", "Makeup Artist Studio": "Makeup", "Skincare Spa": "Skincare",
  "Bag Boutique": "Bags", "Jewelry Box": "Jewelry", "Watch & Shades": "Watches & Sunglasses",
  "Nail Bar": "Nails", "Hair Accessories": "Hair Accessories",
}
export const bo1AyaCollectionLabel = (corner: string) => bo1AyaCollectionLabels[corner] || corner
export type BO1AyaView = "classic" | "gallery" | "insights" | "immersive" | "fashion" | "studio3d"
export type BO1AyaArrangeTarget = { id: string; token: string; analyze: true }
export function bo1AyaUniqueSavedIds(ids: string[]) { return [...new Set(ids.filter(Boolean))] }
export const bo1AyaAssistantVisible = (open: boolean, obstructed: boolean) => open && !obstructed
