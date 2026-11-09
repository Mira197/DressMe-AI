import { customerText } from "../../services/bo1_aya_englishCopy"
import { useEffect, useRef, useState } from "react"
import type { BO1AyaGarment, BO1AyaFashionReview } from "../../types/bo1_aya_types"
import { useBO1AyaFashionUniverse } from "../../hooks/bo1_aya_useFashionUniverse"
import { bo1AyaCollectionLabel, type BO1AyaArrangeTarget } from "./bo1_aya_wardrobeUXPolicy"
import BO1AyaFashionRooms from "./bo1_aya_FashionRooms"
import BO1AyaFashionReviewPanel from "./bo1_aya_FashionReviewPanel"
import "./bo1_aya_FashionUniverse.css"
import "./bo1_aya_FashionRooms.css"

export default function BO1AyaFashionUniverse({ items, active, loading, error, target, onTargetDone, onOpenArticle, onReviewPendingChange, onAdd, onAskAya, onAssignmentsChange, onRefreshWardrobe, fashionUpdate }: {
  items: BO1AyaGarment[]; active: boolean; loading: boolean; error: string | null
  target?: BO1AyaArrangeTarget | null; onTargetDone?: () => void; onOpenArticle?: (id: string) => void
  onAdd?: () => void; onAskAya?: () => void
  onRefreshWardrobe?: () => Promise<void>
  onAssignmentsChange?: (assignments: Map<string, BO1AyaFashionReview | null>) => void
  onReviewPendingChange?: (pending: boolean) => void
  fashionUpdate?: { id: string; token: string } | null
}) {
  const state = useBO1AyaFashionUniverse(items, active && !loading && !error)
  useEffect(() => { if (fashionUpdate) state.invalidateArticle(fashionUpdate.id) }, [fashionUpdate?.token])
  const [reviewOpen, setReviewOpen] = useState(false)
  const [flow, setFlow] = useState<{ token: string; phase: "selected" | "started" } | null>(null)
  const prepared = useRef(new Set<string>()), completed = useRef(new Set<string>())
  const reviewer = useRef<HTMLDivElement>(null)
  const waiting = state.review?.status === "pending" || state.needsRecovery || state.needsExpiryClose
  const verified = state.review?.status === "consumed" && state.assignments.get(state.review.garment_id)?.confirmation_id === state.review.confirmation_id
  useEffect(() => { onReviewPendingChange?.(waiting || (active && reviewOpen)) }, [waiting, active, reviewOpen, onReviewPendingChange])
  useEffect(() => { onAssignmentsChange?.(state.assignments) }, [state.assignments, onAssignmentsChange])
  useEffect(() => {
    if (!state.busy && !waiting && (verified || state.review?.status === "rejected")) setReviewOpen(false)
  }, [state.busy, waiting, state.review?.status, verified])
  useEffect(() => {
    if (!active || !target || target.token === flow?.token || state.busy || state.review?.status === "pending" || state.needsRecovery || state.needsExpiryClose) return
    state.select(target.id); setReviewOpen(true); setFlow({ token: target.token, phase: "selected" })
    reviewer.current?.scrollIntoView({ block: "center" })
  }, [active, target?.token, state.busy, state.review?.status, state.needsRecovery, state.needsExpiryClose])
  useEffect(() => {
    if (!active || !target || flow?.token !== target.token || flow.phase !== "selected" || state.selectedId !== target.id || state.busy) return
    setFlow({ token: flow.token, phase: "started" }); void state.classify()
  }, [active, flow, state.selectedId, state.busy])
  useEffect(() => {
    const proposal = state.proposal
    if (!active || !proposal || state.busy || state.review || state.creationUnknown || prepared.current.has(proposal.analysis_id)) return
    // Analysis was explicitly requested (or opted into after import). Preparing
    // an interrupt is NOT approval and never creates another article.
    prepared.current.add(proposal.analysis_id); void state.createReview()
  }, [active, state.proposal, state.busy, state.review, state.creationUnknown])
  useEffect(() => {
    if (!target || flow?.token !== target.token || state.busy || state.needsRecovery || state.needsExpiryClose ||
      !state.review || state.review.garment_id !== target.id || !["consumed", "rejected"].includes(state.review.status) || completed.current.has(target.token)) return
    completed.current.add(target.token); onTargetDone?.()
  }, [target?.token, state.review, state.busy, state.needsRecovery, state.needsExpiryClose])
  const openReview = (id?: string) => {
    const candidate = id || items.find(item => state.assignments.has(item.metadata.garment_id) && state.assignments.get(item.metadata.garment_id) === null)?.metadata.garment_id
    if (!candidate) return
    if (state.assignments.get(candidate)?.status === "consumed") { onOpenArticle?.(candidate); return }
    if (!state.assignments.has(candidate)) return
    state.select(candidate)
    setReviewOpen(true)
    requestAnimationFrame(() => {
      reviewer.current?.scrollIntoView({block:"nearest"})
      reviewer.current?.querySelector<HTMLSelectElement>("select")?.focus()
    })
  }
  return <section className="bo1-fu bo1-fashion-rooms-view" hidden={!active} aria-label="My Fashion Rooms">
    {!state.busy && !waiting && verified && <p className="bo1-fu-success" role="status">Item added to {bo1AyaCollectionLabel(state.review!.final_corner!)}.</p>}
    {!state.busy && !waiting && state.review?.status === "rejected" && <p role="status">Suggestion declined. Your item is still in your wardrobe.</p>}
    <BO1AyaFashionRooms items={items} assignments={state.assignments} failures={state.failures}
      loading={loading || state.loading} error={error ? customerText(error) : null} active={active}
      verificationErrors={state.verificationErrors} onRetryItem={state.invalidateArticle}
      confirmedCorner={verified ? state.review!.final_corner : null}
      confirmationKey={verified ? state.review!.confirmation_id : undefined}
      onArticle={id => { if (onOpenArticle) onOpenArticle(id) }}
      onArrange={openReview} onAdd={onAdd} onAskAya={onAskAya}
      onRefresh={() => { state.refreshAll(); void onRefreshWardrobe?.() }} />
    <div ref={reviewer} className="bo1-rooms-review">
      {target && state.review?.status === "pending" && state.selectedId !== target.id && <p className="bo1-fu-warning">Finish the current suggestion before organizing another item.</p>}
      {(reviewOpen || waiting || target) && <>
        {!state.busy && !waiting && !state.creationUnknown && <button type="button" onClick={() => setReviewOpen(false)}>Close collection selection</button>}
        <BO1AyaFashionReviewPanel items={items} state={state} active={active} />
      </>}
    </div>
  </section>
}
