import { customerText } from "../services/bo1_aya_englishCopy"
import {
  useCallback,
  useEffect,
  useRef,
  useState,
  lazy,
  Suspense,
  type ChangeEvent,
  type ComponentType,
  type InputHTMLAttributes,
  type ReactNode,
} from "react"
import { Plus, Shirt, Trash2 } from "lucide-react"
import type { Garment, Look } from "../data"
import BO1AyaWardrobeCard, {
  type BO1AyaButtonProps,
  type BO1AyaCardItem,
  type BO1AyaIconButtonProps,
} from "../components/bo1_aya/bo1_aya_WardrobeCard"
import BO1AyaAddPieceFlow from "../components/bo1_aya/bo1_aya_AddPieceFlow"
import BO1AyaFashionStudio3D from "../components/bo1_aya/bo1_aya_FashionStudio3D"
import BO1AyaWardrobeNavigation from "../components/bo1_aya/bo1_aya_WardrobeNavigation"
import BO1AyaWardrobeToolbar from "../components/bo1_aya/bo1_aya_WardrobeToolbar"
import BO1AyaFloatingAssistant from "../components/bo1_aya/bo1_aya_AyaFloatingAssistant"
import type { BO1AyaArrangeTarget } from "../components/bo1_aya/bo1_aya_wardrobeUXPolicy"
import "../components/bo1_aya/bo1_aya_WardrobeExperience.css"
import BO1AyaAgentChat from "../components/bo1_aya/bo1_aya_AgentChat"
import BO1AyaAIWardrobeGallery from "../components/bo1_aya/bo1_aya_AIWardrobeGallery"
import BO1AyaWardrobeInsights from "../components/bo1_aya/bo1_aya_WardrobeInsights"
import BO1AyaFashionUniverse from "../components/bo1_aya/bo1_aya_FashionUniverse"
import BO1AyaDigitalGarmentPassport from "../components/bo1_aya/bo1_aya_DigitalGarmentPassport"
import BO1Aya3DFallback, { BO1Aya3DBoundary } from "../components/bo1_aya/bo1_aya_3DFallback"
import { bo1AyaTranslateAttributeValue } from "../components/bo1_aya/bo1_aya_passportPolicy"
import { useBO1AyaWardrobe } from "../hooks/bo1_aya_useWardrobe"
import { bo1AyaWardrobeApi } from "../services/bo1_aya_wardrobeApi"
import type {
  BO1AyaGarment,
  BO1AyaFashionReview,
  BO1AyaGallerySelection,
  BO1AyaSearchHit,
} from "../types/bo1_aya_types"
import {
  bo1AyaResolveGallerySpotlight,
  bo1AyaStartGallerySpotlight,
  type BO1AyaGallerySpotlightState,
} from "../components/bo1_aya/bo1_aya_gallerySpotlight"
import { bo1AyaSeasonLabel, bo1AyaSeasonMatches } from "./bo1_aya_seasonPolicy"
import {
  bo1AyaBuildPassportTarget,
  bo1AyaIsTargetStale,
  type BO1AyaPassportAyaTarget,
} from "../components/bo1_aya/bo1_aya_passportAyaContextPolicy"

type Route = "wardrobe" | "stylist" | "colors" | "shopping" | "discover" | "planner" | "my-3d-closet"
const BO1AyaImmersiveWardrobe3D = lazy(() => import("../components/bo1_aya/bo1_aya_ImmersiveWardrobe3D"))
type TryOnItem = { name: string; image: string; details?: string }
type SharedUI = {
  Button: ComponentType<BO1AyaButtonProps>
  IconButton: ComponentType<BO1AyaIconButtonProps>
  Field: ComponentType<InputHTMLAttributes<HTMLInputElement> & {
    icon?: ReactNode
  }>
  Modal: ComponentType<{
    title: string
    children: ReactNode
    onClose: () => void
    wide?: boolean
  }>
  PageTitle: ComponentType<{
    eyebrow?: string
    title: string
    subtitle?: string
    action?: ReactNode
  }>
  Empty: ComponentType<{ title: string; copy: string; action?: ReactNode }>
  filePreview: (
    event: ChangeEvent<HTMLInputElement>,
    setter: (value: string) => void,
  ) => void
}
type Props = {
  wardrobe: Garment[]
  setWardrobe: (items: Garment[]) => void
  favorites: string[]
  setFavorites: (ids: string[]) => void
  saved: Look[]
  navigate: (route: Route) => void
  tryOn: (item: TryOnItem) => void
  notify: (message: string) => void
  ui: SharedUI
}

