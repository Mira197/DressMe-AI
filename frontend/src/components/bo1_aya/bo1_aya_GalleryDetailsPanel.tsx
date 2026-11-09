import { Shirt } from "lucide-react"
import type { BO1AyaGarment } from "../../types/bo1_aya_types"

type Props = {
  garment: BO1AyaGarment
  imageUrl: (path: string) => string
  onTryOn: (name: string, image: string) => void
  onExploreSimilarities: () => void
  onOpenPassport: () => void
}

export default function BO1AyaGalleryDetailsPanel({
  garment,
  imageUrl,
  onTryOn,
  onExploreSimilarities,
  onOpenPassport,
}: Props) {
  const { metadata } = garment
  const label = [metadata.color, metadata.category].filter(Boolean).join(" ")
  const season =
    metadata.season === "all_seasons"
      ? "All Seasons"
      : metadata.season || "Not provided"
  return (
    <aside
      className="bo1-aya-gallery-details"
      aria-label="Selected garment details"
    >
      <span className="bo1-aya-gallery-kicker">Your Selection</span>
      <div className="bo1-aya-gallery-details-art">
        {garment.image_url ? (
          <img src={imageUrl(garment.image_url)} alt={label} />
        ) : (
          <Shirt aria-label="Image unavailable" />
        )}
      </div>
      <h2>{label}</h2>
      <dl>
        <div>
          <dt>Category</dt>
          <dd>{metadata.category}</dd>
        </div>
        <div>
          <dt>Color</dt>
          <dd>{metadata.color || "Not provided"}</dd>
        </div>
        <div>
          <dt>Season</dt>
          <dd>{season}</dd>
        </div>
        <div>
          <dt>Style</dt>
          <dd>{metadata.style || "Not provided"}</dd>
        </div>
      </dl>
      {garment.image_url && (
        <button
          type="button"
          className="bo1-aya-gallery-try-on"
          onClick={() => onTryOn(label, imageUrl(garment.image_url))}
        >
          Try This On
        </button>
      )}
      <button
        type="button"
        className="bo1-aya-radar-launch"
        onClick={onOpenPassport}
      >
        View Item Details
      </button>
      <button
        type="button"
        className="bo1-aya-radar-launch"
        onClick={onExploreSimilarities}
      >
        Similar Items
      </button>
    </aside>
  )
}
