import { useEffect, useState } from "react"
import type {
  BO1AyaGarment,
  BO1AyaGallerySelection,
} from "../../types/bo1_aya_types"
import { bo1AyaGroupGarments } from "./bo1_aya_galleryLayout"
import {
  BO1_AYA_SEASONS,
  bo1AyaSmartGroups,
  bo1AyaUniqueGarments,
  bo1AyaVisibleGarments,
  bo1AyaSelectedGarment,
  type BO1AyaGalleryMode,
} from "./bo1_aya_galleryIntelligence"
import {
  bo1AyaGallerySpotlightCounts,
  type BO1AyaGallerySpotlightState,
} from "./bo1_aya_gallerySpotlight"
import BO1AyaGalleryStage from "./bo1_aya_GalleryStage"
import BO1AyaGalleryDetailsPanel from "./bo1_aya_GalleryDetailsPanel"
import BO1AyaDuplicateRadar from "./bo1_aya_DuplicateRadar"
import BO1AyaColorConstellation from "./bo1_aya_ColorConstellation"
import BO1AyaSeasonOrbit from "./bo1_aya_SeasonOrbit"
import BO1AyaCategoryNebula from "./bo1_aya_CategoryNebula"
import "./bo1_aya_AIWardrobeGallery.css"

type Props = {
  garments: BO1AyaGarment[]
  spotlight: BO1AyaGallerySpotlightState | null
  onClearSpotlight: () => void
  imageUrl: (path: string) => string
  onTryOn: (name: string, image: string) => void
  onOpenPassport: (garmentId: string) => void
}

