import type { BO1AyaGarment } from "../../types/bo1_aya_types"
import {
  BO1_AYA_SEASONS,
  bo1AyaSmartGroups,
  bo1AyaUniqueGarments,
  bo1AyaVisibleGarments,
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

function label(value: string): string {
  return value === "all_seasons" ? "All Seasons" : value.split("+").map(part => part[0].toUpperCase() + part.slice(1)).join(" + ")
}

export default function BO1AyaSeasonOrbit({
  garments,
  activeGroup,
  onGroupChange,
  selectedId,
  spotlightIds,
  spotlightActive,
  onSelect,
  imageUrl,
}: Props) {
  const groups = activeGroup
    ? [
        {
          key: activeGroup,
          garments: bo1AyaVisibleGarments(garments, "season", activeGroup),
        },
      ]
    : bo1AyaSmartGroups(garments, "season")
  const uniqueCount = bo1AyaUniqueGarments(garments).length
  return (
    <div className="bo1-aya-smart-mode bo1-aya-season-mode">
      <div className="bo1-aya-smart-heading">
        <div>
          <span className="bo1-aya-gallery-kicker">Season Orbit</span>
          <h3>Pieces for every moment</h3>
        </div>
        <small>{uniqueCount} unique pieces</small>
      </div>
      <div
        className="bo1-aya-season-orbit"
        role="group"
        aria-label="Select a season"
      >
        <div className="bo1-aya-orbit-center" aria-hidden="true">
          <strong>{uniqueCount}</strong>
          <small>unique pieces</small>
        </div>
        {BO1_AYA_SEASONS.map((season) => {
          const count = bo1AyaVisibleGarments(garments, "season", season).length
          return (
            <button
              type="button"
              key={season}
              className={`bo1-aya-orbit-node bo1-aya-orbit-${season}`}
              aria-pressed={activeGroup === season}
              onClick={() =>
                onGroupChange(activeGroup === season ? null : season)
              }
            >
              <span>{label(season)}</span>
              <small>
                {count}{" "}
                {season === "all_seasons" || season === "Unknown"
                  ? "stored"
                  : "compatible"}
              </small>
            </button>
          )
        })}
      </div>
      {activeGroup && (
        <button
          type="button"
          className="bo1-aya-smart-clear"
          onClick={() => onGroupChange(null)}
        >
          Show all seasons
        </button>
      )}
      <div className="bo1-aya-smart-clusters">
        {groups
          .filter((group) => group.garments.length)
          .map((group) => (
            <BO1AyaGalleryStage
              key={group.key}
              category={label(group.key)}
              garments={group.garments}
              selectedId={selectedId}
              spotlightIds={spotlightIds}
              spotlightActive={spotlightActive}
              onSelect={onSelect}
              imageUrl={imageUrl}
            />
          ))}
      </div>
      {activeGroup && groups[0].garments.length === 0 && (
        <p role="status">No saved garments match this season.</p>
      )}
    </div>
  )
}
