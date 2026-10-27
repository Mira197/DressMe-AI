import type { BO1AyaGarment } from "../../types/bo1_aya_types"
import {
  BO1_AYA_UI_CATEGORIES,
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

export default function BO1AyaCategoryNebula({
  garments,
  activeGroup,
  onGroupChange,
  selectedId,
  spotlightIds,
  spotlightActive,
  onSelect,
  imageUrl,
}: Props) {
  const groups = bo1AyaSmartGroups(garments, "category")
  const visibleGroups = activeGroup
    ? groups.filter((group) => group.key === activeGroup)
    : groups
  return (
    <div className="bo1-aya-smart-mode bo1-aya-category-mode">
      <div className="bo1-aya-smart-heading">
        <div>
          <span className="bo1-aya-gallery-kicker">Category Nebula</span>
          <h3>Find your corner of the wardrobe</h3>
        </div>
        <small>{bo1AyaUniqueGarments(garments).length} unique pieces</small>
      </div>
      <div
        className="bo1-aya-nebula-selector"
        role="group"
        aria-label="Filter by wardrobe category"
      >
        <button
          type="button"
          aria-pressed={activeGroup === null}
          onClick={() => onGroupChange(null)}
        >
          All categories
        </button>
        {BO1_AYA_UI_CATEGORIES.map((category) => {
          const count =
            groups.find((group) => group.key === category)?.garments.length ?? 0
          if (category === "Other" && count === 0) return null
          return (
            <button
              type="button"
              key={category}
              aria-pressed={activeGroup === category}
              onClick={() =>
                onGroupChange(activeGroup === category ? null : category)
              }
            >
              <strong>{category}</strong>
              <span>{count}</span>
            </button>
          )
        })}
      </div>
      <div className="bo1-aya-smart-clusters">
        {visibleGroups.map((group) => (
          <div className="bo1-aya-nebula-cluster" key={group.key}>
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
      {activeGroup && visibleGroups.length === 0 && (
        <p role="status">No saved garments in this category.</p>
      )}
    </div>
  )
}
