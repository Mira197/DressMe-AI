import { customerText } from "../../services/bo1_aya_englishCopy"
import { Component, useState, type ReactNode } from "react"
import { Shirt } from "lucide-react"
import type { BO1AyaGarment } from "../../types/bo1_aya_types"
import { bo1AyaWardrobeApi } from "../../services/bo1_aya_wardrobeApi"
import { bo1AyaPassportFields, bo1AyaPassportImagePath } from "./bo1_aya_passportPolicy"
import { bo1AyaImmersiveFeatured } from "./bo1_aya_immersivePolicy"
import "./bo1_aya_ImmersiveWardrobe3D.css"

export class BO1Aya3DBoundary extends Component<{ children: ReactNode; fallback: ReactNode }, { failed: boolean }> {
  state = { failed: false }
  static getDerivedStateFromError() { return { failed: true } }
  render() { return this.state.failed ? this.props.fallback : this.props.children }
}

export default function BO1Aya3DFallback({ garments, reason, onReturnToClassic, onOpenPassport }: {
  garments: readonly BO1AyaGarment[]; reason: string; onReturnToClassic: () => void; onOpenPassport: (id: string) => void
}) {
  const garment = bo1AyaImmersiveFeatured(garments)
  const fields = garment ? bo1AyaPassportFields(garment) : []
  const path = garment ? bo1AyaPassportImagePath(garment.metadata.garment_id, garment.image_url) : null
  const [missingPath, setMissingPath] = useState<string | null>(null)
  return <section className="bo1-aya-immersive-fallback" aria-label="Accessible gallery view">
    <p role="status">{customerText(reason)}</p>
    {garment ? <div className="bo1-aya-immersive-fallback-card">
      {path && missingPath !== path ? <img src={bo1AyaWardrobeApi.imageUrl(path)} alt="Wardrobe item photo"
        onError={() => setMissingPath(path)} /> : <div><Shirt aria-hidden="true" /><p>Photo unavailable</p></div>}
      <div><h3>{fields.find((field) => field.key === "category")?.value}</h3>
        <p>{fields.find((field) => field.key === "color")?.value} · {fields.find((field) => field.key === "season")?.value}</p>
        <button type="button" onClick={() => onOpenPassport(garment.metadata.garment_id)}>View Item Details</button></div>
    </div> : <p>Your wardrobe is empty. Add an item to see it here.</p>}
    <p>Your item details are still available below.</p>
    <button type="button" onClick={onReturnToClassic}>Back to Classic View</button>
  </section>
}
