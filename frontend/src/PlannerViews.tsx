import { CalendarDays, Check, ChevronDown, Download, ExternalLink, LoaderCircle } from "lucide-react"
import type { Job, Garment } from "./PlannerPage"

const labels: Record<string, string> = { context: "Votre demande", weather: "Météo", rag: "Conseils retrouvés", planning: "Planification", vision: "Images analysées", optimization: "Calcul des tenues" }
const stateNames: Record<string, string> = { pending: "À venir", running: "En cours", completed: "Terminé", skipped: "Non utilisé", unavailable: "Indisponible", failed: "Échec", needs_input: "À compléter" }
type Trace = { event?: string; agent?: string; component?: string; step?: number; tool?: string; prompt_version?: string; explanation_mode?: string; latency_seconds?: number; execution_id?: string; error?: string; model?: string; action?: { action?: string; explanation?: string; citations?: string[] } }
const traceOf = (job: Job) => (job.trace || []) as Trace[]

function savedProgress(job: Job): Record<string, { status: string; total?: number; processed?: number }> {
  if (job.progress && Object.keys(job.progress).length) return job.progress
  const traces = traceOf(job)
  const contexts = job.result?.contexts || job.context || []
  const done = job.status === "completed"
  // Historical jobs are labelled only from evidence actually retained.
  return {
    context: { status: contexts.length ? "completed" : job.phase === "context" ? "running" : "pending" },
    weather: { status: contexts.length ? "completed" : job.status === "needs_input" ? "needs_input" : "pending" },
    rag: { status: contexts.some(c => c.sources.length) ? "completed" : done ? "unavailable" : "pending" },
    planning: { status: done ? "completed" : job.phase === "planning" ? "running" : "pending" },
    vision: { status: traces.some(t => t.event === "vision") ? "completed" : done ? "unavailable" : "pending" },
    optimization: { status: job.result ? "completed" : "pending" },
  }
}

export function PlannerProgress({ job }: { job: Job }) {
  const progress = savedProgress(job)
  return <section className="bo6-stage-panel panel" aria-label="Étapes du calcul">
    <h3>{job.status === "completed" ? "Les étapes de votre plan" : "Votre plan, étape par étape"}</h3>
    {(job.status === "queued" || job.status === "running") && <p>La préparation peut prendre quelques minutes.</p>}
    <ol className="bo6-stages">{Object.entries(labels).map(([key, label], index) => {
      const step = progress[key]
      const status = job.status === "failed" && step?.status === "running" ? "failed" : step?.status || "pending"
      return <li key={key} className={status}><span className="bo6-stage-icon">{status === "completed" ? <Check /> : status === "running" ? <LoaderCircle className="bo6-spin" /> : index + 1}</span><div><strong>{label}</strong><small>{stateNames[status] || status}{step?.total != null && ` · ${step.processed || 0}/${step.total} activités`}</small></div></li>
    })}</ol>
    {job.status === "failed" && <p>Le calcul est arrêté. Les étapes non terminées ne sont pas présentées comme réussies.</p>}
  </section>
}

export function WeekCalendar({ job, garments }: { job: Job; garments: Map<string, Garment> }) {
  if (job.request.mode !== "week" || !job.result?.assignments.length) return null
  const events = [...job.request.events].sort((a, b) => a.date.localeCompare(b.date))
  const first = new Date(`${events[0].date}T12:00:00`)
  const assignments = new Map(job.result.assignments.map(item => [item.event_id, item]))
  const baseKey = (itemIds: string[]) => JSON.stringify(itemIds.filter(id => ["top", "bottom", "dress"].includes(garments.get(id)?.category || "")).sort())
  const uses = new Map<string, number>()
  job.result.assignments.forEach(item => {
    const outfit = item.options.find(option => option.outfit_id === item.selected_outfit_id)
    if (outfit) { const key = baseKey(outfit.item_ids); uses.set(key, (uses.get(key) || 0) + 1) }
  })
  const repeats = [...uses.values()].reduce((sum, count) => sum + Math.max(0, count - 1), 0)
  const formatter = new Intl.DateTimeFormat("fr-FR", { weekday: "long", day: "numeric", month: "short" })
  return <section className="bo6-calendar panel" aria-label="Calendrier de la semaine"><div className="bo6-calendar-heading"><CalendarDays /><div><h3>Votre semaine en un regard</h3><p>{uses.size} base{uses.size !== 1 && "s"} de tenue distincte{uses.size !== 1 && "s"} · {repeats} réutilisation{repeats !== 1 && "s"} des mêmes pièces principales.</p></div></div><div className="bo6-calendar-grid">{Array.from({ length: 7 }, (_, offset) => {
    const day = new Date(first); day.setDate(first.getDate() + offset)
    const date = `${day.getFullYear()}-${String(day.getMonth() + 1).padStart(2, "0")}-${String(day.getDate()).padStart(2, "0")}`
    const activities = events.filter(event => event.date === date)
    return <div key={date} className="bo6-calendar-day"><h4>{formatter.format(day)}</h4>{activities.length ? activities.map(event => {
      const assignment = assignments.get(event.id)
      const outfit = assignment?.options.find(item => item.outfit_id === assignment.selected_outfit_id)
      return <a key={event.id} href={`#bo6-activity-${event.id}`} className="bo6-calendar-event"><strong>{event.title}</strong><small>{event.city}</small>{outfit && <><div>{outfit.item_ids.map(id => <img key={id} src={garments.get(id)?.image_url} alt={garments.get(id)?.name || id} loading="lazy" />)}</div><span>{outfit.name}</span>{(uses.get(baseKey(outfit.item_ids)) || 0) > 1 && <small className="bo6-repeated">Même base utilisée {uses.get(baseKey(outfit.item_ids))} fois</small>}</>}<small>Voir les propositions →</small></a>
    }) : <p>Pas d’activité prévue</p>}</div>
  })}</div></section>
}

