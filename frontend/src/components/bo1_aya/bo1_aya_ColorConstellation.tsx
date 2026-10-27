import type { CSSProperties } from "react"
import type { BO1AyaGarment } from "../../types/bo1_aya_types"
import {
  bo1AyaColorTint,
  bo1AyaSmartGroups,
  bo1AyaUniqueGarments,
} from "./bo1_aya_galleryIntelligence"
import BO1AyaGalleryStage from "./bo1_aya_GalleryStage"

type Props = {
  garments: BO1AyaGarment[]
  activeGroup: string | null
  onGroupChange: (group: string | null) => void
  selectedId: string
  spotlightIds: ReadonlySet<string>
  spotlightActive: boolean
  onSelect: (id: string) => void
  imageUrl: (path: string) => string
}

export default function BO1AyaColorConstellation({
  garments,
  activeGroup,
  onGroupChange,
  selectedId,
  spotlightIds,
  spotlightActive,
  onSelect,
  imageUrl,
}: Props) {
  const groups = bo1AyaSmartGroups(garments, "color")
  const visibleGroups = activeGroup
    ? groups.filter((group) => group.key === activeGroup)
    : groups
  return (
    <div className="bo1-aya-smart-mode bo1-aya-color-mode">
      <div className="bo1-aya-smart-heading">
        <div>
          <span className="bo1-aya-gallery-kicker">Color Constellation</span>
          <h3>Explore your palette</h3>
        </div>
        <small>{bo1AyaUniqueGarments(garments).length} unique pieces</small>
      </div>
      <div
        className="bo1-aya-smart-selector"
        role="group"
        aria-label="Filter by saved color"
      >
        <button
          type="button"
          aria-pressed={activeGroup === null}
          onClick={() => onGroupChange(null)}
        >
          All colors
        </button>
        {groups.map((group) => (
          <button
            type="button"
            key={group.key}
            aria-pressed={activeGroup === group.key}
            onClick={() =>
              onGroupChange(activeGroup === group.key ? null : group.key)
            }
          >
            <i
              aria-hidden="true"
              style={{ backgroundColor: bo1AyaColorTint(group.key) }}
            />
            {group.key} <span>{group.garments.length}</span>
          </button>
        ))}
      </div>
      <div className="bo1-aya-smart-clusters">
        {visibleGroups.map((group) => (
          <div
            key={group.key}
            className="bo1-aya-color-cluster"
            style={
              {
                "--bo1-cluster-tint": bo1AyaColorTint(group.key),
              } as CSSProperties
            }
          >
            <BO1AyaGalleryStage
              category={group.key}
              garments={group.garments}
              selectedId={selectedId}
              spotlightIds={spotlightIds}
              spotlightActive={spotlightActive}
              onSelect={onSelect}
              imageUrl={imageUrl}
            />
          </div>
        ))}
      </div>
    </div>
  )
}
