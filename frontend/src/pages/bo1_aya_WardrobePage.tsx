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

type Route = "wardrobe" | "stylist" | "colors" | "shopping" | "discover" | "planner"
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
  const [query, setQuery] = useState("")
  const [category, setCategory] = useState("All")
  const [color, setColor] = useState("All")
  const [season, setSeason] = useState("All")
  const [tab, setTab] = useState("All Items")
  const [viewMode, setViewMode] = useState<"classic" | "gallery" | "insights" | "immersive" | "fashion">(
    "classic",
  )
  const [insightsRevision, setInsightsRevision] = useState(0)
  const refreshWardrobe = useCallback(async () => {
    await refresh()
    setInsightsRevision((value) => value + 1)
  }, [refresh])
  const [scannerOpen, setScannerOpen] = useState(false)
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
      `couleur ${item.color}`,
      `saison ${bo1AyaSeasonLabel(item.season)}`,
    ]
      .filter(Boolean)
      .join(", ")
    setChatPrompt(
      `Je souhaite supprimer ce vêtement de mon dressing : ${item.name} (${desc}). Demande une confirmation sécurisée.`,
    )
  }

  return (
    <div className="page bo1-ux">
      <PageTitle
        eyebrow="AYA · VOTRE DRESSING PERSONNEL"
        title="Les pièces qui vous ressemblent."
        subtitle="Retrouvez vos essentiels. Faites de la place à vos envies."
        action={
          <Button onClick={() => setScannerOpen(true)}><Plus /> Ajouter une pièce</Button>
        }
      />
      <BO1AyaWardrobeNavigation value={viewMode} onChange={setViewMode}
        onOutfits={() => { setViewMode("classic"); setTab(t => t === "Outfits" ? "All Items" : "Outfits") }} />
      <BO1AyaFashionUniverse items={items} active={viewMode === "fashion"} loading={loading} error={error}
        target={arrangeTarget} onTargetDone={finishArrangement} onOpenArticle={setSelectedPassportId}
        onReviewPendingChange={setFashionPending} onAssignmentsChange={setFashionAssignments} onRefreshWardrobe={refreshWardrobe}
        onAdd={() => setScannerOpen(true)} onAskAya={() => setChatOpen(true)} />
      {fashionPending && viewMode !== "fashion" && <div className="bo1-ux-pending" role="status">Un rangement attend votre décision. <button type="button" onClick={() => setViewMode("fashion")}>Reprendre la proposition</button></div>}
      {viewMode === "classic" ? (
        <div className="wardrobe-layout">
          <section>
            {tab === "Outfits" && <div className="bo1-ux-section-head"><h2>Mes tenues enregistrées</h2><Button variant="ghost" onClick={() => setTab("All Items")}>Revenir aux pièces</Button></div>}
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
                    title="Vos tenues vous attendent"
                    copy="Retrouvez ici les tenues enregistrées depuis les autres espaces DressMe."
                    action={
                      <Button onClick={() => navigate("stylist")}>
                        Découvrir mon styliste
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
                    Effacer la recherche
                  </Button>
                )}
                {searchBusy && <p role="status">Recherche en cours…</p>}
                {searchError && <p role="alert">{searchError}</p>}
                {loading ? (
                  <p role="status">Chargement de vos pièces…</p>
                ) : error ? (
                  <div role="alert">
                    <p>{error}</p>
                    <Button onClick={() => void refresh()}>Réessayer</Button>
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
                              "Favorites are not yet stored by the BO1 API.",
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
                          <details className="bo1-ux-advanced"><summary>Détails de la recherche</summary><small>Similarité cosinus : {score(item.id)?.toFixed(3)} (pas une probabilité)</small></details>
                        )}
                      </div>
                    ))}
                  </div>
                ) : (
                  <Empty
                    title={
                      wardrobe.length === 0
                        ? "Votre dressing commence ici"
                        : "Aucune pièce ne correspond"
                    }
                    copy={
                      wardrobe.length === 0
                        ? "Ajoutez la photo d’une première pièce pour commencer."
                        : "Essayez une autre recherche ou modifiez les filtres."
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
                        Réinitialiser les filtres
                      </Button>
                    }
                  />
                )}
              </>
            )}
          </section>

        </div>
      ) : viewMode === "fashion" ? null : viewMode === "insights" ? (
        <BO1AyaWardrobeInsights revision={insightsRevision} />
      ) : loading ? (
        <p role="status">Chargement de vos pièces…</p>
      ) : error ? (
        <div role="alert">
          <p>{error}</p>
          <Button onClick={() => void refresh()}>Réessayer</Button>
        </div>
      ) : viewMode === "immersive" ? (
        <BO1Aya3DBoundary fallback={<BO1Aya3DFallback garments={items}
          reason="La scène 3D n’a pas pu être chargée." onReturnToClassic={() => setViewMode("classic")}
          onOpenPassport={setSelectedPassportId} />}>
          <Suspense fallback={<p role="status">Chargement du mode immersif…</p>}>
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
        onAdded={refreshWardrobe} onArrange={arrange} imageUrl={bo1AyaWardrobeApi.imageUrl} />}
      {selectedPassportId && (
        <BO1AyaDigitalGarmentPassport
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
          <p>Les informations proviennent de votre fiche enregistrée.</p>
          <div className="modal-actions">
            <Button
              onClick={() =>
                detail.image
                  ? tryOn({ name: detail.name, image: detail.image })
                  : notify("This garment has no image for Virtual Try-On.")
              }
            >
              Essayer cette pièce
            </Button>
            <Button variant="outline" onClick={() => requestDelete(detail)}>
              <Trash2 /> Retirer du dressing
            </Button>
          </div>
          <Button
            variant="ghost"
            onClick={() =>
              void runSearch(() => bo1AyaWardrobeApi.similar(detail.id))
            }
          >
            Trouver des pièces similaires
          </Button>
        </Modal>
      )}
    </div>
  )
}