export function PlannerEvidence({ job }: { job: Job }) {
  const traces = traceOf(job)
  const contexts = job.result?.contexts || job.context || []
  const sources = new Set(contexts.flatMap(context => context.sources.map(source => source.id)))
  const execution = traces.find(item => item.event === "workflow")
  const timings = traces.filter(item => item.event === "timing" || item.event === "llm_attempt")
  return <details className="bo6-evidence panel"><summary>Preuves techniques de ce plan<ChevronDown /></summary><div className="bo6-evidence-body">
    <p>Ces informations viennent du plan enregistré. Une étape désactivée ou en secours est signalée explicitement.</p>
    {!!timings.length && <div><h4>Où passe le temps ?</h4><dl className="bo6-runtime">{[["llm", "Modèle de langage"], ["weather", "Météo"], ["rag", "Recherche de conseils"], ["clip", "Analyse des images"], ["optimization", "Classement et optimisation"]].map(([key, label]) => {
      const rows = timings.filter(item => key === "llm" ? item.event === "llm_attempt" : item.component === key)
      return <div key={key}><dt>{label}</dt><dd>{rows.length ? `${rows.reduce((sum, item) => sum + (item.latency_seconds || 0), 0).toFixed(2)} s` : "Non mesuré / non exécuté"}</dd></div>
    })}</dl><small>Temps des traitements, tentatives échouées comprises. L’attente, n8n et les sauvegardes ne sont pas inclus. Les anciens plans ne sont pas recalculés.</small></div>}
    <div className="bo6-evidence-grid">{["context", "planning"].map(role => {
      const records = traces.filter(item => item.agent === role)
      const decisions = records.filter(item => item.event === "decision")
      const finish = decisions.find(item => item.action?.action === "finish")
      const fallback = records.some(item => item.event === "unavailable")
      const disabled = records.some(item => item.event === "disabled")
      const errors = records.filter(item => item.event === "invalid_response")
      return <article key={role}><h4>Agent {role === "context" ? "Contexte" : "Planification"}</h4><p>{disabled ? "IA désactivée : outils métier seuls" : fallback ? "Secours : explication LLM indisponible" : finish ? "Décision finale validée" : "Décision finale pas encore enregistrée"}</p><dl><dt>Prompt</dt><dd>{records.find(item => item.prompt_version)?.prompt_version || "Non enregistré"}</dd><dt>Décisions validées</dt><dd>{decisions.length}</dd><dt>Temps des décisions validées</dt><dd>{decisions.reduce((sum, item) => sum + (item.latency_seconds || 0), 0).toFixed(2)} s (hors autres traitements)</dd><dt>Réponses invalides</dt><dd>{errors.length}</dd><dt>Appels d’outils tracés</dt><dd>{records.filter(item => item.event === "tool").map(item => item.tool).join(", ") || "Aucun appel tracé"}</dd></dl>{finish?.explanation_mode === "controlled_factual_choice" && <small>Résumé contrôlé : le modèle choisit une formulation parmi les faits vérifiés par Python.</small>}{finish?.action?.explanation && <p>{finish.action.explanation}</p>}{!!finish?.action?.citations?.length && <small>Références citées : {finish.action.citations.join(", ")}</small>}</article>
    })}</div>
    <dl className="bo6-runtime"><dt>Workflow n8n</dt><dd>{execution?.execution_id ? `Exécution ${execution.execution_id}` : "Aucune exécution n8n tracée"}</dd><dt>Modèle LLM configuré</dt><dd>{job.runtime?.ollama_model || "Non enregistré dans cet ancien plan"}</dd><dt>RAG</dt><dd>{sources.size} références distinctes retrouvées{job.runtime?.rag_model && ` · ${job.runtime.rag_model}`}</dd><dt>CLIP</dt><dd>{traces.find(item => item.event === "vision")?.model || "Aucun traitement de photos tracé"}</dd><dt>Solveur</dt><dd>{job.result?.solver?.status || "Pas encore exécuté"}</dd></dl>
    <p>Le score CLIP est une similarité visuelle. Les passages retrouvés et les décisions du LLM ne prouvent pas la qualité stylistique. L’optimalité du solveur concerne les tenues candidates et les contraintes fournies.</p>
    <div className="bo6-evidence-actions"><a className="btn btn-outline" href={`/api/planner/jobs/${job.id}/export`} download><Download />Télécharger les preuves JSON</a>{execution && <a className="btn btn-outline" href="http://localhost:5678" target="_blank" rel="noreferrer"><ExternalLink />Ouvrir n8n local</a>}</div>
    <details><summary>Décisions, outils et incidents enregistrés</summary><pre>{JSON.stringify(job.trace || [], null, 2)}</pre></details>
  </div></details>
}


