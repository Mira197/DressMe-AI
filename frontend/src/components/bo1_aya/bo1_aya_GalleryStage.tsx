import type { BO1AyaGarment } from "../../types/bo1_aya_types"
import BO1AyaGalleryCard from "./bo1_aya_GalleryCard"

type Props = {
  category: string
  garments: BO1AyaGarment[]
  selectedId: string
  spotlightIds: ReadonlySet<string>
  spotlightActive: boolean
  onSelect: (id: string) => void
  imageUrl: (path: string) => string
}

export default function BO1AyaGalleryStage({
  category,
  garments,
  selectedId,
  spotlightIds,
  spotlightActive,
  onSelect,
  imageUrl,
}: Props) {
  const selectedIndex = garments.findIndex(
    (item) => item.metadata.garment_id === selectedId,
  )
  const focusIndex =
    selectedIndex >= 0 ? selectedIndex : Math.floor((garments.length - 1) / 2)
  return (
    <section
      className="bo1-aya-gallery-group"
      aria-label={`${category} garments`}
    >
      <div className="bo1-aya-gallery-group-heading">
        <span>{category}</span>
        <small>
          {garments.length} {garments.length === 1 ? "piece" : "pieces"}
        </small>
      </div>
      <div className="bo1-aya-gallery-stage">
        {garments.map((garment, index) => (
          <BO1AyaGalleryCard
            key={garment.metadata.garment_id}
            garment={garment}
            index={index}
            focusIndex={focusIndex}
            selected={garment.metadata.garment_id === selectedId}
            spotlighted={spotlightIds.has(garment.metadata.garment_id)}
            dimmed={
              spotlightActive && !spotlightIds.has(garment.metadata.garment_id)
            }
            onSelect={() => onSelect(garment.metadata.garment_id)}
            imageUrl={imageUrl}
          />
        ))}
      </div>
    </section>
  )
}
