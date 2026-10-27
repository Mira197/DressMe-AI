import { useEffect, useState } from "react"
import type { BO1AyaGarment, BO1AyaFashionUniverse } from "../../types/bo1_aya_types"
import type { useBO1AyaFashionUniverse } from "../../hooks/bo1_aya_useFashionUniverse"
import { BO1_AYA_FASHION_CORNERS, bo1AyaFashionCanDecide } from "./bo1_aya_fashionUniversePolicy"
import { bo1AyaCollectionLabel } from "./bo1_aya_wardrobeUXPolicy"
import { BO1AyaFashionImage, bo1AyaFashionLabel } from "./bo1_aya_FashionCornerGallery"
type State = ReturnType<typeof useBO1AyaFashionUniverse>
export default function BO1AyaFashionReviewPanel({ items, state, active = true }: { items: BO1AyaGarment[]; state: State; active?: boolean }) {
  const [now, setNow] = useState(Date.now())
  useEffect(() => { if (!active) return; setNow(Date.now()); const timer = window.setInterval(() => setNow(Date.now()), 1000); return () => window.clearInterval(timer) }, [active])
  const { review, proposal, busy } = state
  const item = items.find(i => i.metadata.garment_id === state.selectedId)
  const assignment = state.assignments?.get(state.selectedId)
  const analysis = review?.classification || proposal?.classification
  const pending = review?.status === "pending"
  const expired = pending && Date.parse(review.expires_at) <= now
  const canApprove = bo1AyaFashionCanDecide(review, now) && state.ack && !!state.choice && !state.needsRecovery
  return <section className="bo1-fu-review" aria-labelledby="bo1-fu-review-title" aria-busy={busy}>
    <h3 id="bo1-fu-review-title">{state.selectedId ? "Où souhaitez-vous ranger cette pièce ?" : "Ranger une pièce"}</h3>
    <label className="bo1-fu-field">Pièce du dressing<select value={state.selectedId} disabled={busy || pending || state.needsRecovery || state.needsExpiryClose} onChange={e => state.select(e.target.value)}>
      <option value="">Choisir une pièce existante</option>{!item && state.selectedId && <option value={state.selectedId}>Pièce à vérifier</option>}
      {items.map(i => <option key={i.metadata.garment_id} value={i.metadata.garment_id}>{bo1AyaFashionLabel(i)}</option>)}
    </select></label>
    {!items.length && <p>Ajoutez une première pièce à votre dressing pour commencer.</p>}
    {item && <div className="bo1-fu-review-item"><span className="bo1-fu-photo"><BO1AyaFashionImage item={item} /><span className="bo1-fu-photo-fallback">Image indisponible</span></span><div><strong>{bo1AyaFashionLabel(item)}</strong>
      {assignment?.status === "consumed" && <p>Collection actuelle : {bo1AyaCollectionLabel(assignment.final_corner!)}</p>}
      {review?.status === "consumed" && <p className="bo1-fu-success" role="status">Pièce rangée dans {bo1AyaCollectionLabel(review.final_corner!)}.</p>}
      {review?.status === "rejected" && <p role="status">Proposition refusée. Votre pièce reste dans le dressing.</p>}
    </div></div>}
    {item && !pending && <button type="button" className="bo1-fu-primary" disabled={busy || state.creationUnknown || state.needsRecovery || state.needsExpiryClose}
      onClick={() => void state.classify()}>{busy ? "Aya prépare la proposition…" : analysis ? "Demander une nouvelle proposition" : "Me proposer une collection"}</button>}
    {busy && <p role="status">Un instant, nous vérifions votre pièce…</p>}
    {analysis && !["consumed", "rejected"].includes(review?.status || "") && <div className="bo1-ux-suggestion"><small>LA SUGGESTION D’AYA</small><strong>{bo1AyaCollectionLabel(analysis.prediction.corner)}</strong>
      {analysis.ambiguous ? <p>Deux collections semblent possibles. Vous pouvez aussi choisir {bo1AyaCollectionLabel(analysis.second_prediction.corner).toLowerCase()}.</p> : <p>Cette pièce pourrait y trouver sa place. À vous de choisir.</p>}</div>}
    {analysis && !review && !busy && state.error && !state.creationUnknown && <button type="button" onClick={() => void state.createReview()}>Vérifier à nouveau la proposition</button>}
    {review && <div className="bo1-fu-decision">
      {(pending || review.status === "expired") && <p role="status">{expired || review.status === "expired" ? "Cette proposition a expiré." : "Votre validation est attendue."} Échéance : {new Date(review.expires_at).toLocaleString("fr-FR")}</p>}
      {pending && <>
        <label className="bo1-fu-field">Votre collection<select disabled={busy || !!expired || state.needsRecovery} value={state.choice?.corner || ""} onChange={e => {
          const universe = (Object.keys(BO1_AYA_FASHION_CORNERS) as BO1AyaFashionUniverse[]).find(u => (BO1_AYA_FASHION_CORNERS[u] as readonly string[]).includes(e.target.value))
          if (universe) { state.setChoice({ universe, corner: e.target.value }); state.setAck(false) }
        }}>{Object.entries(BO1_AYA_FASHION_CORNERS).map(([u, corners]) => <optgroup key={u} label={u === "Wardrobe Studio" ? "Mon vestiaire" : "Beauté et accessoires"}>{corners.map(c => <option key={c} value={c}>{bo1AyaCollectionLabel(c)}</option>)}</optgroup>)}</select></label>
        <aside className="bo1-fu-duplicates"><h4>Vérifier les pièces ressemblantes</h4>
          {review.duplicate_snapshot.status === "unavailable" ? <p className="bo1-fu-warning">Nous n’avons pas pu vérifier les articles similaires. Vérifiez votre dressing avant de confirmer.</p> :
            review.duplicate_snapshot.candidates.length ? <><p>{review.duplicate_snapshot.candidates.length} pièce(s) ressemblante(s) à examiner. Cela ne prouve pas qu’il s’agit de doublons.</p>
              <ul>{review.duplicate_snapshot.candidates.map(c => <li key={c.garment.garment_id}>{[c.garment.color, c.garment.category].filter(Boolean).join(" ")}<details><summary>Détails de la comparaison</summary><p>Similarité cosinus : {c.visual_similarity.toFixed(4)} ; pas une probabilité.</p></details></li>)}</ul></> :
              <p>Aucune autre pièce ressemblante n’a été signalée. Vérifiez néanmoins votre choix.</p>}
        </aside>
        <label className="bo1-fu-check"><input type="checkbox" checked={state.ack} disabled={busy || !!expired || state.needsRecovery} onChange={e => state.setAck(e.target.checked)} />J’ai vérifié cette pièce, la collection choisie et les avertissements sur les articles similaires.</label>
        <div className="bo1-fu-actions"><button type="button" className="bo1-fu-primary" disabled={busy || !canApprove} onClick={() => void state.decide("approve")}>Enregistrer dans cette collection</button>
          <button type="button" disabled={busy || state.needsRecovery} onClick={() => void state.decide("reject")}>{expired ? "Clôturer la proposition expirée" : "Pas maintenant"}</button>
          <button type="button" disabled={busy || state.needsRecovery} onClick={() => void state.decide("cancel")}>Annuler</button></div>
      </>}
      <details className="bo1-ux-advanced"><summary>Suivi de la demande</summary><button type="button" disabled={busy} onClick={() => void state.readStatus()}>Vérifier son état</button></details>
      {state.needsExpiryClose && <button type="button" disabled={busy || state.needsRecovery} onClick={() => void state.decide("reject")}>Clôturer la proposition expirée</button>}
      {state.needsRecovery && <button type="button" disabled={busy} onClick={() => void state.recover()}>Vérifier et reprendre la décision</button>}
    </div>}
    {state.error && <p className="bo1-fu-error" role="alert">{state.error}</p>}
    {state.notice && <p className="bo1-fu-notice" role="status">{state.notice}</p>}
    {analysis && <details className="bo1-ux-advanced"><summary>Détails de l’analyse</summary><p>CLIP · propositions Top-2, pas des classements confirmés.</p>
      {[analysis.prediction, analysis.second_prediction].map(p => <p key={p.corner}>{p.universe} / {p.corner} : {p.score.toFixed(4)} (similarité cosinus moyenne).</p>)}
      <p>Marge : {analysis.score_margin.toFixed(4)}. Ces scores ne sont pas des probabilités et ne garantissent pas l’appartenance à la taxonomie.</p>
      <p>Version : {analysis.config_version}</p>
    </details>}
  </section>
}
