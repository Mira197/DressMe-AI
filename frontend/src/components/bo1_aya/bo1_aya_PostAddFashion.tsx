import { useEffect, useRef, useState } from "react"
import type { BO1AyaGarment } from "../../types/bo1_aya_types"
import { useBO1AyaFashionUniverse } from "../../hooks/bo1_aya_useFashionUniverse"
import BO1AyaFashionReviewPanel from "./bo1_aya_FashionReviewPanel"
import "./bo1_aya_FashionUniverse.css"

/** Only saved server IDs enter here. Preparation is automatic; decisions never are. */
export default function BO1AyaPostAddFashion({ items, onConfirmed, onHandled, onBack, onClose, onComplete }: {
  items: BO1AyaGarment[]; onConfirmed: (id: string) => void; onHandled: (id: string) => void
  onBack: () => void; onClose: () => void; onComplete?: () => void
}) {
  const state = useBO1AyaFashionUniverse(items, true)
  const [index, setIndex] = useState(0)
  const started = useRef(new Set<string>()), prepared = useRef(new Set<string>()), completed = useRef(new Set<string>())
  const current = items[index]
  const id = current?.metadata.garment_id
  const waiting = state.review?.status === "pending" || state.needsRecovery || state.needsExpiryClose || state.creationUnknown
  const isComplete = !current
  const actionTaken = useRef(false)
  useEffect(() => {
    if (isComplete) onComplete?.()
  }, [isComplete, onComplete])
  useEffect(() => {
    if (!id || state.busy || waiting || state.selectedId === id) return
    state.select(id)
  }, [id, state.busy, waiting, state.selectedId])
  useEffect(() => {
    if (!id || state.loading || !state.assignments.has(id) || state.busy || waiting || started.current.has(id)) return
    if (state.assignments.get(id)?.status === "consumed") {
      if (!completed.current.has(id)) { completed.current.add(id); onHandled(id); setIndex(value => value + 1) }
      return
    }
    if (state.selectedId !== id) return
    started.current.add(id)
    void state.classify()
  }, [id, state.selectedId, state.busy, waiting, state.loading, state.assignments, onHandled])
  useEffect(() => {
    const proposal = state.proposal
    if (!proposal || proposal.garment_id !== id || state.busy || state.review || state.creationUnknown || prepared.current.has(proposal.analysis_id)) return
    prepared.current.add(proposal.analysis_id)
    void state.createReview()
  }, [id, state.proposal, state.busy, state.review, state.creationUnknown])
  useEffect(() => {
    const review = state.review
    if (!id || state.busy || waiting || !review || review.garment_id !== id || completed.current.has(id)) return
    const confirmed = review.status === "consumed" && state.assignments.get(id)?.confirmation_id === review.confirmation_id
    if (!confirmed && review.status !== "rejected") return
    completed.current.add(id); onHandled(id)
    if (confirmed) onConfirmed(id)
    setIndex(value => value + 1)
  }, [id, state.review, state.assignments, state.busy, waiting, onHandled, onConfirmed])
  const laterWithoutReview = () => {
    if (!id || state.busy || waiting) return
    completed.current.add(id); onHandled(id); setIndex(value => value + 1)
  }
  const closeSuccess = () => {
    if (actionTaken.current) return
    actionTaken.current = true
    onClose()
  }
  const addMoreItems = () => {
    if (actionTaken.current) return
    actionTaken.current = true
    onBack()
  }
  if (isComplete) return <div className="bo1-fu bo1-post-add-fashion bo1-post-add-success" role="status" aria-live="polite">
    <div className="bo1-post-add-success-icon" aria-hidden="true">✓</div>
    <h3>Your Closet Just Got Better!</h3>
    <p>Your {items.length === 1 ? "item has" : "items have"} been saved to your wardrobe. You can organize {items.length === 1 ? "it" : "them"} anytime.</p>
    <div className="bo1-post-add-success-actions">
      <button type="button" className="bo1-fu-primary" onClick={closeSuccess}>Explore My Wardrobe</button>
      <button type="button" onClick={addMoreItems}>Add More Items</button>
    </div>
  </div>
  return <div className="bo1-fu bo1-post-add-fashion">
    <p role="status">Saved item · {`Item ${index + 1} of ${items.length}`}</p>
    {id && !state.assignments.has(id) && <p role="status">{state.loading ? "Checking its collection…" : "We couldn't check this item's collection."}
      {!state.loading && <button type="button" onClick={() => state.invalidateArticle(id)}>Try Again</button>}
    </p>}
    <>
      {state.selectedId && id && (started.current.has(id) || state.assignments.has(id) && state.assignments.get(id) === null) && <>
        {state.selectedId !== id && <p role="status">Resolve the earlier request before organizing this item.</p>}
        <BO1AyaFashionReviewPanel items={items} state={state} compact />
      </>}
      {!state.busy && !waiting && state.review?.status !== "pending" && <button type="button" onClick={laterWithoutReview}>Later</button>}
    </>
  </div>
}