function view(item: BO1AyaGarment): BO1AyaCardItem {
  const category = item.metadata.category
  return {
    id: item.metadata.garment_id,
    name: [bo1AyaTranslateAttributeValue(category), item.metadata.color ? bo1AyaTranslateAttributeValue(item.metadata.color) : null].filter(Boolean).join(" · "),
    category: bo1AyaTranslateAttributeValue(category),
    color: item.metadata.color ? bo1AyaTranslateAttributeValue(item.metadata.color) : "Unknown",
    season: item.metadata.season || "Unknown",
    pattern: item.metadata.pattern ?? null,
    sleeve_length: item.metadata.sleeve_length ?? null,
    closure: item.metadata.closure ?? null,
    image: item.image_url ? bo1AyaWardrobeApi.imageUrl(item.image_url) : null,
  }
}

// In-memory round-trip state only; no saved item data or browser storage changes.
let closetReturnState: { query: string; category: string; color: string; season: string; tab: string; viewMode: "classic" | "gallery" | "insights" | "immersive" | "fashion" | "studio3d" } | null = null

export default function BO1AyaWardrobePage({
  saved,
  navigate,
  tryOn,
  notify,
  ui,
}: Props) {
  const { Button, IconButton, Modal, PageTitle, Empty } = ui
  const { items, loading, error, refresh } = useBO1AyaWardrobe()
  const wardrobe = items.map(view)
  const [returnState] = useState(() => closetReturnState)
  useEffect(() => { closetReturnState = null }, [])
  const [query, setQuery] = useState(returnState?.query ?? "")
  const [category, setCategory] = useState(returnState?.category ?? "All")
  const [color, setColor] = useState(returnState?.color ?? "All")
  const [season, setSeason] = useState(returnState?.season ?? "All")
  const [tab, setTab] = useState(returnState?.tab ?? "All Items")
  const [viewMode, setViewMode] = useState<"classic" | "gallery" | "insights" | "immersive" | "fashion" | "studio3d">(
    returnState?.viewMode ?? "classic",
  )
  const [insightsRevision, setInsightsRevision] = useState(0)
  const refreshWardrobe = useCallback(async () => {
    await refresh()
    setInsightsRevision((value) => value + 1)
  }, [refresh])
  const [scannerOpen, setScannerOpen] = useState(false)
  const [fashionUpdate, setFashionUpdate] = useState<{id: string; token: string} | null>(null)
  const [arrangeQueue, setArrangeQueue] = useState<string[]>([])
  const [fashionPending, setFashionPending] = useState(false)
  const [fashionAssignments, setFashionAssignments] = useState(new Map<string, BO1AyaFashionReview | null>())
  const [arrangeTarget, setArrangeTarget] = useState<BO1AyaArrangeTarget | null>(null)
  const arrange = (ids: string[]) => {
    if (!ids.length) return
    setArrangeQueue(ids.slice(1)); setArrangeTarget({ id: ids[0], token: crypto.randomUUID(), analyze: true })
    setSelectedPassportId(null); setDetail(null); setViewMode("fashion")
  }
  const finishArrangement = () => {
    if (arrangeQueue.length) { setArrangeTarget({ id: arrangeQueue[0], token: crypto.randomUUID(), analyze: true }); setArrangeQueue(q => q.slice(1)) }
    else setArrangeTarget(null)
  }
  const [detail, setDetail] = useState<BO1AyaCardItem | null>(null)
  const [selectedPassportId, setSelectedPassportId] = useState<string | null>(
    null,
  )
  useEffect(() => {
    if (
      !loading &&
      !error &&
      selectedPassportId &&
      !items.some((item) => item.metadata.garment_id === selectedPassportId)
    )
      setSelectedPassportId(null)
  }, [items, loading, error, selectedPassportId])
  const [chatOpen, setChatOpen] = useState(false)
  const [chatPrompt, setChatPrompt] = useState("")
  const [ayaTarget, setAyaTarget] = useState<BO1AyaPassportAyaTarget | null>(null)
  // Invalidate ayaTarget if the garment is no longer active after a refresh.
  useEffect(() => {
    if (!loading && !error && ayaTarget) {
      const activeIds = items.map((item) => item.metadata.garment_id)
      if (bo1AyaIsTargetStale(ayaTarget, activeIds)) setAyaTarget(null)
    }
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [items, loading, error])
  const [gallerySpotlight, setGallerySpotlight] =
    useState<BO1AyaGallerySpotlightState | null>(null)
  const activeGalleryRequest = useRef<{
    sessionId: string
    requestId: string
  } | null>(null)
  const [results, setResults] = useState<BO1AyaSearchHit[] | null>(null)
  const [searchError, setSearchError] = useState<string | null>(null)
  const [searchBusy, setSearchBusy] = useState(false)
  const beginGalleryRequest = useCallback(
    (sessionId: string, requestId: string) => {
      activeGalleryRequest.current = { sessionId, requestId }
      setGallerySpotlight(bo1AyaStartGallerySpotlight(sessionId, requestId))
    },
    [],
  )
  const resolveGalleryRequest = useCallback(
    (
      selection: BO1AyaGallerySelection | null,
      sessionId: string,
      requestId: string,
    ) => {
      const active = activeGalleryRequest.current
      if (
        !active ||
        active.sessionId !== sessionId ||
        active.requestId !== requestId
      )
        return
      activeGalleryRequest.current = null
      setGallerySpotlight((current) =>
        bo1AyaResolveGallerySpotlight(current, sessionId, requestId, selection),
      )
    },
    [],
  )
  const clearGallerySpotlight = useCallback(() => {
    activeGalleryRequest.current = null
    setGallerySpotlight(null)
  }, [])
  const categories = ["All", ...new Set(wardrobe.map(item => item.category))]
  const filtered = wardrobe.filter(
    (item) =>
      (results !== null || item.name.toLowerCase().includes(query.toLowerCase())) &&
      (category === "All" || item.category === category) &&
      (color === "All" || item.color === color) &&
      bo1AyaSeasonMatches(item.season, season) &&
      (results === null || results.some((hit) => hit.garment_id === item.id)),
  )

  async function runSearch(
    action: () => Promise<{ results: BO1AyaSearchHit[] }>,
  ) {
    setSearchBusy(true)
    setSearchError(null)
    try {
      setResults((await action()).results)
    } catch (failure) {
      setResults(null)
      setSearchError(
        failure instanceof Error ? failure.message : "Recherche impossible",
      )
    } finally {
      setSearchBusy(false)
    }
  }
  function score(id: string) {
    return results?.find((hit) => hit.garment_id === id)?.score
  }
  function requestDelete(item: BO1AyaCardItem) {
    setDetail(null)
    setChatOpen(true)
    const desc = [
      item.category,
      `color ${item.color}`,
      `season ${bo1AyaSeasonLabel(item.season)}`,
    ]
      .filter(Boolean)
      .join(", ")
    setChatPrompt(
      `I would like to remove this item from my wardrobe: ${item.name} (${desc}). Please request explicit confirmation.`,
    )
  }

  return (
    <div className="page bo1-ux">
      <PageTitle
        eyebrow="AYA · YOUR PERSONAL WARDROBE"
        title="The pieces that feel like you."
        subtitle="Find your favorites. Make room for something new."
        action={
          <Button onClick={() => setScannerOpen(true)}><Plus /> Add an Item</Button>
        }
      />
      <BO1AyaWardrobeNavigation value={viewMode} onChange={setViewMode} onCloset={() => {
        closetReturnState = { query, category, color, season, tab, viewMode }
        navigate("my-3d-closet")
      }}
        onOutfits={() => { setViewMode("classic"); setTab(t => t === "Outfits" ? "All Items" : "Outfits") }} />
      <BO1AyaFashionUniverse items={items} active={viewMode === "fashion"} loading={loading} error={error ? customerText(error) : null}
        target={arrangeTarget} onTargetDone={finishArrangement} onOpenArticle={setSelectedPassportId} fashionUpdate={fashionUpdate}
        onReviewPendingChange={setFashionPending} onAssignmentsChange={setFashionAssignments} onRefreshWardrobe={refreshWardrobe}
        onAdd={() => setScannerOpen(true)} onAskAya={() => setChatOpen(true)} />
      {fashionPending && viewMode !== "fashion" && <div className="bo1-ux-pending" role="status">A collection choice needs your attention. <button type="button" onClick={() => setViewMode("fashion")}>Resume Suggestion</button></div>}
      <BO1AyaFashionStudio3D active={viewMode === "studio3d"} />
      {viewMode === "classic" ? (
        <div className="wardrobe-layout">
          <section>
            {tab === "Outfits" && <div className="bo1-ux-section-head"><h2>Saved Outfits</h2><Button variant="ghost" onClick={() => setTab("All Items")}>Back to My Items</Button></div>}
            {tab === "Outfits" ? (
              <div className="saved-grid">
                {saved.length ? (
                  saved.map((look) => (
                    <button
                      type="button"
                      key={look.id}
                      className="saved-look"
                      onClick={() =>
                        tryOn({ name: look.name, image: look.image })
                      }
                    >
                      <img src={look.image} alt="" />
                      <span>{look.name}</span>
                    </button>
                  ))
                ) : (
                  <Empty
                    title="Your Outfits, Ready When You Are"
                    copy="Find outfits saved from across DressMe here."
                    action={
                      <Button onClick={() => navigate("stylist")}>
                        Meet Your Stylist
                      </Button>
                    }
                  />
                )}
              </div>
            ) : (
              <>
                <BO1AyaWardrobeToolbar query={query} onQuery={value => { setQuery(value); setResults(null) }}
                  category={category} onCategory={setCategory} categories={categories}
                  color={color} onColor={setColor} colors={[...new Set(wardrobe.map(i => i.color))]}
                  season={season} onSeason={setSeason} seasonLabel={bo1AyaSeasonLabel} busy={searchBusy}
                  onSearch={() => { if (query.trim() && !searchBusy) void runSearch(() => bo1AyaWardrobeApi.searchText(query.trim())) }}
                  onImage={file => void runSearch(() => bo1AyaWardrobeApi.searchImage(file))} />
                {results && (
                  <Button variant="ghost" onClick={() => setResults(null)}>
                    Clear Search
                  </Button>
                )}
                {searchBusy && <p role="status">Searching…</p>}
                {searchError && <p role="alert">{searchError}</p>}
                {loading ? (
                  <p role="status">Loading your items…</p>
                ) : error ? (
                  <div role="alert">
                    <p>{customerText(error)}</p>
                    <Button onClick={() => void refresh()}>Try Again</Button>
                  </div>
                ) : filtered.length ? (
                  <div className="garment-grid">
                    {filtered.map((item) => (
                      <div key={item.id}>
                        <BO1AyaWardrobeCard
                          item={item}
                          favorite={false}
                          onFavorite={() =>
                            notify(
                              "Saving favorites is not available yet.",
                            )
                          }
                          onOpen={() => setSelectedPassportId(item.id)}
                          onTry={() =>
                            item.image
                              ? tryOn({
                                  name: item.name,
                                  image: item.image,
                                  details: `${item.color} · ${item.category}`,
                                })
                              : notify(
                                  "This garment has no image for Virtual Try-On.",
                                )
                          }
                          Button={Button}
                          IconButton={IconButton}
                        />
                        {score(item.id) !== undefined && (
                          <details className="bo1-ux-advanced"><summary>Search Details</summary><small>Visual match score: {score(item.id)?.toFixed(3)} (not a measure of certainty)</small></details>
                        )}
                      </div>
                    ))}
                  </div>
                ) : (
                  <Empty
                    title={
                      wardrobe.length === 0
                        ? "Your Wardrobe Starts Here"
                        : "No Matching Items"
                    }
                    copy={
                      wardrobe.length === 0
                        ? "Add your first item photo to get started."
                        : "Try a different search or adjust your filters."
                    }
                    action={
                      <Button
                        onClick={() => {
                          setQuery("")
                          setCategory("All")
                          setColor("All")
                          setSeason("All")
                          setResults(null)
                        }}
                      >
                        Reset Filters
                      </Button>
                    }
                  />
                )}
              </>
            )}
          </section>

        </div>
      ) : viewMode === "fashion" || viewMode === "studio3d" ? null : viewMode === "insights" ? (
        <BO1AyaWardrobeInsights revision={insightsRevision} />
      ) : loading ? (
        <p role="status">Loading your items…</p>
      ) : error ? (
        <div role="alert">
          <p>{customerText(error)}</p>
          <Button onClick={() => void refresh()}>Try Again</Button>
        </div>
      ) : viewMode === "immersive" ? (
        <BO1Aya3DBoundary fallback={<BO1Aya3DFallback garments={items}
          reason="We could not load the 3D scene." onReturnToClassic={() => setViewMode("classic")}
          onOpenPassport={setSelectedPassportId} />}>
          <Suspense fallback={<p role="status">Loading your immersive view…</p>}>
            <BO1AyaImmersiveWardrobe3D garments={items} paused={selectedPassportId !== null}
              onOpenPassport={setSelectedPassportId} onReturnToClassic={() => setViewMode("classic")} />
          </Suspense>
        </BO1Aya3DBoundary>
      ) : (
        <BO1AyaAIWardrobeGallery garments={items}
          spotlight={gallerySpotlight}
          onClearSpotlight={clearGallerySpotlight}
          imageUrl={bo1AyaWardrobeApi.imageUrl}
          onOpenPassport={setSelectedPassportId}
          onTryOn={(name, image) => tryOn({ name, image })}
        />
      )}
      <BO1AyaFloatingAssistant open={chatOpen} obstructed={scannerOpen || !!selectedPassportId || !!detail || fashionPending}
        onToggle={() => setChatOpen(value => !value)}>
        <BO1AyaAgentChat initialPrompt={chatPrompt} onWardrobeChanged={refreshWardrobe}
          onGalleryRequestStart={beginGalleryRequest} onGallerySelection={resolveGalleryRequest}
          Button={Button} ayaTarget={ayaTarget} onClearTarget={() => setAyaTarget(null)} />
      </BO1AyaFloatingAssistant>
      {scannerOpen && <BO1AyaAddPieceFlow Button={Button} onClose={() => setScannerOpen(false)}
        onViewSaved={async id => {
          const current = await bo1AyaWardrobeApi.getGarment(id)
          const active = await bo1AyaWardrobeApi.listGarments()
          if (!active.some(item => item.metadata.garment_id === id))
            throw new Error("This item is no longer in your active wardrobe. Refresh and try again.")
          await refreshWardrobe()
          setQuery(""); setCategory("All"); setColor("All"); setSeason("All"); setTab("All Items")
          setViewMode("classic"); setDetail(view(current)); setScannerOpen(false)
        }}
        onAdded={refreshWardrobe} onFashionConfirmed={id => setFashionUpdate({id, token: crypto.randomUUID()})} imageUrl={bo1AyaWardrobeApi.imageUrl} />}
      {selectedPassportId && (
        <BO1AyaDigitalGarmentPassport
            onUpdated={() => { void refreshWardrobe() }}
          key={selectedPassportId}
          garmentId={selectedPassportId}
          fashionReview={fashionAssignments.get(selectedPassportId)}
          onClose={() => setSelectedPassportId(null)}
          onOpenPassport={setSelectedPassportId}
          onOpenExistingActions={(garment) => {
            setSelectedPassportId(null)
            setDetail(view(garment))
          }}
          onArrange={garment => arrange([garment.metadata.garment_id])}
          onTryOn={garment => tryOn({ name: view(garment).name, image: bo1AyaWardrobeApi.imageUrl(garment.image_url) })}
          onDelete={garment => { setAyaTarget(bo1AyaBuildPassportTarget(garment)); setSelectedPassportId(null); requestDelete(view(garment)) }}
          onAskAya={(garment) => {
            const target = bo1AyaBuildPassportTarget(garment)
            if (target) {
              setAyaTarget(target)
              setChatPrompt("")
            }
            setSelectedPassportId(null)
            setChatOpen(true)
          }}
        />
      )}
      {detail && (
        <Modal title={detail.name} onClose={() => setDetail(null)}>
          {detail.image ? (
            <img
              className="detail-image"
              src={detail.image}
              alt={detail.name}
            />
          ) : (
            <Shirt aria-label="Image unavailable" />
          )}
          <div className="detail-meta">
            <span>{detail.category}</span>
            <span>{detail.color}</span>
            <span>{bo1AyaSeasonLabel(detail.season)}</span>
            {detail.pattern && <span>Pattern: {detail.pattern}</span>}
            {detail.sleeve_length && (
              <span>Sleeves: {detail.sleeve_length}</span>
            )}
            {detail.closure && <span>Closure: {detail.closure}</span>}
          </div>
          <p>These details come from your saved item.</p>
          <div className="modal-actions">
            <Button
              onClick={() =>
                detail.image
                  ? tryOn({ name: detail.name, image: detail.image })
                  : notify("This garment has no image for Virtual Try-On.")
              }
            >
              Try This On
            </Button>
            <Button variant="outline" onClick={() => requestDelete(detail)}>
              <Trash2 /> Remove from Wardrobe
            </Button>
          </div>
          <Button
            variant="ghost"
            onClick={() =>
              void runSearch(() => bo1AyaWardrobeApi.similar(detail.id))
            }
          >
            Find Similar Items
          </Button>
        </Modal>
      )}
    </div>
  )
}
