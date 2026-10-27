import { ArrowUpRight, Shirt, Layers, Shapes, Wind, Footprints, Gem, Dumbbell, Droplets, Palette, Flower2, ShoppingBag, Sparkles, Watch, Paintbrush, Scissors } from "lucide-react"
import { bo1AyaCollectionLabel } from "./bo1_aya_wardrobeUXPolicy"
import { bo1AyaWardrobeApi } from "../../services/bo1_aya_wardrobeApi"
type Props = { corner: string; index: number; count: number; partial: boolean; onOpen: () => void; image?: string }
export default function BO1AyaFashionCornerCard({ corner, index, count, partial, onOpen, image }: Props) {
  const Icon = [Shirt, Layers, Shapes, Wind, Footprints, Gem, Dumbbell, Droplets, Palette, Flower2, ShoppingBag, Sparkles, Watch, Paintbrush, Scissors][index]
  return <button type="button" className={`bo1-fu-corner bo1-fu-tone-${index}`} onClick={onOpen}>
    <span className="bo1-fu-corner-art" aria-hidden="true">{image ? <img src={bo1AyaWardrobeApi.imageUrl(image)} alt="" onError={e => { e.currentTarget.hidden = true }} /> : <><span className="bo1-fu-orb" /><Icon /></>}<span className="bo1-fu-number">{String(index + 1).padStart(2, "0")}</span></span>
    <span className="bo1-fu-corner-copy"><strong>{bo1AyaCollectionLabel(corner)}</strong><span>{count} pièce{count > 1 ? "s" : ""}{partial ? " · décompte partiel" : ""}</span></span>
    <ArrowUpRight aria-hidden="true" />
  </button>
}