export default function BO1AyaAIWardrobeGallery({
  garments,
  spotlight,
  onClearSpotlight,
  imageUrl,
  onTryOn,
  onOpenPassport,
}: Props) {
  const [requestedId, setRequestedId] = useState<string | null>(null)
  const [mode, setMode] = useState<BO1AyaGalleryMode>("overview")
  const [activeGroup, setActiveGroup] = useState<string | null>(null)
  const [radarOpen, setRadarOpen] = useState(false)
  const [radarSourceId, setRadarSourceId] = useState<string | null>(null)
  const unique = bo1AyaUniqueGarments(garments)
  const groupExists =
    activeGroup === null ||
    mode === "overview" ||
    (mode === "season"
      ? (BO1_AYA_SEASONS as readonly string[]).includes(activeGroup)
      : bo1AyaSmartGroups(unique, mode).some(
          (group) => group.key === activeGroup,
        ))
  useEffect(() => {
    if (!groupExists) setActiveGroup(null)
  }, [groupExists])
  useEffect(() => {
    setRequestedId(null)
  }, [spotlight?.requestId])
  const effectiveGroup = groupExists ? activeGroup : null
  const visible = bo1AyaVisibleGarments(unique, mode, effectiveGroup)
  const selection: BO1AyaGallerySelection | null =
    spotlight?.status === "settled" ? spotlight.selection : null
  const spotlightIds = new Set(selection?.garment_ids ?? [])
  const spotlightActive = selection !== null
  const visibleSpotlight = selection
    ? visible.filter((garment) => spotlightIds.has(garment.metadata.garment_id))
    : []
  const requested = visible.find(
    (garment) => garment.metadata.garment_id === requestedId,
  )
  const selected =
    requested ??
    (selection?.garment_ids.length ? visibleSpotlight[0] : undefined) ??
    (selection?.garment_ids.length
      ? undefined
      : bo1AyaSelectedGarment(visible, null))
  const selectedId = selected?.metadata.garment_id ?? ""
  const radarIsCurrent = radarOpen && radarSourceId === selectedId
  useEffect(() => {
    if (radarOpen && radarSourceId !== selectedId) setRadarOpen(false)
  }, [radarOpen, radarSourceId, selectedId])
  const spotlightCounts = selection
    ? bo1AyaGallerySpotlightCounts(selection, unique, visible)
    : null
  const modeOptions: { value: BO1AyaGalleryMode; label: string }[] = [
    { value: "overview", label: "Vue d’ensemble" },
    { value: "color", label: "Par couleur" },
    { value: "season", label: "Par saison" },
    { value: "category", label: "Par catégorie" },
  ]

  return (
    <section className="bo1-aya-gallery" aria-label="AI Wardrobe Gallery">
      <header className="bo1-aya-gallery-intro">
        <span className="bo1-aya-gallery-kicker">
          VOS PIÈCES SOUS UN AUTRE ANGLE
        </span>
        <h2>Votre dressing, autrement.</h2>
        <p>
          Choisissez une pièce pour la découvrir et retrouver ses détails.
        </p>
      </header>
      <nav className="bo1-aya-gallery-modes" aria-label="Gallery modes">
        {modeOptions.map((option) => (
          <button
            type="button"
            key={option.value}
            aria-current={mode === option.value ? "page" : undefined}
            onClick={() => {
              setRadarOpen(false)
              setMode(option.value)
              setActiveGroup(null)
            }}
          >
            {option.label}
          </button>
        ))}
      </nav>
      {spotlight?.status === "searching" && (
        <div className="bo1-aya-gallery-spotlight" role="status">
          Aya recherche dans votre dressing…
        </div>
      )}
      {selection && (
        <div
          className="bo1-aya-gallery-spotlight"
          role={selection.match_count === 0 ? "status" : "region"}
          aria-label="Gallery Spotlight"
        >
          <div>
            <strong>
              {selection.match_count === 0
                ? "Aucun vêtement correspondant."
                : "Les trouvailles d’Aya"}
            </strong>
            {spotlightCounts && selection.match_count > 0 && (
              <p>{spotlightCounts.visibleCount} vêtement(s) sur {selection.match_count} sont visibles dans ce mode et ce filtre.</p>
            )}
            {spotlightCounts?.hiddenCount ? (
              <p>
                Les autres résultats sont masqués par le filtre actuel de la
                galerie.
              </p>
            ) : null}
            {spotlightCounts?.missingCount ? (
              <p>
                {spotlightCounts.missingCount} résultat(s) ne sont plus dans le
                dressing chargé.
              </p>
            ) : null}
            {selection.source === "search_wardrobe" && (
              <small>Pièces proposées par la recherche.</small>
            )}
          </div>
          <button
            type="button"
            onClick={() => {
              setRequestedId(null)
              onClearSpotlight()
            }}
          >
            Tout afficher
          </button>
        </div>
      )}
      {unique.length === 0 ? (
        <div className="bo1-aya-gallery-empty" role="status">
          Your gallery is waiting for its first garment. Add a real piece to
          begin.
        </div>
      ) : (
        <div
          className={`bo1-aya-gallery-layout${
            radarOpen ? " is-radar-open" : ""
          }`}
        >
          {radarIsCurrent && selected ? (
            <BO1AyaDuplicateRadar
              key={selectedId}
              source={selected}
              imageUrl={imageUrl}
              onClose={() => setRadarOpen(false)}
            />
          ) : (
            <>
              <div className="bo1-aya-gallery-rooms">
                {mode === "overview" &&
                  bo1AyaGroupGarments(unique).map((group) => (
                    <BO1AyaGalleryStage
                      key={group.category}
                      category={group.category}
                      garments={group.garments}
                      selectedId={selectedId}
                      spotlightIds={spotlightIds}
                      spotlightActive={spotlightActive}
                      onSelect={setRequestedId}
                      imageUrl={imageUrl}
                    />
                  ))}
                {mode === "color" && (
                  <BO1AyaColorConstellation
                    garments={unique}
                    activeGroup={effectiveGroup}
                    onGroupChange={setActiveGroup}
                    selectedId={selectedId}
                    spotlightIds={spotlightIds}
                    spotlightActive={spotlightActive}
                    onSelect={setRequestedId}
                    imageUrl={imageUrl}
                  />
                )}
                {mode === "season" && (
                  <BO1AyaSeasonOrbit
                    garments={unique}
                    activeGroup={effectiveGroup}
                    onGroupChange={setActiveGroup}
                    selectedId={selectedId}
                    spotlightIds={spotlightIds}
                    spotlightActive={spotlightActive}
                    onSelect={setRequestedId}
                    imageUrl={imageUrl}
                  />
                )}
                {mode === "category" && (
                  <BO1AyaCategoryNebula
                    garments={unique}
                    activeGroup={effectiveGroup}
                    onGroupChange={setActiveGroup}
                    selectedId={selectedId}
                    spotlightIds={spotlightIds}
                    spotlightActive={spotlightActive}
                    onSelect={setRequestedId}
                    imageUrl={imageUrl}
                  />
                )}
              </div>
              {selected && (
                <BO1AyaGalleryDetailsPanel
                  garment={selected}
                  imageUrl={imageUrl}
                  onTryOn={onTryOn}
                  onOpenPassport={() => onOpenPassport(selectedId)}
                  onExploreSimilarities={() => {
                    setRadarSourceId(selectedId)
                    setRadarOpen(true)
                  }}
                />
              )}
            </>
          )}
        </div>
      )}
    </section>
  )
}
