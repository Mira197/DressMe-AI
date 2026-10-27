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
      ? "All Saisons / Toutes saisons"
      : metadata.season || "Non renseigné"
  return (
    <aside
      className="bo1-aya-gallery-details"
      aria-label="Selected garment details"
    >
      <span className="bo1-aya-gallery-kicker">Votre sélection</span>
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
          <dt>Catégorie</dt>
          <dd>{metadata.category}</dd>
        </div>
        <div>
          <dt>Couleur</dt>
          <dd>{metadata.color || "Non renseigné"}</dd>
        </div>
        <div>
          <dt>Saison</dt>
          <dd>{season}</dd>
        </div>
        <div>
          <dt>Style</dt>
          <dd>{metadata.style || "Non renseigné"}</dd>
        </div>
      </dl>
      {garment.image_url && (
        <button
          type="button"
          className="bo1-aya-gallery-try-on"
          onClick={() => onTryOn(label, imageUrl(garment.image_url))}
        >
          Essayer cette pièce
        </button>
      )}
      <button
        type="button"
        className="bo1-aya-radar-launch"
        onClick={onOpenPassport}
      >
        Voir la fiche
      </button>
      <button
        type="button"
        className="bo1-aya-radar-launch"
        onClick={onExploreSimilarities}
      >
        Articles similaires
      </button>
    </aside>
  )
}