export function RevisionComparison({ job }: { job: Job }) {
  const revision = job.revision
  if (!revision) return null
  const before = revision.baseline
  const previous = new Map(before.request.events.map(event => [event.id, event]))
  const current = new Map(job.request.events.map(event => [event.id, event]))
  const eventKey = (event: Job['request']['events'][number]) => JSON.stringify([event.title, event.date, event.city, event.occasion, event.outdoor,
    event.manual_weather ? [event.manual_weather.temperature_c, event.manual_weather.rain_probability, event.manual_weather.wind_kph] : null])
  const added = job.request.events.filter(event => !previous.has(event.id))
  const removed = before.request.events.filter(event => !current.has(event.id))
  const changed = job.request.events.filter(event => previous.has(event.id) && eventKey(previous.get(event.id)!) !== eventKey(event))
  const previousSelections = new Map(before.result?.assignments.map(item => [item.event_id, item.selected_outfit_id]) || [])
  const changedSelections = job.result?.assignments.filter(item => previousSelections.has(item.event_id) && previousSelections.get(item.event_id) !== item.selected_outfit_id).length || 0
  const sameSet = (a: string[], b: string[]) => JSON.stringify([...a].sort()) === JSON.stringify([...b].sort())
  const resultLabel = (status?: string) => ({ optimal: 'Solution optimale', feasible: 'Solution réalisable', infeasible: 'Contraintes incompatibles', unknown: 'Calcul non abouti' }[status || ''] || 'Pas de résultat')
  return <section className="bo6-revision panel" aria-label="Comparaison des versions"><h3>Ce qui change dans la version {revision.number}</h3>
    <p>Modifications depuis la version précédente.</p>
    <ul><li>{added.length} activité(s) ajoutée(s), {removed.length} retirée(s), {changed.length} modifiée(s).</li>
    {added.map(event => <li key={`added-${event.id}`}>Ajout : {event.title} · {event.date} · {event.city}.</li>)}
    {removed.map(event => <li key={`removed-${event.id}`}>Retrait : {event.title} · {event.date} · {event.city}.</li>)}
    {changed.map(event => { const old = previous.get(event.id)!; return <li key={event.id}>Activité modifiée : {old.title} → {event.title}. Date : {old.date} → {event.date}. Ville : {old.city} → {event.city}.{old.occasion !== event.occasion && ' Occasion modifiée.'}{old.outdoor !== event.outdoor && ' Présence à l’extérieur modifiée.'}{JSON.stringify(old.manual_weather) !== JSON.stringify(event.manual_weather) && ' Météo manuelle modifiée.'}</li> })}
    {!sameSet(before.request.preferred_styles, job.request.preferred_styles) && <li>Préférences de style modifiées.</li>}
    {!sameSet(before.request.excluded_item_ids, job.request.excluded_item_ids) && <li>Exclusions de vêtements modifiées.</li>}
    {job.request.mode === "packing" && before.request.max_pieces !== job.request.max_pieces && <li>Limite de la valise : {before.request.max_pieces} → {job.request.max_pieces} pièces.</li>}
    {JSON.stringify(before.request.packing_scenarios || []) !== JSON.stringify(job.request.packing_scenarios || []) && <li>Simulations de Valise Plan B modifiées.</li>}
    {job.result && <li>{resultLabel(before.result?.status)} → {resultLabel(job.result.status)} · {changedSelections} tenue(s) modifiée(s).</li>}</ul>
    {job.status === "completed" && !job.result?.assignments.length && <p>Cette version n’a pas de tenues attribuées ; aucune comparaison de tenues n’est possible.</p>}
    <a href={`/api/planner/jobs/${revision.parent_id}/export`} download>Consulter le plan précédent en JSON</a>
  </section>
}
