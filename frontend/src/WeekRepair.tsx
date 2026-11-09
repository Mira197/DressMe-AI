import { useState } from "react"
import type { Job } from "./PlannerPage"

export function WeekRepair({ job, onCreated }: { job: Job; onCreated: (job: Job) => void }) {
  const [unavailable, setUnavailable] = useState<string[]>([])
  const [locked, setLocked] = useState<string[]>([])
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState("")
  const toggle = (values: string[], id: string) => values.includes(id) ? values.filter(x => x !== id) : [...values, id]
  if (job.request.mode !== "week" || job.status !== "completed") return null
  const result = job.result
  const repair = (result as typeof result & { repair?: { changes: { event_id: string; before: string; after: string }[]; minimum_changes_proven: boolean } })?.repair
  const names = new Map(job.catalog?.outfits.map(o => [o.id, o.name]))
  async function submit() {
    setBusy(true); setError("")
    try {
      const response = await fetch(`/api/planner/jobs/${job.id}/repair`, { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ unavailable_item_ids: unavailable, locked_event_ids: locked }) })
      const body = await response.json()
      if (!response.ok) throw new Error(typeof body.detail === "string" ? body.detail : "La réparation a échoué.")
      onCreated(body)
    } catch (e) { setError(e instanceof Error ? e.message : "Service inaccessible.") }
    finally { setBusy(false) }
  }
  return <section className="panel bo6-revision" aria-label="Réparer ma semaine">
    <h3>Réparer ma semaine</h3>
    {repair && <div role="status"><p>{result?.assignments.length ? `${repair.changes.length} activité(s) modifiée(s). ${repair.minimum_changes_proven ? "Changements limités au minimum." : "Une solution a été trouvée ; d’autres réparations sont possibles."}` : "Aucune réparation disponible avec ces contraintes. Consultez les conflits ci-dessous ; modifiez le plan précédent pour retirer un verrou."}</p>
      <p>Météo du plan précédent conservée.</p>
      <ul>{repair.changes.map(change => <li key={change.event_id}>{job.request.events.find(e => e.id === change.event_id)?.title} : {names.get(change.before)} → {names.get(change.after)}.</li>)}</ul>
    </div>}
    {result && ["optimal", "feasible"].includes(result.status) && <>
      <p>Indiquez les pièces indisponibles pour cette semaine et les activités dont vous souhaitez garder la tenue. Une nouvelle version sera enregistrée.</p>
      <fieldset disabled={busy}><legend>Pièces indisponibles pour ce plan</legend>{job.catalog?.garments.filter(g => !job.request.excluded_item_ids.includes(g.id)).map(g => <label key={g.id} style={{ display: "block" }}><input type="checkbox" checked={unavailable.includes(g.id)} onChange={() => setUnavailable(toggle(unavailable, g.id))} /> {g.name}</label>)}</fieldset>
      <fieldset disabled={busy}><legend>Conserver ces tenues</legend>{job.request.events.map(e => <label key={e.id} style={{ display: "block" }}><input type="checkbox" checked={locked.includes(e.id)} onChange={() => setLocked(toggle(locked, e.id))} /> {e.date} · {e.title}</label>)}</fieldset>
      <button className="btn btn-outline" type="button" disabled={busy || !unavailable.length} onClick={submit}>{busy ? "Enregistrement…" : "Réparer ma semaine"}</button>
    </>}
    {error && <p role="alert">{error}</p>}
  </section>
}
