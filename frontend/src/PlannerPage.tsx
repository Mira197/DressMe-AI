import { WeekRepair } from "./WeekRepair"
import { useEffect, useMemo, useRef, useState, type FormEvent } from "react"
import { AlertCircle, ArrowRight, CalendarDays, Check, ChevronDown, CloudSun, History, LoaderCircle, MapPin, Plus, RefreshCw, Shirt, SlidersHorizontal, Sparkles, Luggage, Trash2 } from "lucide-react"
import "./PlannerPage.css"
import { PlannerProgress, WeekCalendar, RevisionComparison } from "./PlannerViews"
import { PlanBForm, PlanBResult, defaultScenarioWeather } from "./PlanBViews"

type Mode = "event" | "week" | "packing"
type CatalogId = "demo" | "products" | "partners"
type Occasion = "university" | "work" | "casual" | "dinner" | "formal" | "outdoor" | "eid" | "ramadan" | "wedding" | "henna" | "graduation" | "sport" | "beach"
type Weather = { temperature_c: number; rain_probability: number; wind_kph: number; source?: string }
type PlannerEvent = { id: string; title: string; date: string; city: string; occasion: Occasion; outdoor: boolean; manual_weather?: Weather }
export type PackingScenario = { id: string; label: string; weather_by_event: Record<string, Weather> }
export type PlanB = { source: string; total_pairs: number; covered_pairs: number; piece_delta?: number; additional_item_ids: string[]; removed_item_ids: string[]; baseline: { status: string; packing_item_ids: string[]; covered_pairs: number; assignments: Assignment[] }; scenarios: { id: string; label: string; kind: string; weather_by_event: Record<string, Weather>; availability: { event_id: string; admissible_count: number; reasons: string[] }[]; assignments: Assignment[] }[] }
type DraftEvent = PlannerEvent & { manual: boolean }
type PlannerRequest = { mode: Mode; catalog_id?: CatalogId; events: PlannerEvent[]; preferred_styles: string[]; excluded_item_ids: string[]; max_pieces: number; packing_scenarios?: PackingScenario[] }
export type Garment = { id: string; name: string; category: string; image_url: string; styles: string[]; available: boolean }
type Catalog = { id?: CatalogId; name?: string; description?: string; source_url?: string; garments: Garment[]; outfits: { id: string; name: string; item_ids: string[] }[]; demo: boolean; choices?: { id: CatalogId; name: string; available: boolean; reason?: string }[] }
type Option = { outfit_id: string; name: string; item_ids: string[]; score: number; scores: { occasion: number; weather: number; preferences: number; visual: number | null }; reasons: string[] }
type Assignment = { event_id: string; selected_outfit_id: string; options: Option[] }
type Source = { id: string; title: string; text: string; score: number; source?: string; review_status?: string }
type Suggestion = { id: string; title: string; description: string; changes: { max_pieces?: number; excluded_item_ids?: string[] }; verified: boolean }
type Result = { plan_b?: PlanB; mode: Mode; status: "optimal" | "feasible" | "infeasible" | "unknown"; assignments: Assignment[]; packing_item_ids: string[]; constraints: string[]; suggestions?: Suggestion[]; solver?: { status: string }; explanation?: string; contexts?: { event_id: string; weather: Weather; sources: Source[] }[]; warnings?: string[] }
export type Job = { display_name?: string; revision?: { parent_id: string; root_id: string; number: number; baseline: { request: PlannerRequest; result?: Result } }; id: string; status: "queued" | "running" | "completed" | "needs_input" | "failed"; created_at?: string; request: PlannerRequest; catalog?: Catalog; packed_item_ids?: string[]; result?: Result; error?: string; needs_input?: { event_id: string; reason: string }[]; trace?: unknown[]; phase?: string; context?: Result["contexts"]; progress?: Record<string, { status: string; processed?: number; total?: number }>; runtime?: { ollama_model?: string; rag_model?: string } }

const modes = [
  { id: "event" as const, title: "Un événement", description: "La tenue qui va avec le moment.", icon: Sparkles },
  { id: "week" as const, title: "Ma semaine", description: "Un peu de variété, chaque jour.", icon: CalendarDays },
  { id: "packing" as const, title: "Ma valise", description: "Plus de possibilités, moins de pièces.", icon: Luggage },
]
const occasions: Record<Occasion, string> = { university: "Université", work: "Travail", casual: "Sortie décontractée", dinner: "Dîner", formal: "Événement habillé", outdoor: "Activité dehors", eid: "Aïd / visite familiale", ramadan: "Soirée de Ramadan / iftar", wedding: "Mariage (invité)", henna: "Soirée de henna", graduation: "Remise de diplôme", sport: "Séance de sport", beach: "Balade en bord de mer" }
const styles: Record<string, string> = { casual: "Décontracté", minimal: "Minimaliste", classic: "Classique", romantic: "Romantique", traditional: "Traditionnel tunisien", elegant: "Élégant", sporty: "Sportif" }
const statuses: Record<Job["status"], string> = { queued: "En attente", running: "En cours", completed: "Terminé", needs_input: "Météo à préciser", failed: "À réessayer" }
const dateFormatter = new Intl.DateTimeFormat("fr-FR", { weekday: "long", day: "numeric", month: "long" })
const dateOf = (value: string) => new Date(`${value}T12:00:00`)
const formatDate = (value: string) => value && Number.isFinite(dateOf(value).getTime()) ? dateFormatter.format(dateOf(value)) : "Date à préciser"
const isoDate = (date: Date) => `${date.getFullYear()}-${String(date.getMonth() + 1).padStart(2, "0")}-${String(date.getDate()).padStart(2, "0")}`
const addDays = (value: string, days: number) => { const next = dateOf(value); next.setDate(next.getDate() + days); return isoDate(next) }
const tomorrow = () => addDays(isoDate(new Date()), 1)
const freshEvent = (date = tomorrow(), city = "Tunis"): DraftEvent => ({ id: crypto.randomUUID(), title: "", date, city, occasion: "university", outdoor: false, manual: false })
const active = (job: Job | null) => job?.status === "running" || job?.status === "queued"
const toggle = (values: string[], value: string) => values.includes(value) ? values.filter(x => x !== value) : [...values, value]
const message = (error: unknown) => error instanceof Error ? error.message : "La demande n’a pas abouti. Réessayez."

