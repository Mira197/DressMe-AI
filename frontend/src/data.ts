import type { OutfitPiece } from './OutfitBoard'

export type Garment = {
  id: string
  name: string
  category: string
  color: string
  season: string
  image: string
}

const crop = (id: string, w = 900) =>
  `https://images.unsplash.com/${id}?auto=format&fit=crop&w=${w}&q=84`

export const photos = {
  discover: crop("photo-1676716184677-02c58a869b98", 1100),
  neutral: crop("photo-1627130697816-4d71dbfe6a5b", 900),
  trench: crop("photo-1648066380643-675d30c3cd17", 900),
  blazerModel: crop("photo-1590873802674-55bb8f947bc5", 900),
  suit: crop("photo-1645064076142-00ba2d6a8ab4", 900),
  paris: crop("photo-1551865673-9e9ee4f8cd4c", 1000),
  flatlay: crop("photo-1511556820780-d912e42b4980", 900),
  heels: crop("photo-1566958799193-c2aa57a835d4", 900),
  jeans: crop("photo-1593030761757-71fae45fa0e7", 900),
  pink: crop("photo-1766238955752-0200601334ed", 900),
  cozy: crop("photo-1632469188022-b5db09a70fbc", 900),
  bag: crop("photo-1602532360508-595f449c7c55", 900),
}

export const initialWardrobe: Garment[] = [
  { id: "blazer", name: "Beige Tailored Blazer", category: "Outerwear", color: "Beige", season: "All season", image: photos.blazerModel },
  { id: "shirt", name: "White Cotton Shirt", category: "Tops", color: "White", season: "All season", image: photos.neutral },
  { id: "dress", name: "Rose Midi Dress", category: "Dresses", color: "Rose", season: "Summer", image: photos.pink },
  { id: "jeans", name: "Straight-leg Jeans", category: "Bottoms", color: "Blue", season: "All season", image: photos.jeans },
  { id: "cardigan", name: "Cream Knit Cardigan", category: "Tops", color: "Cream", season: "Winter", image: photos.cozy },
  { id: "sneakers", name: "White Sneakers", category: "Shoes", color: "White", season: "All season", image: photos.flatlay },
  { id: "bag", name: "Taupe Handbag", category: "Accessories", color: "Taupe", season: "All season", image: photos.bag },
  { id: "trousers", name: "Black Tailored Trousers", category: "Bottoms", color: "Black", season: "All season", image: photos.suit },
]

export type Look = { id: string; name: string; subtitle: string; image: string; items: string[]; outfitPieces?: OutfitPiece[]; createdAt?: string }

export const looks: Look[] = [
  { id: "minimal", name: "Minimal Chic", subtitle: "Polished neutrals for every day", image: photos.discover, items: ["blazer", "shirt", "jeans", "sneakers", "bag"] },
  { id: "weekend", name: "Weekend Ease", subtitle: "Relaxed layers and soft texture", image: photos.trench, items: ["cardigan", "shirt", "jeans", "sneakers", "bag"] },
  { id: "soft", name: "Soft Neutrals", subtitle: "Quiet luxury in warm tones", image: photos.neutral, items: ["blazer", "shirt", "trousers", "sneakers", "bag"] },
]

export const stylistLooks = {
  Casual: { title: "Easy Saturday", image: photos.trench, items: ["Cream Knit Cardigan", "White Cotton Shirt", "Straight-leg Jeans", "White Sneakers"] },
  Work: { title: "Made for your Monday", image: photos.suit, items: ["Beige Tailored Blazer", "White Cotton Shirt", "Black Tailored Trousers", "Taupe Handbag"] },
  University: { title: "Campus, polished", image: photos.discover, items: ["Beige Tailored Blazer", "White Cotton Shirt", "Straight-leg Jeans", "White Sneakers"] },
  Evening: { title: "Dinner in the city", image: photos.pink, items: ["Rose Midi Dress", "Taupe Handbag", "Leather Heels"] },
}

export const sampleProducts = [
  { id: "rose", name: "Rose Tailored Blazer", color: "Dusty rose", price: 149, image: photos.pink, match: 87, works: 8, duplicate: false },
  { id: "trench", name: "Camel Weekend Trench", color: "Warm camel", price: 175, image: photos.trench, match: 92, works: 10, duplicate: false },
  { id: "bag", name: "Structured Leather Bag", color: "Espresso", price: 129, image: photos.bag, match: 78, works: 6, duplicate: true },
]

export const palette = [
  { name: "Cream", hex: "#F3E4CC", group: "neutral" },
  { name: "Camel", hex: "#C58D5E", group: "neutral" },
  { name: "Warm taupe", hex: "#AE9A85", group: "neutral" },
  { name: "Sage", hex: "#9AA185", group: "neutral" },
  { name: "Olive", hex: "#66634B", group: "neutral" },
  { name: "Dusty coral", hex: "#CF746D", group: "signature" },
  { name: "Terracotta", hex: "#B95E3C", group: "signature" },
  { name: "Peach", hex: "#E5A77E", group: "signature" },
  { name: "Soft teal", hex: "#6F9792", group: "signature" },
]
