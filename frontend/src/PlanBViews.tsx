import type { Garment, Job, PackingScenario, PlanB } from './PlannerPage'

export const defaultScenarioWeather = (id: string) => id === 'cold'
  ? { temperature_c: 8, rain_probability: 0, wind_kph: 20 }
  : { temperature_c: 20, rain_probability: 80, wind_kph: 25 }

const fields = [
  { key: 'temperature_c', label: 'Température (°C)', min: -60, max: 60 },
  { key: 'rain_probability', label: 'Pluie (%)', min: 0, max: 100 },
  { key: 'wind_kph', label: 'Vent (km/h)', min: 0, max: 250 },
] as const

export function PlanBForm({ enabled, scenarios, events, onToggle, onChange }: {
  enabled: boolean; scenarios: PackingScenario[]; events: Job['request']['events'];
  onToggle: (enabled: boolean) => void; onChange: (scenarios: PackingScenario[]) => void;
}) {
  return <section className="bo6-plan-b-form" aria-label="Préparer une valise Plan B">
    <label className="bo6-plan-b-toggle"><input type="checkbox" checked={enabled} onChange={event => onToggle(event.target.checked)} /><strong>Valise Plan B — prévoir l’imprévu</strong></label>
    <p>Prévoyez une seule valise pour trois scénarios météo. Les valeurs ci-dessous sont des simulations à ajuster.</p>
    {enabled && <><p>Chaque tenue doit convenir à la température du scénario, même à l’intérieur.</p>
      {scenarios.map(scenario => <details key={scenario.id} open className="bo6-scenario-entry"><summary>{scenario.label} · simulation manuelle</summary>
        {events.map((event, index) => { const weather = scenario.weather_by_event[event.id] || defaultScenarioWeather(scenario.id); return <section key={event.id} aria-label={`${scenario.label} — activité ${index + 1}`}><h4>{event.title || `Activité ${index + 1}`} · {event.date} · {event.city}</h4><div className="bo6-weather-fields">{fields.map(field => <label key={field.key} className="bo6-label">{field.label}<input type="number" required step="1" min={field.min} max={field.max} value={weather[field.key]} onChange={input => onChange(scenarios.map(item => item.id === scenario.id ? { ...item, weather_by_event: { ...item.weather_by_event, [event.id]: { ...weather, [field.key]: Number(input.target.value) } } } : item))} /></label>)}</div></section> })}
      </details>)}
    </>}
  </section>
}

export function PlanBResult({ job, detail, garments, disabled, onSelect }: {
  job: Job; detail: PlanB; garments: Map<string, Garment>; disabled: boolean;
  onSelect: (eventId: string, outfitId: string, scenarioId: string) => void;
}) {
  const baselineValid = detail.baseline.status === 'optimal' || detail.baseline.status === 'feasible'
  const robustValid = job.result?.status === 'optimal' || job.result?.status === 'feasible'
  const names = (ids: string[]) => ids.map(id => garments.get(id)?.name || id).join(', ')
  return <section className="bo6-plan-b-result panel" aria-label="Résultat Valise Plan B"><h3>Votre valise et ses plans B</h3>
    <p>Une valise pour la météo prévue et deux simulations.</p>
    <div className="bo6-plan-b-comparison"><article><h4>Valise minimale · scénario principal</h4><strong>{baselineValid ? `${detail.baseline.packing_item_ids.length} pièces` : 'Non disponible'}</strong><p>{baselineValid ? `${detail.baseline.covered_pairs}/${detail.total_pairs} couples activité/scénario disposent d’une tenue dans cette valise.` : 'Le scénario principal n’a pas de solution confirmée sous vos contraintes.'}</p>{baselineValid && <p>{names(detail.baseline.packing_item_ids)}</p>}<small>À titre de comparaison. Préparez la liste de la valise commune. {detail.baseline.status === 'feasible' && 'L’optimalité complète de cette comparaison n’est pas prouvée.'}</small></article>
    <article><h4>Valise commune · trois scénarios</h4><strong>{robustValid ? `${job.result!.packing_item_ids.length} pièces` : job.result?.status === 'unknown' ? 'Calcul non abouti' : 'Aucune valise commune'}</strong><p>{detail.covered_pairs}/{detail.total_pairs} couples activité/scénario attribués.</p>{robustValid && baselineValid && <p>{detail.piece_delta === 0 ? 'Même nombre de pièces que la valise minimale.' : `${detail.piece_delta} pièce(s) de différence avec la valise minimale.`}</p>}</article></div>
    {robustValid && !!detail.additional_item_ids.length && <p><strong>Pièces ajoutées par rapport à la valise minimale :</strong> {names(detail.additional_item_ids)}.</p>}
    {robustValid && !!detail.additional_item_ids.length && <ul>{detail.additional_item_ids.map(id => <li key={id}>{garments.get(id)?.name || id} : utilisé(e) dans {detail.scenarios.filter(scenario => scenario.assignments.some(a => a.options.find(o => o.outfit_id === a.selected_outfit_id)?.item_ids.includes(id))).map(s => s.label).join(', ')}.</li>)}</ul>}
    {robustValid && !!detail.removed_item_ids.length && <p><strong>Pièces remplacées :</strong> {names(detail.removed_item_ids)}.</p>}
    {!robustValid && <div className="bo6-plan-b-availability"><h4>Disponibilité dans la garde-robe</h4><p>Tenues disponibles avant application de la limite de bagage.</p>{detail.scenarios.map(scenario => <div key={scenario.id}><strong>{scenario.label}</strong><ul>{scenario.availability.map(row => <li key={row.event_id}>{job.request.events.find(event => event.id === row.event_id)?.title} : {row.admissible_count} tenue(s) admissible(s). {!row.admissible_count && row.reasons.join(' ')}</li>)}</ul></div>)}</div>}
    {detail.scenarios.slice(1).map(scenario => <details key={scenario.id} open className="bo6-plan-b-scenario"><summary>{scenario.label} · simulation manuelle</summary>{scenario.assignments.length ? scenario.assignments.map(assignment => {
      const event = job.request.events.find(event => event.id === assignment.event_id)!
      const outfit = assignment.options.find(option => option.outfit_id === assignment.selected_outfit_id)!
      const weather = scenario.weather_by_event[event.id]
      return <article key={event.id}><h4>{event.title} · {event.date}</h4><p>{event.city} · {weather.temperature_c} °C · pluie {weather.rain_probability} % · vent {weather.wind_kph} km/h</p><div className="bo6-plan-b-photos">{outfit.item_ids.map(id => <div key={id}><img src={garments.get(id)?.image_url} alt={garments.get(id)?.name || id} loading="lazy" /><span>{garments.get(id)?.name || id}</span></div>)}</div><p><strong>{outfit.name}</strong> · score indicatif {outfit.score}/100</p><label className="bo6-label">Tenue de secours<select aria-label={`${scenario.label} — tenue pour ${event.title}`} disabled={disabled} value={assignment.selected_outfit_id} onChange={input => onSelect(event.id, input.target.value, scenario.id)}>{assignment.options.map(option => <option key={option.outfit_id} value={option.outfit_id}>{option.name} · {option.score}/100</option>)}</select></label><small>Toutes ces alternatives utilisent uniquement les pièces de la valise commune.</small></article>
    }) : <p>Aucune tenue de secours attribuée pour ce scénario.</p>}</details>)}
    <p>Les températures de confort restent indicatives.</p>
  </section>
}
