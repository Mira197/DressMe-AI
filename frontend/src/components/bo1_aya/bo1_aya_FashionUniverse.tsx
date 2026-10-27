import { useEffect, useRef, useState } from "react"
import type { BO1AyaGarment, BO1AyaFashionReview } from "../../types/bo1_aya_types"
import { useBO1AyaFashionUniverse } from "../../hooks/bo1_aya_useFashionUniverse"
import { bo1AyaCollectionLabel, type BO1AyaArrangeTarget } from "./bo1_aya_wardrobeUXPolicy"
import BO1AyaFashionRooms from "./bo1_aya_FashionRooms"
import BO1AyaFashionReviewPanel from "./bo1_aya_FashionReviewPanel"
import "./bo1_aya_FashionUniverse.css"
import "./bo1_aya_FashionRooms.css"

export default function BO1AyaFashionUniverse({ items, active, loading, error, target, onTargetDone, onOpenArticle, onReviewPendingChange, onAdd, onAskAya, onAssignmentsChange, onRefreshWardrobe }: {
  items: BO1AyaGarment[]; active: boolean; loading: boolean; error: string | null
  target?: BO1AyaArrangeTarget | null; onTargetDone?: () => void; onOpenArticle?: (id: string) => void
  onAdd?: () => void; onAskAya?: () => void
  onRefreshWardrobe?: () => Promise<void>
  onAssignmentsChange?: (assignments: Map<string, BO1AyaFashionReview | null>) => void
  onReviewPendingChange?: (pending: boolean) => void
}) {
  const state = useBO1AyaFashionUniverse(items, active && !loading && !error)
  const [reviewOpen, setReviewOpen] = useState(false)
  const [flow, setFlow] = useState<{ token: string; phase: "selected" | "started" } | null>(null)
  const prepared = useRef(new Set<string>()), completed = useRef(new Set<string>())
  const reviewer = useRef<HTMLDivElement>(null)
  const waiting = state.review?.status === "pending" || state.needsRecovery || state.needsExpiryClose
  useEffect(() => { onReviewPendingChange?.(waiting || (active && reviewOpen)) }, [waiting, active, reviewOpen, onReviewPendingChange])
  useEffect(() => { onAssignmentsChange?.(state.assignments) }, [state.assignments, onAssignmentsChange])
  useEffect(() => {
    if (!state.busy && !waiting && ["consumed", "rejected"].includes(state.review?.status || "")) setReviewOpen(false)
  }, [state.busy, waiting, state.review?.status])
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
  const openReview = () => {
    setReviewOpen(true)
    requestAnimationFrame(() => {
      reviewer.current?.scrollIntoView({block:"nearest"})
      reviewer.current?.querySelector<HTMLSelectElement>("select")?.focus()
    })
  }
  return <section className="bo1-fu bo1-fashion-rooms-view" hidden={!active} aria-label="My Fashion Rooms">
    {!state.busy && !waiting && state.review?.status === "consumed" && <p className="bo1-fu-success" role="status">Pièce rangée dans {bo1AyaCollectionLabel(state.review.final_corner!)}.</p>}
    {!state.busy && !waiting && state.review?.status === "rejected" && <p role="status">Proposition refusée. Votre pièce reste dans le dressing.</p>}
    <BO1AyaFashionRooms items={items} assignments={state.assignments} failures={state.failures}
      loading={loading || state.loading} error={error} active={active}
      confirmedCorner={state.review?.status === "consumed" ? state.review.final_corner : null}
      confirmationKey={state.review?.status === "consumed" ? state.review.confirmation_id : undefined}
      onArticle={id => { if (onOpenArticle) onOpenArticle(id) }}
      onArrange={openReview} onAdd={onAdd} onAskAya={onAskAya}
      onRefresh={() => { state.refreshAll(); void onRefreshWardrobe?.() }} />
    <div ref={reviewer} className="bo1-rooms-review">
      {target && state.review?.status === "pending" && state.selectedId !== target.id && <p className="bo1-fu-warning">Terminez la proposition en attente avant de ranger une autre pièce.</p>}
      {(reviewOpen || waiting || target) && <>
        {!state.busy && !waiting && !state.creationUnknown && <button type="button" onClick={() => setReviewOpen(false)}>Fermer le parcours de rangement</button>}
        <BO1AyaFashionReviewPanel items={items} state={state} active={active} />
      </>}
    </div>
  </section>
}
