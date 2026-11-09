import { customerText, developerCopyEnabled } from "../../services/bo1_aya_englishCopy"
import { useEffect, useState } from "react"
import type { BO1AyaGarment, BO1AyaFashionUniverse } from "../../types/bo1_aya_types"
import type { useBO1AyaFashionUniverse } from "../../hooks/bo1_aya_useFashionUniverse"
import { BO1_AYA_FASHION_CORNERS, bo1AyaFashionCanDecide } from "./bo1_aya_fashionUniversePolicy"
import { bo1AyaCollectionLabel } from "./bo1_aya_wardrobeUXPolicy"
import { BO1AyaFashionImage, bo1AyaFashionLabel } from "./bo1_aya_FashionCornerGallery"
type State = ReturnType<typeof useBO1AyaFashionUniverse>
export default function BO1AyaFashionReviewPanel({ items, state, active = true, compact = false }: { items: BO1AyaGarment[]; state: State; active?: boolean; compact?: boolean }) {
  const [now, setNow] = useState(Date.now())
  useEffect(() => { if (!active) return; setNow(Date.now()); const timer = window.setInterval(() => setNow(Date.now()), 1000); return () => window.clearInterval(timer) }, [active])
  const { review, proposal, busy } = state
  const item = items.find(i => i.metadata.garment_id === state.selectedId)
  const assignment = state.assignments?.get(state.selectedId)
  const analysis = review?.classification || proposal?.classification
  const pending = review?.status === "pending"
  const expired = pending && Date.parse(review.expires_at) <= now
  const canApprove = bo1AyaFashionCanDecide(review, now) && state.ack && !!state.choice && !state.needsRecovery
  const statusMessage = state.error
    ? "We couldn't finish this request. Your item is safe. Check the details or try again."
    : review?.status === "consumed"
      ? "This beauty already has a place in your wardrobe."
      : review?.status === "rejected"
        ? "This suggestion was skipped. Your item is still in your wardrobe."
        : expired || review?.status === "expired"
          ? "This previous suggestion is no longer available. Nothing was changed."
          : pending
            ? "Your request is waiting for confirmation."
            : null
  return <section className="bo1-fu-review" aria-labelledby="bo1-fu-review-title" aria-busy={busy}>
    <h3 id="bo1-fu-review-title">{state.selectedId ? "Where should we put this beauty?" : "Find Its Place"}</h3>
    <p className="bo1-fu-review-subtitle">Every piece deserves its own little place.</p>
    {!compact && <label className="bo1-fu-field">Wardrobe item<select value={state.selectedId} disabled={busy || pending || state.needsRecovery || state.needsExpiryClose} onChange={e => state.select(e.target.value)}>
      <option value="">Choose an existing item</option>{!item && state.selectedId && <option value={state.selectedId}>Item to review</option>}
      {items.map(i => <option key={i.metadata.garment_id} value={i.metadata.garment_id}>{bo1AyaFashionLabel(i)}</option>)}
    </select></label>}
    {!items.length && <p>Add your first wardrobe item to get started.</p>}
    {item && <div className="bo1-fu-review-item"><span className="bo1-fu-photo"><BO1AyaFashionImage item={item} /><span className="bo1-fu-photo-fallback">Image unavailable</span></span><div><strong>{bo1AyaFashionLabel(item)}</strong>
      {assignment?.status === "consumed" && <p>Current collection: {bo1AyaCollectionLabel(assignment.final_corner!)}</p>}
      {review?.status === "consumed" && (assignment?.confirmation_id === review.confirmation_id ? <p className="bo1-fu-success" role="status">Item added to {bo1AyaCollectionLabel(review.final_corner!)}.</p> : <p role="status">Your decision was saved. We still need to verify the collection.</p>)}
      {review?.status === "rejected" && <p role="status">This suggestion was skipped. Your item is still in your wardrobe.</p>}
    </div></div>}
    {item && !pending && (!compact || !!state.error || review?.status === "expired") && <button type="button" className="bo1-fu-primary" disabled={busy || state.creationUnknown || state.needsRecovery || state.needsExpiryClose}
      onClick={() => void state.classify()}>{busy ? "Aya is preparing a suggestion…" : analysis ? "Get a New Suggestion" : "Suggest a Collection"}</button>}
    {busy && <p role="status">Checking your item…</p>}
    {analysis && !["consumed", "rejected", "expired"].includes(review?.status || "") && <div className="bo1-ux-suggestion"><small>MY STYLE PICK</small><strong>{bo1AyaCollectionLabel(state.choice?.corner || analysis.prediction.corner)}</strong>
      {analysis.ambiguous ? <p>Two collections may suit this item. You can also choose {bo1AyaCollectionLabel(analysis.second_prediction.corner).toLowerCase()}.</p> : <p>A possible home for this item. The choice is yours.</p>}</div>}
    {analysis && !review && !busy && state.error && !state.creationUnknown && <button type="button" onClick={() => void state.createReview()}>Check Suggestion Again</button>}
    {review && <div className="bo1-fu-decision">
      {(pending || review.status === "expired") && <p role="status">{expired || review.status === "expired" ? "This previous suggestion is no longer available. You can close it safely." : "Please review your choice."} {review.status === "pending" && <>Expires: {new Date(review.expires_at).toLocaleString("en-US")}</>}</p>}
      {pending && <>
        <details open={compact ? undefined : true}><summary>{compact ? "Choose Another Collection" : "Your Collection"}</summary><label className="bo1-fu-field">Your Collection<select disabled={busy || !!expired || state.needsRecovery} value={state.choice?.corner || ""} onChange={e => {
          const universe = (Object.keys(BO1_AYA_FASHION_CORNERS) as BO1AyaFashionUniverse[]).find(u => (BO1_AYA_FASHION_CORNERS[u] as readonly string[]).includes(e.target.value))
          if (universe) { state.setChoice({ universe, corner: e.target.value }); state.setAck(false) }
        }}>{Object.entries(BO1_AYA_FASHION_CORNERS).map(([u, corners]) => <optgroup key={u} label={u === "Wardrobe Studio" ? "My Wardrobe" : "Beauty & Accessories"}>{corners.map(c => <option key={c} value={c}>{bo1AyaCollectionLabel(c)}</option>)}</optgroup>)}</select></label></details>
        <aside className="bo1-fu-duplicates">
          {review.duplicate_snapshot.status === "unavailable" ? <p className="bo1-fu-warning">We could not check for similar items. Please review your wardrobe before confirming.</p> :
            review.duplicate_snapshot.candidates.filter(c => ["probable_duplicate", "very_similar"].includes(c.relation)).length ? <>
              <p>Similar items to review:</p>
              <ul>{review.duplicate_snapshot.candidates.filter(c => ["probable_duplicate", "very_similar"].includes(c.relation)).slice(0, 2).map(c => <li key={c.garment.garment_id}>{[c.garment.color, c.garment.category].filter(Boolean).join(" ")}</li>)}</ul></> :
              <p>No conflicting similar items were found.</p>}
        </aside>
        <label className="bo1-fu-check"><input type="checkbox" checked={state.ack} disabled={busy || !!expired || state.needsRecovery} onChange={e => state.setAck(e.target.checked)} />I have reviewed this item, the selected collection, and the similarity warnings.</label>
        <div className="bo1-fu-actions"><button type="button" className="bo1-fu-primary" disabled={busy || !canApprove} onClick={() => void state.decide("approve")}>{compact ? "Confirm Collection" : "Save to This Collection"}</button>
          <button type="button" disabled={busy || state.needsRecovery} onClick={() => void state.decide("reject")}>{expired ? "Close Expired Suggestion" : compact ? "Later" : "Not Now"}</button>
          {!compact && <button type="button" disabled={busy || state.needsRecovery} onClick={() => void state.decide("cancel")}>Cancel</button>}</div>
      </>}
      <details className="bo1-ux-advanced"><summary>Details</summary><button type="button" disabled={busy} onClick={() => void state.readStatus()}>Check Status</button></details>
      {state.needsExpiryClose && <button type="button" disabled={busy || state.needsRecovery} onClick={() => void state.decide("reject")}>Close Expired Suggestion</button>}
      {state.needsRecovery && <button type="button" disabled={busy} onClick={() => void state.recover()}>Check and Resume Decision</button>}
    </div>}
    {state.error && <p className="bo1-fu-error" role="alert">{customerText(state.error)}</p>}
    {statusMessage && <p className={`bo1-fu-state bo1-fu-state-${state.error ? "failed" : review?.status || "ready"}`} role={state.error ? "alert" : "status"}>{statusMessage}</p>}
    {state.notice && <p className="bo1-fu-notice" role="status">{customerText(state.notice)}</p>}
    {!compact && analysis && <details className="bo1-ux-advanced"><summary>Suggestion Details</summary><p>Two possible collections. Neither is confirmed until you choose.</p>
      {[analysis.prediction, analysis.second_prediction].map(p => <p key={p.corner}>{p.universe} / {p.corner} : {p.score.toFixed(4)} (visual match score).</p>)}
      <p>Difference between suggestions: {analysis.score_margin.toFixed(4)}. Match scores indicate visual similarity, not certainty.</p>
      <p hidden={!developerCopyEnabled()}>Configuration version: {analysis.config_version}</p>
    </details>}
  </section>
}
