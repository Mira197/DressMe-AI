import {useEffect, useRef, useState} from "react"
import type {BO1AyaGarment} from "../../types/bo1_aya_types"
import {BO1_SEASON_CHOICES, bo1AyaSeasonLabel} from "../../pages/bo1_aya_seasonPolicy"
import {bo1AyaWardrobeApi} from "../../services/bo1_aya_wardrobeApi"

export default function BO1AyaSeasonEditor({garment, onSaved}: {garment: BO1AyaGarment; onSaved: (item: BO1AyaGarment) => void}) {
  const [season, setSeason] = useState(garment.metadata.season ?? "")
  const [busy, setBusy] = useState(false), [error, setError] = useState("")
  const alive = useRef(true), saving = useRef(false)
  useEffect(() => { alive.current = true; return () => { alive.current = false } }, [])
  async function save() {
    if (saving.current) return
    saving.current = true; setBusy(true); setError("")
    try {
      const result = await bo1AyaWardrobeApi.confirmSeasons(garment.metadata.garment_id, season || null, garment.updated_at)
      if (alive.current) onSaved(result)
    } catch (failure) {
      if (alive.current) setError(failure instanceof Error ? failure.message : "Seasons could not be saved.")
    } finally { saving.current = false; if (alive.current) setBusy(false) }
  }
  return <section aria-label="Correct item seasons">
    <label>Seasons you use this item<select aria-label="Seasons you use this item" value={season} disabled={busy} onChange={e => setSeason(e.target.value)}>
      <option value="">Unknown — ask me later</option>
      {season && !(BO1_SEASON_CHOICES as readonly string[]).includes(season) && <option value={season}>{season}</option>}
      {BO1_SEASON_CHOICES.map(value => <option key={value} value={value}>{bo1AyaSeasonLabel(value)}</option>)}
    </select></label>
    <p>Choose one season or a combination. All Seasons means you use it in all four seasons. Consider your climate, layering, actual fabric and lining; these cannot be verified from a photo alone.</p>
    <button type="button" disabled={busy || (season === (garment.metadata.season ?? "") && (!season || garment.metadata.attribute_provenance?.season === "confirmed"))} onClick={() => void save()}>{busy ? "Saving Seasons…" : "Confirm Seasons"}</button>
    {error && <p role="alert">{error}</p>}
  </section>
}