async function api<T>(path: string, init: RequestInit = {}): Promise<T> {
  let response: Response
  try { response = await fetch(`/api/planner${path}`, { ...init, headers: { "Content-Type": "application/json", ...init.headers } }) }
  catch (error) { if (error instanceof DOMException && error.name === "AbortError") throw error; throw new Error("Le service DressMe est inaccessible. Vérifiez qu’il est démarré, puis réessayez.") }
  const body = await response.json().catch(() => null)
  if (!response.ok) {
    const detail = body?.detail
    const readable = typeof detail === "string" ? detail : Array.isArray(detail) ? detail.map((x: { msg?: string }) => x.msg || "Champ invalide").join(" · ") : body?.error
    throw new Error(readable || `Le service a retourné une erreur (${response.status}). Réessayez.`)
  }
  return body as T
}

function validate(events: DraftEvent[], mode: Mode): string | null {
  if (!events.length) return "Ajoutez au moins une activité."
  if (events.some(event => !event.date || !event.city.trim())) return "Renseignez la date et la ville de chaque activité."
  if (mode === "event" && events.length !== 1) return "Ce parcours concerne un seul événement."
  const dates = events.map(event => event.date).sort()
  if (Date.parse(dates[dates.length - 1]) - Date.parse(dates[0]) > 6 * 86400000) return "Les activités doivent tenir dans une période de sept jours."
  if (events.length > 14 || dates.some(date => dates.filter(other => other === date).length > 2)) return "Prévoyez au maximum deux activités par jour et quatorze au total."
  return null
}

function GarmentPhoto({ garment, className = "" }: { garment?: Garment; className?: string }) {
  const [failed, setFailed] = useState(false)
  useEffect(() => setFailed(false), [garment?.image_url])
  if (!garment || failed || !garment.image_url) return <span className={`bo6-photo-placeholder ${className}`} aria-label={garment?.name || "Photo indisponible"}><Shirt /></span>
  return <img className={className} src={garment.image_url} alt={garment.name} loading="lazy" onError={() => setFailed(true)} />
}

function ScoreBreakdown({ option }: { option: Option }) {
  const parts = [
    { key: "occasion", title: "Occasion", weight: 35 },
    { key: "weather", title: "Météo", weight: 30 },
    { key: "preferences", title: "Vos préférences", weight: 20 },
    { key: "visual", title: "Style visuel", weight: 15 },
  ] as const
  const totalWeight = option.scores.visual == null ? 85 : 100
  return <div className="bo6-score-bars">{parts.map(part => {
    const value = option.scores[part.key]
    return <div key={part.key}><span>{part.title}<small>{value == null ? "Non calculé" : `${Math.round(part.weight / totalWeight * 100)} % du score`}</small></span>
      {value == null ? <span aria-label="Score visuel non calculé">—</span> : <meter min="0" max="100" value={value} aria-label={part.title} />}
      <b>{value == null ? "—" : Math.round(value)}</b></div>
  })}</div>
}

