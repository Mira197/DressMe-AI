import type { BO1AyaGarment } from "../../types/bo1_aya_types"

export type ClosetSection = "clothes" | "shoes" | "bags" | "accessories" | "other"
export type ClosetPose = { position: [number, number, number]; target: [number, number, number] }
export const CLOSET_POSES: Record<ClosetSection | "entrance", ClosetPose> = {
  entrance: { position: [0, 1.65, 5], target: [0, 1.5, -3] },
  clothes: { position: [0, 1.65, -2.5], target: [0, 1.5, -4.6] },
  shoes: { position: [-2.7, 1.65, -1], target: [-4.6, 1.1, -1] },
  bags: { position: [2.7, 1.65, -2.4], target: [4.6, 1.4, -2.4] },
  accessories: { position: [2.7, 1.65, 2.5], target: [4.6, 1.3, 2.5] },
  other: { position: [-2.7, 1.65, 3.3], target: [-4.6, 1.5, 3.3] },
}
const clothing = new Set(["shirt", "t_shirt", "sweater", "sweatshirt", "jacket", "blazer", "coat", "trousers", "pants", "jeans", "skirt", "dress", "shorts", "outfit"])
const accessories = new Set(["earrings", "necklace", "bracelet", "ring", "accessory", "watch", "sunglasses", "glasses", "hair_clip", "headband", "scrunchie", "perfume", "lipstick", "lip_gloss", "makeup_palette", "mascara", "face_cream", "serum", "nail_polish"])
export function closetSection(category: string): ClosetSection {
  const value = category.trim().toLowerCase().replace(/[- ]/g, "_")
  if (clothing.has(value)) return "clothes"
  if (["shoes", "shoe", "boots", "sneakers", "sandals", "heels"].includes(value)) return "shoes"
  if (["bag", "handbag", "backpack", "clutch"].includes(value)) return "bags"
  return accessories.has(value) ? "accessories" : "other"
}
export function closetLabel(value: string | null | undefined): string {
  return value ? value.replace(/_/g, " ").replace(/\b\w/g, c => c.toUpperCase()) : "Not specified"
}
export function closetName(item: BO1AyaGarment): string {
  return [item.metadata.color, item.metadata.category].filter(Boolean).map(closetLabel).join(" ")
}

/** Eye-level swept movement. Axis sliding avoids sticking at corners. */
export function closetWalkable(x: number, z: number, radius = .25): boolean {
  if (![x, z, radius].every(Number.isFinite) || radius < 0) return false
  if (Math.abs(x) > 4.05 - radius || z < -4.05 + radius || z > 5.6 - radius) return false
  // Central island and its upholstered seat. Cabinet faces bound the room above.
  if (Math.abs(x) < 1.15 + radius && z > -.9 - radius && z < 1.3 + radius) return false
  if (Math.abs(x) < 1.1 + radius && z > 1.7 - radius && z < 2.5 + radius) return false
  return true
}
export function closetMove(x: number, z: number, dx: number, dz: number): [number, number] {
  const steps = Math.max(1, Math.ceil(Math.hypot(dx, dz) / .08))
  for (let i = 0; i < steps; i++) {
    if (closetWalkable(x + dx / steps, z)) x += dx / steps
    if (closetWalkable(x, z + dz / steps)) z += dz / steps
  }
  return [x, z]
}
export function closetPlacement(section: ClosetSection, index: number) {
  const local = index % 6
  if (section === "clothes") return { position: [-3.25 + local * 1.3, 1.65, -4.65] as [number, number, number], rotation: 0 }
  const right = section === "bags" || section === "accessories"
  const start = section === "accessories" ? 1.15 : section === "other" ? 2.5 : -3.5
  return { position: [right ? 4.55 : -4.55, 1.45, start + local * (section === "accessories" || section === "other" ? .45 : .7)] as [number, number, number], rotation: right ? -Math.PI / 2 : Math.PI / 2 }
}
export function closetJobId(input: string): string | null {
  let path = input.trim()
  if (/^https?:\/\//.test(path)) {
    try { const url = new URL(path); if (!['localhost','127.0.0.1'].includes(url.hostname) || url.port !== '8761' || url.username || url.password || url.search || url.hash) return null; path = url.pathname } catch { return null }
  }
  // Only existing BO1-generated model paths; no external model URLs or demo.
  return /^\/api\/bo1-aya\/3d-studio\/models\/([0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12})\.glb$/i.exec(path)?.[1] ?? null
}
