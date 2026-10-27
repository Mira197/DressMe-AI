import { Shirt } from "lucide-react"
import type { CSSProperties } from "react"
import type { BO1AyaGarment } from "../../types/bo1_aya_types"
import { bo1AyaGalleryPose } from "./bo1_aya_galleryLayout"

type Props = {
  garment: BO1AyaGarment
  index: number
  focusIndex: number
  selected: boolean
  spotlighted: boolean
  dimmed: boolean
  onSelect: () => void
  imageUrl: (path: string) => string
}

export default function BO1AyaGalleryCard({
  garment,
  index,
  focusIndex,
  selected,
  spotlighted,
  dimmed,
  onSelect,
  imageUrl,
}: Props) {
  const pose = bo1AyaGalleryPose(index, focusIndex)
  const label = [garment.metadata.color, garment.metadata.category]
    .filter(Boolean)
    .join(" ")
  const style = {
    "--bo1-gallery-rotate": `${pose.rotateY}deg`,
    "--bo1-gallery-y": `${pose.translateY}px`,
    "--bo1-gallery-scale": pose.scale,
    "--bo1-gallery-depth": `${pose.depth}px`,
  } as CSSProperties

  return (
    <button
      type="button"
      className={`bo1-aya-gallery-card${
        selected ? " is-selected" : " is-recessed"
      }${spotlighted ? " is-spotlighted" : ""}${dimmed ? " is-dimmed" : ""}`}
      style={style}
      aria-pressed={selected}
      aria-label={`Show details for ${label}`}
      onClick={onSelect}
    >
      <span className="bo1-aya-gallery-card-art">
        {garment.image_url ? (
          <img src={imageUrl(garment.image_url)} alt="" loading="lazy" />
        ) : (
          <Shirt aria-hidden="true" />
        )}
      </span>
      <span className="bo1-aya-gallery-card-copy">
        <strong>{label}</strong>
        <small>{garment.metadata.category}</small>
      </span>
    </button>
  )
}