export default function PlannerPage() {
  const [revisionParent, setRevisionParent] = useState<Job | null>(null)
  const [mode, setMode] = useState<Mode>("event")
  const [events, setEvents] = useState<DraftEvent[]>(() => [freshEvent()])
  const [preferred, setPreferred] = useState<string[]>(["casual", "minimal"])
  const [excluded, setExcluded] = useState<string[]>([])
  const [maxPieces, setMaxPieces] = useState(8)
  const [planBEnabled, setPlanBEnabled] = useState(false)
  const [packingScenarios, setPackingScenarios] = useState<PackingScenario[]>([])
  const [catalog, setCatalog] = useState<Catalog | null>(null)
  const [catalogId, setCatalogId] = useState<CatalogId>("products")
  const [loadingCatalog, setLoadingCatalog] = useState(true)
  const [history, setHistory] = useState<Job[]>([])
  const [showLegacyExamples, setShowLegacyExamples] = useState(false)
  const [historyExpanded, setHistoryExpanded] = useState(false)
  const [job, setJob] = useState<Job | null>(null)
  const [loading, setLoading] = useState(true)
  const [submitting, setSubmitting] = useState(false)
  const [selecting, setSelecting] = useState(false)
  const [error, setError] = useState("")
  const [pollError, setPollError] = useState("")
  const [notice, setNotice] = useState("")
  const [reload, setReload] = useState(0)
  const [pollRetry, setPollRetry] = useState(0)
  const [renaming, setRenaming] = useState(false)
  const [editingName, setEditingName] = useState(false)
  const [nameDraft, setNameDraft] = useState("")
  useEffect(() => setEditingName(false), [job?.id])
  const [packingSaving, setPackingSaving] = useState(false)
  const [packingError, setPackingError] = useState("")
  const [packingNotice, setPackingNotice] = useState("")
  const operation = useRef<AbortController | null>(null)
  const formRef = useRef<HTMLFormElement>(null)
  const resultCatalog = job?.catalog || revisionParent?.catalog || catalog
  const garments = useMemo(() => new Map(resultCatalog?.garments.map(item => [item.id, item]) || []), [resultCatalog])
  const visibleEvents = mode === "event" ? events.slice(0, 1) : events
  const busy = submitting || renaming || active(job)
  const legacyExample = (item: Job) => !!item.catalog?.garments.some(garment => garment.image_url.startsWith("https://images.unsplash.com/"))
  const legacyCount = history.filter(legacyExample).length
  const visibleHistory = history.filter(item => showLegacyExamples || !legacyExample(item) || item.id === job?.id)

  useEffect(() => () => operation.current?.abort(), [])
  useEffect(() => {
    const controller = new AbortController()
    setLoading(true); setError("")
    api<{ jobs: Job[] }>("/jobs", { signal: controller.signal }).then(nextHistory => {
      setHistory(nextHistory.jobs)
      let saved: string | null = null
      try { saved = localStorage.getItem("dressme-bo6-last-job") } catch { /* History remains available from the server. */ }
      const previous = nextHistory.jobs.find(item => item.id === saved)
      if (previous) restoreJob(previous)
    }).catch(error => { if (!controller.signal.aborted) setError(message(error)) }).finally(() => { if (!controller.signal.aborted) setLoading(false) })
    return () => controller.abort()
  }, [reload])

  useEffect(() => {
    const controller = new AbortController()
    setLoadingCatalog(true)
    api<Catalog>(`/catalog?catalog_id=${catalogId}`, { signal: controller.signal }).then(next => {
      if (!controller.signal.aborted) setCatalog(next)
    }).catch(error => { if (!controller.signal.aborted) { setCatalog(null); setError(message(error)) } })
      .finally(() => { if (!controller.signal.aborted) setLoadingCatalog(false) })
    return () => controller.abort()
  }, [catalogId, reload])

  useEffect(() => {
    if (!job || !active(job)) return
    const id = job.id
    const controller = new AbortController()
    let timer: ReturnType<typeof setTimeout> | undefined
    setPollError("")
    const poll = async () => {
      try {
        const next = await api<Job>(`/jobs/${id}`, { signal: controller.signal })
        if (controller.signal.aborted) return
        setJob(next)
        setHistory(previous => [next, ...previous.filter(item => item.id !== id)])
        if (active(next)) timer = setTimeout(poll, 2000)
      } catch (error) { if (!controller.signal.aborted) setPollError(message(error)) }
    }
    timer = setTimeout(poll, 1000)
    return () => { controller.abort(); clearTimeout(timer) }
  }, [job?.id, job?.status, pollRetry])

  function restoreJob(next: Job) {
    operation.current?.abort()
    setRevisionParent(null)
    setJob(next); setMode(next.request.mode); setEvents(next.request.events.map(event => ({ ...event, manual: !!event.manual_weather })))
    setCatalogId(next.request.catalog_id || "demo")
    setPlanBEnabled(!!next.request.packing_scenarios?.length); setPackingScenarios(next.request.packing_scenarios || [])
    setPreferred(next.request.preferred_styles); setExcluded(next.request.excluded_item_ids); setMaxPieces(next.request.max_pieces)
    setError(""); setPollError(""); setNotice("")
    setPackingError(""); setPackingNotice("")
    try { localStorage.setItem("dressme-bo6-last-job", next.id) } catch { /* Server history is authoritative. */ }
  }

  function changeMode(next: Mode) {
    setRevisionParent(null)
    setMode(next); setJob(null); setNotice(""); setError(""); setPollError("")
    setPackingError(""); setPackingNotice("")
    try { localStorage.removeItem("dressme-bo6-last-job") } catch { /* Optional browser preference. */ }
  }

  function updateEvent(id: string, patch: Partial<DraftEvent>) { setEvents(previous => previous.map(event => event.id === id ? { ...event, ...patch } : event)) }

  function changeCatalog(next: CatalogId) {
    setRevisionParent(null)
    setCatalogId(next); setExcluded([]); setJob(null); setError(""); setNotice(""); setPollError("")
    setPackingError(""); setPackingNotice("")
    try { localStorage.removeItem("dressme-bo6-last-job") } catch { /* Optional browser preference. */ }
  }

  function addEvent() {
    const sorted = events.map(event => event.date).filter(Boolean).sort()
    const first = sorted[0] || tomorrow()
    const last = sorted[sorted.length - 1] || first
    const nextDate = Date.parse(last) - Date.parse(first) < 6 * 86400000 ? addDays(last, 1) : Array.from({ length: 7 }, (_, i) => addDays(first, i)).find(date => events.filter(event => event.date === date).length < 2) || last
    setEvents(previous => [...previous, freshEvent(nextDate, previous[0]?.city || "Tunis")])
  }

  function editPlan(original: Job) {
    restoreJob(original)
    setRevisionParent(original); setJob(null)
    setNotice("Modifiez les activités, les préférences ou les exclusions, puis lancez le calcul. Le plan original sera conservé ; la checklist de la nouvelle valise repartira vide.")
    try { localStorage.removeItem("dressme-bo6-last-job") } catch { /* Optional preference. */ }
    formRef.current?.scrollIntoView({ behavior: "smooth", block: "start" })
  }

  async function submit(event: FormEvent) {
    event.preventDefault()
    if (packingSaving) return
    const invalid = validate(visibleEvents, mode)
    if (invalid) { setError(invalid); return }
    operation.current?.abort()
    const controller = new AbortController(); operation.current = controller
    if (!revisionParent && (loadingCatalog || catalog?.id !== catalogId)) return
    const scenarios = packingScenarios.map(scenario => ({ ...scenario, weather_by_event: Object.fromEntries(visibleEvents.map(event => [event.id, scenario.weather_by_event[event.id] || defaultScenarioWeather(scenario.id)])) }))
    const request: PlannerRequest = { mode, catalog_id: catalogId, events: visibleEvents.map(({ manual, manual_weather, ...event }) => ({ ...event, title: event.title.trim() || occasions[event.occasion], city: event.city.trim(), ...(manual ? { manual_weather } : {}) })), preferred_styles: preferred, excluded_item_ids: excluded, max_pieces: maxPieces, ...(mode === "packing" && planBEnabled ? { packing_scenarios: scenarios } : {}) }
    setSubmitting(true); setError(""); setNotice(""); setPollError("")
    setPackingError(""); setPackingNotice("")
    try {
      const created = await api<Job>(revisionParent ? `/jobs/${revisionParent.id}/revisions` : "/jobs", { method: "POST", body: JSON.stringify(request), signal: controller.signal })
      if (controller.signal.aborted) return
      const next = { ...created, request }
      setRevisionParent(null); setJob(next); setHistory(previous => [next, ...previous])
      try { localStorage.setItem("dressme-bo6-last-job", next.id) } catch { /* Optional browser preference. */ }
    } catch (error) { if (!controller.signal.aborted) setError(message(error)) }
    finally { if (!controller.signal.aborted) setSubmitting(false) }
  }

  async function selectOutfit(eventId: string, outfitId: string, scenarioId = "primary") {
    if (!job || packingSaving) return
    operation.current?.abort()
    const controller = new AbortController(); operation.current = controller
    setSelecting(true); setError(""); setNotice("")
    try {
      const next = await api<Job>(`/jobs/${job.id}/selection`, { method: "PUT", body: JSON.stringify({ event_id: eventId, outfit_id: outfitId, scenario_id: scenarioId }), signal: controller.signal })
      if (controller.signal.aborted) return
      setJob(next); setHistory(previous => previous.map(item => item.id === next.id ? next : item)); setNotice("Votre choix a été enregistré.")
    } catch (error) { if (!controller.signal.aborted) setError(message(error)) }
    finally { if (!controller.signal.aborted) setSelecting(false) }
  }

  async function renamePlan() {
    if (!job || renaming || packingSaving || selecting) return
    setRenaming(true); setError("")
    try {
      const next = await api<Job>(`/jobs/${job.id}/name`, { method: "PUT", body: JSON.stringify({ name: nameDraft.trim() }) })
      setJob(next); setHistory(previous => previous.map(item => item.id === next.id ? next : item))
      setEditingName(false); setNotice("Le nom du plan a été enregistré.")
    } catch (error) { setError(message(error)) }
    finally { setRenaming(false) }
  }

  async function setPackingItem(itemId: string, checked: boolean) {
    if (!job || packingSaving || selecting) return
    const controller = new AbortController(); operation.current = controller
    setPackingSaving(true); setPackingError(""); setPackingNotice("")
    try {
      const next = await api<Job>(`/jobs/${job.id}/packing/items/${encodeURIComponent(itemId)}`, {
        method: "PUT", body: JSON.stringify({ packed: checked }), signal: controller.signal,
      })
      if (controller.signal.aborted) return
      setJob(next); setHistory(previous => previous.map(item => item.id === next.id ? next : item))
      setPackingNotice("Checklist enregistrée sur ce PC.")
    } catch (error) {
      if (!controller.signal.aborted) setPackingError(`Impossible de confirmer l’enregistrement de la checklist. ${message(error)} Rechargez le plan pour vérifier son état.`)
    } finally { if (!controller.signal.aborted) setPackingSaving(false) }
  }

  function supplyWeather() {
    if (!job) return
    const missing = new Set(job.needs_input?.map(item => item.event_id) || [])
    setEvents(job.request.events.map(event => ({ ...event, manual: !!event.manual_weather || !missing.size || missing.has(event.id), manual_weather: event.manual_weather || { temperature_c: 20, rain_probability: 0, wind_kph: 10 } })))
    formRef.current?.scrollIntoView({ behavior: "smooth", block: "start" })
  }

  function applySuggestion(suggestion: Suggestion) {
    if (!job || !suggestion.verified || packingSaving || selecting) return
    editPlan(job)
    if (suggestion.changes.max_pieces != null) setMaxPieces(suggestion.changes.max_pieces)
    if (suggestion.changes.excluded_item_ids) setExcluded(suggestion.changes.excluded_item_ids)
    setJob(null)
    setNotice("Ajustement appliqué au formulaire. Vérifiez les valeurs puis calculez une nouvelle version ; le plan original est conservé.")
    try { localStorage.removeItem("dressme-bo6-last-job") } catch { /* Optional preference. */ }
    formRef.current?.scrollIntoView({ behavior: "smooth", block: "start" })
  }

  const result = job?.result
  const orderedAssignments = [...(result?.assignments || [])].sort((a, b) => (job?.request.events.find(event => event.id === a.event_id)?.date || "").localeCompare(job?.request.events.find(event => event.id === b.event_id)?.date || ""))
  const packedForJob = job?.packed_item_ids || []

  return <div className="page bo6-page">
    <header className="bo6-header"><div><span className="eyebrow">Life & Style Planner</span><h1>Vos journées.<br /><em>Votre style.</em></h1><p>Une occasion, une semaine ou une escapade.<br className="bo6-desktop-break" /> Faites de la place aux tenues que vous possédez déjà.</p></div><div className="bo6-header-mark" aria-hidden="true"><CalendarDays /><span>Bien prévoir.<br />Mieux profiter.</span><Sparkles /></div></header>
    <div className="bo6-demo"><Shirt /><span>{catalog ? `${catalog.garments.length} vêtements · ${catalog.outfits.length} combinaisons` : "Garde-robe de démonstration"}<small>{catalog?.demo ? "Catalogue d’exemple" : "Garde-robe connectée"}</small></span><span className={`bo6-service-dot ${catalog ? "ready" : ""}`} />{loadingCatalog ? "Connexion…" : catalog ? "Connecté" : "Hors connexion"}</div>
    <label className="bo6-label bo6-catalog-choice">Garde-robe utilisée<select value={catalogId} disabled={busy || selecting || packingSaving || loadingCatalog || !!revisionParent} onChange={e => changeCatalog(e.target.value as CatalogId)}>{(catalog?.choices || [{ id: "demo", name: "Démonstration originale", available: true }]).map(choice => <option key={choice.id} value={choice.id} disabled={!choice.available}>{({ demo: "Exemple classique", products: "Exemple étendu", partners: "Ma garde-robe connectée" })[choice.id]}{!choice.available && " — indisponible"}</option>)}</select>{catalog?.source_url && <small>Photos : <a href={catalog.source_url} target="_blank" rel="noreferrer">Fashion Product Images — Hugging Face</a></small>}</label>
    <nav className="bo6-modes" aria-label="Type de planification">{modes.map(item => <button key={item.id} type="button" className={mode === item.id ? "active" : ""} aria-pressed={mode === item.id} onClick={() => changeMode(item.id)} disabled={submitting || selecting || packingSaving || !!revisionParent}><item.icon /><span><strong>{item.title}</strong><small>{item.description}</small></span><ArrowRight /></button>)}</nav>

    {error && <div className="bo6-alert error" role="alert"><AlertCircle /><div><strong>La demande n’a pas abouti</strong><p>{error}</p>{!catalog && <button type="button" className="bo6-text-button" onClick={() => setReload(value => value + 1)}><RefreshCw /> Réessayer la connexion</button>}</div></div>}
    {notice && <div className="bo6-alert success" role="status"><Check /><p>{notice}</p></div>}

    <div className="bo6-workspace">
      <form ref={formRef} onSubmit={submit} className="bo6-form panel">
        {revisionParent && <div className="bo6-alert"><History /><div><strong>Nouvelle version de votre plan</strong><p>La garde-robe reste celle du plan original. Vos modifications seront enregistrées dans un nouveau plan.</p><button type="button" className="btn btn-outline" disabled={submitting} onClick={() => restoreJob(revisionParent)}>Annuler et revoir l’original</button></div></div>}
        <div className="bo6-section-title"><span className="bo6-step">01</span><div><h2>{mode === "event" ? "Quel est le programme ?" : mode === "week" ? "Dessinez votre semaine" : "Préparez votre escapade"}</h2><p>{mode === "event" ? "Les bons détails font les bonnes tenues." : "Jusqu’à sept jours, avec deux activités par jour."}</p></div></div>
        <fieldset disabled={busy || packingSaving || selecting} className="bo6-fieldset">
          <div className="bo6-events">{visibleEvents.map((event, index) => <section className="bo6-event-form" key={event.id} aria-label={`Activité ${index + 1}`}>
            <div className="bo6-event-heading"><span><CalendarDays />{formatDate(event.date)}</span>{mode !== "event" && visibleEvents.length > 1 && <button type="button" className="bo6-remove" aria-label={`Supprimer l’activité ${index + 1}`} onClick={() => setEvents(previous => previous.filter(item => item.id !== event.id))}><Trash2 /></button>}</div>
            <div className="bo6-form-grid"><label className="bo6-label bo6-wide">Nom de l’activité <span>facultatif</span><input value={event.title} maxLength={100} onChange={e => updateEvent(event.id, { title: e.target.value })} placeholder="Cours du matin, dîner entre amis…" /></label>
              <label className="bo6-label">Date<input type="date" required value={event.date} onChange={e => updateEvent(event.id, { date: e.target.value })} /></label>
              <label className="bo6-label">Ville<input required maxLength={100} value={event.city} onChange={e => updateEvent(event.id, { city: e.target.value })} placeholder="Tunis" /></label>
              <label className="bo6-label bo6-wide">Occasion<select value={event.occasion} onChange={e => updateEvent(event.id, { occasion: e.target.value as Occasion })}>{Object.entries(occasions).map(([key, name]) => <option key={key} value={key}>{name}</option>)}</select></label>
            </div>
            <div className="bo6-checkbox-row"><label><input type="checkbox" checked={event.outdoor} onChange={e => updateEvent(event.id, { outdoor: e.target.checked })} />Activité à l’extérieur</label><label><input type="checkbox" checked={event.manual} onChange={e => updateEvent(event.id, { manual: e.target.checked, manual_weather: event.manual_weather || { temperature_c: 20, rain_probability: 0, wind_kph: 10 } })} />Saisir la météo</label></div>
            {event.manual ? <div className="bo6-weather-entry"><p><CloudSun /> Météo manuelle : ajustez ces valeurs à vos prévisions.</p><div className="bo6-weather-fields">{([{ key: "temperature_c", label: "Température (°C)", min: -40, max: 55 }, { key: "rain_probability", label: "Pluie (%)", min: 0, max: 100 }, { key: "wind_kph", label: "Vent (km/h)", min: 0, max: 200 }] as const).map(field => <label key={field.key} className="bo6-label">{field.label}<input type="number" required min={field.min} max={field.max} step="1" value={event.manual_weather?.[field.key] ?? 0} onChange={e => updateEvent(event.id, { manual_weather: { ...(event.manual_weather || { temperature_c: 20, rain_probability: 0, wind_kph: 10 }), [field.key]: Number(e.target.value) } })} /></label>)}</div></div> : <p className="bo6-weather-hint"><CloudSun /> Prévisions recherchées pour cette date et cette ville.</p>}
          </section>)}</div>
          {mode !== "event" && <button type="button" className="bo6-add" onClick={addEvent} disabled={visibleEvents.length >= 14}><Plus /> Ajouter une activité <small>{visibleEvents.length}/14</small></button>}
          {mode === "packing" && <label className="bo6-cap"><Luggage /><span><strong>Votre limite de bagage</strong><small>Vêtements, chaussures et accessoires inclus.</small></span><input aria-label="Nombre maximal de pièces" type="number" min="1" max="100" required value={maxPieces} onChange={e => setMaxPieces(Number(e.target.value))} /><span>pièces</span></label>}
          {mode === "packing" && <PlanBForm enabled={planBEnabled} scenarios={packingScenarios} events={visibleEvents} onToggle={enabled => { setPlanBEnabled(enabled); if (enabled && packingScenarios.length !== 2) setPackingScenarios([{ id: "cold", label: "Temps plus froid", weather_by_event: {} }, { id: "rain", label: "Temps pluvieux", weather_by_event: {} }]) }} onChange={setPackingScenarios} />}
          <details className="bo6-preferences" open><summary><SlidersHorizontal />Vos préférences<ChevronDown /></summary><div className="bo6-preferences-body"><span className="bo6-label">Votre humeur stylistique</span><div className="bo6-style-chips">{Object.entries(styles).map(([key, name]) => <button key={key} type="button" aria-pressed={preferred.includes(key)} className={preferred.includes(key) ? "active" : ""} onClick={() => setPreferred(previous => toggle(previous, key))}>{preferred.includes(key) && <Check />}{name}</button>)}</div><span className="bo6-label">Pièces à laisser de côté <span>facultatif</span></span><div className="bo6-exclusions">{(revisionParent?.catalog || catalog)?.garments.map(item => <label key={item.id} className={excluded.includes(item.id) ? "excluded" : ""}><input type="checkbox" checked={excluded.includes(item.id)} onChange={() => setExcluded(previous => toggle(previous, item.id))} /><GarmentPhoto garment={item} /><span>{item.name}{!item.available && <small>Indisponible</small>}</span></label>) || <p>La garde-robe apparaîtra après la connexion.</p>}</div></div></details>
        </fieldset>
        <div className="bo6-form-footer"><button type="submit" className="btn btn-primary full" disabled={busy || packingSaving || selecting || (!revisionParent && (!catalog || loadingCatalog || catalog.id !== catalogId)) || loading}>{busy ? <LoaderCircle className="bo6-spin" /> : <Sparkles />}{busy ? "Préparation en cours…" : mode === "event" ? "Trouver mes tenues" : mode === "week" ? "Composer ma semaine" : "Composer ma valise"}{!busy && <ArrowRight />}</button><p>Vos préférences guident le classement. Vous gardez le dernier mot.</p></div>
      </form>

      <aside className="bo6-side"><section className="bo6-how"><span className="eyebrow">Chaque pièce compte</span><h2>{mode === "packing" ? "Voyagez léger, habillez-vous bien." : "Moins d’hésitation. Plus de possibilités."}</h2><p>{mode === "packing" ? "Une même pièce peut composer plusieurs tenues. Votre valise couvre vos activités en respectant votre limite." : "Des tenues adaptées à vos activités, à la météo et à votre style, à partir de votre garde-robe."}</p><div className="bo6-how-steps"><span><MapPin />Le contexte du moment</span><span><Shirt />Vos pièces, bien associées</span><span><Check />Un choix que vous pouvez ajuster</span></div></section>
        <section className="bo6-history panel"><div className="bo6-history-title"><History /><h3>Vos derniers plans</h3></div>{loading ? <p>Chargement de vos plans…</p> : history.length ? <div className="bo6-history-list">{visibleHistory.slice(0, historyExpanded ? visibleHistory.length : 8).map(item => <button key={item.id} type="button" className={job?.id === item.id ? "active" : ""} disabled={submitting || selecting || packingSaving || renaming} onClick={() => restoreJob(item)}><span><strong>{item.display_name || item.request.events[0]?.title || modes.find(mode => mode.id === item.request.mode)?.title}</strong><small>{item.request.packing_scenarios?.length ? "Valise Plan B" : modes.find(mode => mode.id === item.request.mode)?.title} · {formatDate(item.request.events[0]?.date || "")} · {item.request.events.length} activité{item.request.events.length > 1 ? "s" : ""}</small><small className={`bo6-history-status ${item.status}`}>{statuses[item.status]}{item.revision && ` · Version ${item.revision.number}`}</small></span><ArrowRight /></button>)}</div> : <p>Vos plans enregistrés apparaîtront ici.</p>}{visibleHistory.length > 8 && <button type="button" className="bo6-text-button" onClick={() => setHistoryExpanded(value => !value)}>{historyExpanded ? "Réduire la liste" : `Afficher tous mes plans (${visibleHistory.length})`}</button>}{legacyCount > 0 && <button type="button" className="bo6-text-button" disabled={submitting || selecting || packingSaving || renaming} onClick={() => setShowLegacyExamples(value => !value)}>{showLegacyExamples ? "Masquer les anciens exemples" : `Voir les anciens exemples (${legacyCount})`}</button>}</section>
      </aside>
    </div>

    {job && <section className="bo6-results" aria-live="polite" aria-busy={active(job)}>
      <div className="bo6-section-title"><span className="bo6-step">02</span><div><h2>{job.request.mode === "packing" ? "Votre valise, pièce par pièce" : job.request.mode === "week" ? "Votre semaine prend forme" : "Vos tenues pour l’occasion"}</h2><p>{statuses[job.status]} · {job.request.events.length} activité{job.request.events.length > 1 ? "s" : ""}</p></div>{result && <span className={`bo6-result-badge ${result.status}`}>{result.status === "optimal" ? "Plan optimisé" : result.status === "feasible" ? "Plan disponible" : result.status === "unknown" ? "Calcul non abouti" : "Contraintes incompatibles"}</span>}</div>
      {!active(job) && <div className="bo6-export-actions"><button type="button" className="btn btn-outline" disabled={selecting || packingSaving || submitting || renaming} onClick={() => editPlan(job)}>Modifier ce plan</button><button type="button" className="btn btn-outline" disabled={selecting || packingSaving || submitting || renaming} onClick={() => { setNameDraft(job.display_name || job.request.events[0]?.title || "Mon plan"); setEditingName(true) }}>Renommer ce plan</button>{job.revision && <span>Version {job.revision.number} · original conservé</span>}</div>}
      <h3 className="bo6-plan-name">{job.display_name || job.request.events[0]?.title}</h3>
      {editingName && <form className="bo6-name-form" onSubmit={event => { event.preventDefault(); void renamePlan() }}><label>Nom du plan<input value={nameDraft} onChange={event => setNameDraft(event.target.value)} maxLength={100} required disabled={renaming} /></label><button className="btn btn-primary" disabled={renaming || !nameDraft.trim()}>{renaming ? "Enregistrement…" : "Enregistrer le nom"}</button><button type="button" className="btn btn-outline" disabled={renaming} onClick={() => setEditingName(false)}>Annuler</button></form>}
      <RevisionComparison job={job} />
      <WeekRepair key={job.id} job={job} onCreated={next => { restoreJob(next); setHistory(previous => [next, ...previous.filter(item => item.id !== next.id)]) }} />
      {active(job) && <PlannerProgress job={job} />}
      {pollError && <div className="bo6-alert error" role="alert"><AlertCircle /><div><p>{pollError}</p><button type="button" className="bo6-text-button" onClick={() => setPollRetry(value => value + 1)}><RefreshCw /> Reprendre le suivi</button></div></div>}
      {job.status === "needs_input" && <div className="bo6-alert"><CloudSun /><div><strong>Précisez la météo pour continuer</strong><p>{job.error || "Les prévisions ne sont pas disponibles pour toutes vos activités."}</p>{job.needs_input?.map(item => <p key={item.event_id}>{job.request.events.find(event => event.id === item.event_id)?.title} : {item.reason}</p>)}<button type="button" className="btn btn-outline" onClick={supplyWeather}>Compléter les températures</button></div></div>}
      {job.status === "failed" && <div className="bo6-alert error"><AlertCircle /><div><strong>Ce plan n’a pas pu être terminé.</strong><p>{job.error || "Un service nécessaire est indisponible. Réessayez depuis le formulaire."}</p></div></div>}

      {!!result?.constraints.length && <div className="bo6-alert"><AlertCircle /><div><strong>À prendre en compte</strong><ul>{result.constraints.map((constraint, i) => <li key={i}>{constraint}</li>)}</ul></div></div>}
      {!!result?.warnings?.length && <details className="bo6-sources"><summary>Informations sur ce plan<ChevronDown /></summary><ul>{result.warnings.map((warning, i) => <li key={i}>{warning}</li>)}</ul></details>}
      {!!result?.suggestions?.length && <section className="bo6-suggestions panel"><h3>Ajustements possibles</h3><p>Choisissez un ajustement pour modifier votre demande.</p>{result.suggestions.filter(suggestion => suggestion.verified).map(suggestion => <article key={suggestion.id}><div><h4>{suggestion.title}</h4><p>{suggestion.description}</p></div><button type="button" className="btn btn-outline" disabled={packingSaving || selecting} onClick={() => applySuggestion(suggestion)}>Appliquer au formulaire</button></article>)}</section>}
      {!!result?.assignments.length && <div className="bo6-export-actions"><a className="btn btn-outline" href={`/api/planner/jobs/${job.id}/print`} target="_blank" rel="noreferrer">Fiche à imprimer / PDF</a></div>}
      {result?.plan_b && <PlanBResult job={job} detail={result.plan_b} garments={garments} disabled={selecting || packingSaving} onSelect={selectOutfit} />}
      <WeekCalendar job={job} garments={garments} />
      {job.request.mode === "packing" && !!result?.packing_item_ids.length && <section className="bo6-packing panel"><div className="bo6-packing-title"><Luggage /><div><h3>{result.packing_item_ids.length} pièces à emporter</h3><p>{result.packing_item_ids.filter(id => packedForJob.includes(id)).length} pièce{packedForJob.length === 1 ? "" : "s"} préparée{packedForJob.length === 1 ? "" : "s"} · limite de {job.request.max_pieces} pièces</p></div></div><p className="bo6-checklist-status" role="status">{packingSaving ? "Enregistrement de la checklist…" : packingError ? "État affiché : dernière checklist enregistrée." : packingNotice || "Cochez les pièces déjà préparées."}</p>{packingError && <div className="bo6-alert error" role="alert"><AlertCircle /><p>{packingError}</p></div>}<div className="bo6-packing-items" aria-busy={packingSaving}>{result.packing_item_ids.map(id => { const item = garments.get(id); return <label key={id} className={packedForJob.includes(id) ? "packed" : ""}><input type="checkbox" checked={packedForJob.includes(id)} disabled={packingSaving || selecting} onChange={event => setPackingItem(id, event.target.checked)} /><GarmentPhoto garment={item} /><span><strong>{item?.name || id}</strong><small>{packedForJob.includes(id) ? "Dans la valise" : "À préparer"}</small></span></label> })}</div></section>}
      {result?.plan_b && !!result.assignments.length && <h3 className="bo6-plan-b-primary">Tenues du scénario principal</h3>}
      <div className="bo6-assignments">{orderedAssignments.map(assignment => {
        const event = job.request.events.find(item => item.id === assignment.event_id)
        const context = result?.contexts?.find(item => item.event_id === assignment.event_id)
        return <article key={assignment.event_id} id={`bo6-activity-${assignment.event_id}`} className="bo6-assignment panel"><div className="bo6-assignment-head"><div><span className="eyebrow">{event ? formatDate(event.date) : "Votre activité"}</span><h3>{event?.title || (event && occasions[event.occasion])}</h3><span className="bo6-place"><MapPin />{event?.city}</span></div>{context?.weather && <div className="bo6-weather-result"><CloudSun /><strong>{Math.round(context.weather.temperature_c)} °C</strong><span>Pluie {Math.round(context.weather.rain_probability)} % · vent {Math.round(context.weather.wind_kph)} km/h</span><small>{context.weather.source === "manual" ? "Météo saisie par vous" : context.weather.source || "Prévisions météo"}</small></div>}</div>
          {assignment.options.length ? <div className="bo6-options">{assignment.options.map(option => <div key={option.outfit_id} className={`bo6-outfit ${assignment.selected_outfit_id === option.outfit_id ? "selected" : ""}`}><div className="bo6-outfit-top"><span>{assignment.selected_outfit_id === option.outfit_id ? <><Check />Votre sélection</> : "Autre possibilité"}</span><strong>{Math.round(option.score)}<small>/100</small></strong></div><div className="bo6-outfit-photos">{option.item_ids.map(id => <div key={id}><GarmentPhoto garment={garments.get(id)} /><span>{garments.get(id)?.name || id}</span></div>)}</div><h4>{option.name}</h4><details className="bo6-score-detail"><summary>Pourquoi cette tenue ?<ChevronDown /></summary><ScoreBreakdown option={option} /><ul>{option.reasons.map((reason, index) => <li key={index}>{reason}</li>)}</ul></details><button type="button" className={`btn ${assignment.selected_outfit_id === option.outfit_id ? "btn-soft" : "btn-outline"} full`} disabled={selecting || packingSaving || job.status !== "completed" || assignment.selected_outfit_id === option.outfit_id} onClick={() => selectOutfit(assignment.event_id, option.outfit_id)}>{assignment.selected_outfit_id === option.outfit_id ? <><Check />Tenue choisie</> : selecting ? "Enregistrement…" : "Choisir cette tenue"}</button></div>)}</div> : <p className="bo6-no-outfit">Aucune tenue admissible pour cette activité. Ajustez vos contraintes ou votre garde-robe.</p>}
          {!!context?.sources?.length && <details className="bo6-sources"><summary>Les conseils utilisés pour ce plan <span>{context.sources.length} sources</span><ChevronDown /></summary><div>{context.sources.map((source, index) => <article key={`${source.id}-${index}`}><strong>{source.title}</strong><p>{source.text.startsWith(source.title) ? source.text.slice(source.title.length).trim() : source.text}</p><small>Référence : {source.id}{source.review_status === "human_review_pending" && " · Conseil non validé"}</small>{source.source && <p className="bo6-source-provenance">{source.source}</p>}</article>)}</div></details>}
        </article>
      })}</div>

    </section>}
    {!job && <div className="bo6-result-placeholder"><span><Sparkles /></span><div><h3>Votre prochain look commence ici.</h3><p>Complétez votre programme, puis laissez vos pièces trouver leur place.</p></div></div>}
  </div>
}
