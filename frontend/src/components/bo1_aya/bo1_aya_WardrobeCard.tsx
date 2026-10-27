import type { ComponentType, ReactNode } from "react"
import { Heart, Shirt } from "lucide-react"
import { bo1AyaSeasonLabel } from "../../pages/bo1_aya_seasonPolicy"

export type BO1AyaCardItem = {
  id: string
  name: string
  category: string
  color: string
  season: string
  pattern: string | null
  sleeve_length: string | null
  closure: string | null
  image: string | null
}

export type BO1AyaButtonProps = {
  children: ReactNode
  onClick?: () => void
  variant?: "primary" | "soft" | "outline" | "ghost"
  className?: string
  type?: "button" | "submit"
  disabled?: boolean
}

export type BO1AyaIconButtonProps = {
  label: string
  children: ReactNode
  onClick?: () => void
  active?: boolean
}

type Props = {
  showFavorite?: boolean
  item: BO1AyaCardItem
  favorite: boolean
  onFavorite: () => void
  onOpen: () => void
  onTry: () => void
  Button: ComponentType<BO1AyaButtonProps>
  IconButton: ComponentType<BO1AyaIconButtonProps>
}

export default function BO1AyaWardrobeCard({
  item,
  favorite,
  onFavorite,
  onOpen,
  onTry,
  Button,
  IconButton,
  showFavorite = false,
}: Props) {
  return (
    <article className="garment-card">
      <button type="button" className="garment-image" onClick={onOpen}>
        {item.image ? (
          <img src={item.image} alt={item.name} />
        ) : (
          <Shirt aria-label="Image unavailable" />
        )}
      </button>
      {showFavorite && <IconButton
        label={
          favorite
            ? `Remove ${item.name} from favorites`
            : `Favorite ${item.name}`
        }
        active={favorite}
        onClick={onFavorite}
      >
        <Heart fill={favorite ? "currentColor" : "none"} />
      </IconButton>}
      <button type="button" className="card-copy" onClick={onOpen}>
        <strong>{item.name}</strong>
        <span>
          {item.category} · {item.color}
        </span>
        {item.season !== "Unknown" && (
          <small>
            {bo1AyaSeasonLabel(item.season)}
          </small>
        )}
      </button>
      <Button variant="soft" onClick={onTry}>
        <Shirt /> Essayer cette pièce
      </Button>
    </article>
  )
}
