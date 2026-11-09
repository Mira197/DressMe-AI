import { useCallback, useEffect, useRef, useState } from "react"
import { BO1AyaApiError, bo1AyaWardrobeApi as api } from "../services/bo1_aya_wardrobeApi"
import type { BO1AyaGarment, BO1AyaFashionProposal, BO1AyaFashionReview, BO1AyaFashionUniverse } from "../types/bo1_aya_types"
import { BO1_AYA_FASHION_PENDING_KEY as pendingKey, BO1_AYA_FASHION_SESSION_KEY as sessionKey,
  bo1AyaFashionClassificationValid, bo1AyaFashionCornersValid, bo1AyaFashionUuid,
  bo1AyaFashionReviewValid, bo1AyaFashionChoice, bo1AyaFashionError, bo1AyaFashionDecisionPayload } from "../components/bo1_aya/bo1_aya_fashionUniversePolicy"

type Cache = { revision: string; until: number; value: BO1AyaFashionReview | null }
const TTL = 60_000
function read(key: string) { try { return localStorage.getItem(key) } catch { return null } }
function write(key: string, value: string | null) { try { if (value === null) localStorage.removeItem(key); else localStorage.setItem(key, value) } catch { /* UI remains usable without browser storage. */ } }
function session() { const old = read(sessionKey); if (bo1AyaFashionUuid(old)) return old; const next = crypto.randomUUID(); write(sessionKey, next); return next }
function checkedReview(value: unknown, id: string, sessionId?: string): BO1AyaFashionReview {
  if (!bo1AyaFashionReviewValid(value) || value.garment_id !== id || (sessionId && value.session_id !== sessionId))
    throw new BO1AyaApiError("Contrat Fashion invalide", 502)
  // Candidate text is only displayed as escaped React text; no HTML rendering.
  return value
}
function checkedProposal(value: BO1AyaFashionProposal, id: string, sessionId: string): BO1AyaFashionProposal {
  if (!value || value.garment_id !== id || value.session_id !== sessionId || !bo1AyaFashionUuid(value.analysis_id) ||
    !bo1AyaFashionClassificationValid(value.classification) || !bo1AyaFashionCornersValid(value.corners) ||
    !Number.isFinite(Date.parse(value.expires_at))) throw new BO1AyaApiError("Contrat Fashion invalide", 502)
  return value
}

export function useBO1AyaFashionUniverse(items: BO1AyaGarment[], active: boolean) {
  const [sessionId] = useState(session)
  const [selectedId, setSelectedId] = useState("")
  const [proposal, setProposal] = useState<BO1AyaFashionProposal | null>(null)
  const [review, setReview] = useState<BO1AyaFashionReview | null>(null)
  const [choice, setChoice] = useState<{ universe: BO1AyaFashionUniverse; corner: string } | null>(null)
  const [ack, setAck] = useState(false)
  const [error, setError] = useState<string | null>(null)
  const [notice, setNotice] = useState<string | null>(null)
  const [busy, setBusy] = useState(false)
  const [creationUnknown, setCreationUnknown] = useState(false)
  const [needsRecovery, setNeedsRecovery] = useState(false)
  const [needsExpiryClose, setNeedsExpiryClose] = useState(false)
  const [assignments, setAssignments] = useState(new Map<string, BO1AyaFashionReview | null>())
  const [failures, setFailures] = useState<string[]>([])
  const [verificationErrors, setVerificationErrors] = useState(new Map<string, string>())
  const refreshLock = useRef(false)
  const [loading, setLoading] = useState(false)
  const [refresh, setRefresh] = useState(0)
  useEffect(() => {
    if (!creationUnknown) return
    const timer = window.setTimeout(() => {
      setCreationUnknown(false); setProposal(null)
      setNotice("The five-minute review period ended. Start a new analysis; any earlier request will be checked for expiry.")
    }, 5 * 60_000)
    return () => window.clearTimeout(timer)
  }, [creationUnknown])
  const cache = useRef(new Map<string, Cache>())
  const cacheEpoch = useRef(0)
  const running = useRef(false)
  const alive = useRef(true)
  const token = useRef(0)
  const request = useRef<AbortController | null>(null)
  const itemsRef = useRef(items); itemsRef.current = items
  const selection = useRef(selectedId); selection.current = selectedId
  const articleRevision = useRef<{ id: string; value: string | undefined }>({ id: "", value: undefined })
  useEffect(() => {
    const value = items.find(item => item.metadata.garment_id === selectedId)?.updated_at
    const previous = articleRevision.current
    articleRevision.current = { id: selectedId, value }
    if (previous.id !== selectedId || previous.value === value) return
    request.current?.abort(); token.current++; setAck(false)
    if (review?.status !== "pending") { setProposal(null); setChoice(null) }
    setNotice("This item changed or is no longer available. Its suggestion must be checked again before you continue.")
  }, [items, selectedId])
  useEffect(() => { alive.current = true; return () => { alive.current = false; request.current?.abort() } }, [])
  const current = (id: string, stamp: number) => alive.current && selection.current === id && token.current === stamp
  const showError = (failure: unknown) => { if (alive.current) setError(bo1AyaFashionError(failure instanceof BO1AyaApiError ? failure.status : 0)) }

  // At most three concurrent confirmed reads. Cache is scoped to this mounted
  // BO1 page/session, not a durable source of authority or a cross-user cache.
  useEffect(() => {
    if (!active) return
    const controller = new AbortController()
    const epoch = cacheEpoch.current
    let cursor = 0
    const errors: string[] = []
    const reasons = new Map<string, string>()
    const results = new Map<string, BO1AyaFashionReview | null>()
    const snapshot = items
    const activeIds = new Set(snapshot.map(i => i.metadata.garment_id))
    for (const id of cache.current.keys()) if (!activeIds.has(id)) cache.current.delete(id)
    setAssignments(new Map(snapshot.flatMap(item => {
      const saved = cache.current.get(item.metadata.garment_id)
      return saved && saved.revision === item.updated_at && saved.until > Date.now() ? [[item.metadata.garment_id, saved.value] as const] : []
    })))
    setLoading(true); setFailures([]); setVerificationErrors(new Map())
    const worker = async () => {
      while (cursor < snapshot.length && !controller.signal.aborted) {
        const item = snapshot[cursor++], id = item.metadata.garment_id
        try {
          let saved = cache.current.get(id)
          if (!saved || saved.revision !== item.updated_at || saved.until <= Date.now()) {
            const raw = await api.fashionConfirmed(id, controller.signal)
            const value = raw === null ? null : checkedReview(raw, id)
            if (value && value.status !== "consumed") throw new BO1AyaApiError("Collection not confirmed", 502)
            if (controller.signal.aborted || cacheEpoch.current !== epoch) return
            saved = { value, revision: item.updated_at, until: Date.now() + TTL }
            cache.current.set(id, saved)
          }
          results.set(id, saved.value)
        } catch (failure) { if (!controller.signal.aborted) {
          cache.current.delete(id); errors.push(id)
          const status = failure instanceof BO1AyaApiError ? failure.status : 0
          reasons.set(id, status === 401 || status === 403 ? "Your session does not allow this collection lookup. Check your access and try again."
            : status === 404 ? "This item is no longer available. Refresh your wardrobe."
            : status === 409 ? "This item's saved collection needs a fresh review. Refresh and check it again."
            : status === 502 ? "We could not read this item's collection response. Try again; if it continues, contact support."
            : status === 0 ? "We could not connect to check this item's collection. Check your connection and try again."
            : "The collection service could not complete this lookup. Try again in a moment.")
        } }
      }
    }
    void Promise.all(Array.from({ length: Math.min(3, snapshot.length) }, worker)).then(() => {
      if (!controller.signal.aborted && cacheEpoch.current === epoch) { setAssignments(new Map(results)); setFailures(errors); setVerificationErrors(reasons); setLoading(false); refreshLock.current = false }
    })
    return () => { controller.abort(); refreshLock.current = false }
  }, [items, active, refresh])
  useEffect(() => {
    if (!active) return
    const onFocus = () => setRefresh(v => v + 1)
    const interval = window.setInterval(onFocus, TTL)
    window.addEventListener("focus", onFocus)
    return () => { window.clearInterval(interval); window.removeEventListener("focus", onFocus) }
  }, [active])

  const remember = (value: BO1AyaFashionReview) => {
    if (value.status === "pending") write(pendingKey, JSON.stringify({ sessionId, id: value.garment_id, confirmationId: value.confirmation_id }))
  }
  const rereadConfirmed = async (id: string, expectedConfirmation?: string) => {
    const revision = itemsRef.current.find(i => i.metadata.garment_id === id)?.updated_at
    cacheEpoch.current++
    cache.current.delete(id)
    setAssignments(old => { const next = new Map(old); next.delete(id); return next })
    let value: BO1AyaFashionReview | null
    try {
      const raw = await api.fashionConfirmed(id)
      value = raw === null ? null : checkedReview(raw, id)
      if (value && value.status !== "consumed") throw new BO1AyaApiError("Collection not confirmed", 502)
      if (expectedConfirmation && value?.confirmation_id !== expectedConfirmation)
        throw new BO1AyaApiError("Confirmed collection not found", 502)
    } catch (failure) {
      if (alive.current) { setFailures(old => [...new Set([...old, id])]); setLoading(false) }
      throw failure
    }
    const item = itemsRef.current.find(i => i.metadata.garment_id === id)
    if (item?.updated_at !== revision) {
      if (alive.current) setRefresh(v => v + 1)
      return
    }
    if (alive.current && item) {
      cache.current.set(id, { value, revision: item.updated_at, until: Date.now() + TTL })
      setAssignments(old => new Map(old).set(id, value))
      setFailures(old => old.filter(failed => failed !== id))
      setVerificationErrors(old => { const next = new Map(old); next.delete(id); return next })
      setRefresh(v => v + 1)
    }
  }
  const restoreAttempted = useRef(false)
  useEffect(() => {
    if (!active || restoreAttempted.current) return
    restoreAttempted.current = true
    let pointer: { sessionId?: string; id?: string; confirmationId?: string }
    try { pointer = JSON.parse(read(pendingKey) || "null") } catch { write(pendingKey, null); return }
    if (!pointer || pointer.sessionId !== sessionId || !bo1AyaFashionUuid(pointer.id) || !bo1AyaFashionUuid(pointer.confirmationId)) return
    const id = pointer.id, confirmationId = pointer.confirmationId
    selection.current = id; setSelectedId(id)
    running.current = true; setBusy(true)
    void api.fashionConfirmation(id, confirmationId, sessionId).then(raw => {
      if (!alive.current) return
      const value = checkedReview(raw, id, sessionId)
      setReview(value); setChoice(value.classification.prediction); remember(value)
      // Resolved decisions can still need checkpoint delivery after a crash.
      setNeedsExpiryClose(value.status === "expired")
      setNeedsRecovery(value.status !== "pending" && value.status !== "expired")
    }).catch(showError).finally(() => { running.current = false; if (alive.current) setBusy(false) })
  }, [active, sessionId])

  const select = (id: string) => {
    if (running.current || review?.status === "pending" || needsExpiryClose || needsRecovery) return
    request.current?.abort(); token.current++; selection.current = id
    setSelectedId(id); setProposal(null); setReview(null); setChoice(null); setAck(false)
    setError(null); setNotice(null); setCreationUnknown(false); setNeedsRecovery(false)
  }
  const execute = async (work: (id: string, stamp: number) => Promise<void>) => {
    if (running.current || !selection.current) return
    running.current = true; setBusy(true); setError(null); setNotice(null)
    const id = selection.current, stamp = token.current
    try { await work(id, stamp) } catch (failure) { if (current(id, stamp)) showError(failure) }
    finally { running.current = false; if (alive.current) setBusy(false) }
  }
  const classify = () => execute(async (id, stamp) => {
    if (review?.status === "pending" || creationUnknown || needsRecovery || needsExpiryClose) return
    request.current?.abort(); const controller = new AbortController(); request.current = controller
    const value = checkedProposal(await api.fashionClassify(id, sessionId, controller.signal), id, sessionId)
    if (!current(id, stamp)) return
    setProposal(value); setReview(null); setChoice(value.classification.prediction); setAck(false)
  })
  const createReview = () => creationUnknown ? Promise.resolve() : execute(async (id, stamp) => {
    if (!proposal || creationUnknown || needsRecovery || review?.status === "pending") return
    if (Date.parse(proposal.expires_at) <= Date.now()) throw new BO1AyaApiError("Suggestion expired", 410)
    checkedProposal(await api.fashionProposal(id, proposal.analysis_id, sessionId), id, sessionId)
    let value: BO1AyaFashionReview
    try { value = checkedReview(await api.fashionRequestConfirmation(id, proposal.analysis_id, sessionId), id, sessionId) }
    catch (failure) {
      if (failure instanceof BO1AyaApiError && [0, 502, 503].includes(failure.status)) {
        setCreationUnknown(true)
        setNotice("Your request may have been received, but its reference was not returned. Do not submit it again. Wait five minutes before trying again to avoid duplicate requests.")
      }
      throw failure
    }
    if (!current(id, stamp)) return
    setReview(value); remember(value); setAck(false)
  })
  const readStatus = () => execute(async (id, stamp) => {
    if (!review) return
    const value = checkedReview(await api.fashionConfirmation(id, review.confirmation_id, sessionId), id, sessionId)
    if (!current(id, stamp)) return
    setReview(value); remember(value)
    setNeedsExpiryClose(value.status === "expired" && read(pendingKey) !== null)
    if (value.status === "pending" || value.status === "expired") setNeedsRecovery(false)
    if (value.status === "consumed") await rereadConfirmed(id, value.confirmation_id)
    setNotice("Status checked.")
  })
  const decide = (decision: "approve" | "reject" | "cancel") => execute(async (id, stamp) => {
    if (!review || !["pending", "expired"].includes(review.status) || creationUnknown || needsRecovery) return
    if (decision === "approve" && (review.status !== "pending" || !choice || !ack || !bo1AyaFashionChoice(choice.universe, choice.corner) || Date.parse(review.expires_at) <= Date.now())) return
    try {
      const raw = await api.fashionDecide(bo1AyaFashionDecisionPayload(review, decision, choice, ack))
      const value = checkedReview(raw, id, sessionId)
      if (!current(id, stamp)) return
      setReview(value); write(pendingKey, null); setAck(false); setNeedsExpiryClose(false)
      await rereadConfirmed(id, value.status === "consumed" ? value.confirmation_id : undefined)
      setNotice(value.status === "consumed" ? "Confirmed collection checked." : "Suggestion declined. No new collection was saved.")
    } catch (failure) {
      // Read authority first: NEVER replay approval or automatically recover.
      try {
        const value = checkedReview(await api.fashionConfirmation(id, review.confirmation_id, sessionId), id, sessionId)
        if (current(id, stamp)) {
          setReview(value)
          // Keep the reference until checkpoint delivery has been checked.
          const expiredAndDelivered = failure instanceof BO1AyaApiError && failure.status === 410 && value.status === "expired"
          setNeedsRecovery(value.status !== "pending" && !expiredAndDelivered)
          setNeedsExpiryClose(false)
          if (expiredAndDelivered) write(pendingKey, null)
          setNotice("Status checked after the error. Your decision was not submitted again.")
          if (value.status === "consumed") await rereadConfirmed(id, value.confirmation_id)
        }
      } catch { if (current(id, stamp)) { setNeedsRecovery(true); setNotice("We could not verify the status. Check it before taking another action.") } }
      throw failure
    }
  })
  const recover = () => execute(async (id, stamp) => {
    if (!review) return
    const before = checkedReview(await api.fashionConfirmation(id, review.confirmation_id, sessionId), id, sessionId)
    if (before.status === "pending") { setReview(before); setNeedsRecovery(false); setNotice("Your decision was not saved. Review your choice before submitting it again."); return }
    try { checkedReview(await api.fashionRecover(id, before.confirmation_id, sessionId), id, sessionId) }
    catch (failure) {
      // A 409 can mean the graph is already resumed. Do not claim recovery success.
      if (!(failure instanceof BO1AyaApiError) || failure.status !== 409) throw failure
      setNotice("This decision cannot be resumed. Your saved choice has not been submitted again.")
    }
    if (!current(id, stamp)) return
    setReview(before); write(pendingKey, null); setNeedsRecovery(false); setNeedsExpiryClose(false); await rereadConfirmed(id)
  })
  const refreshAll = useCallback(() => { if (refreshLock.current) return; refreshLock.current = true; setLoading(true); cacheEpoch.current++; cache.current.clear(); setRefresh(v => v + 1) }, [])
  const invalidateArticle = useCallback((id: string) => { if (refreshLock.current) return; refreshLock.current = true; setLoading(true); cacheEpoch.current++; cache.current.delete(id); setRefresh(v => v + 1) }, [])
  return { selectedId, select, proposal, review, choice, setChoice, ack, setAck, error, notice, busy,
    creationUnknown, needsRecovery, needsExpiryClose, assignments, failures, verificationErrors, loading, classify, createReview, decide,
    readStatus, recover, refreshAll, invalidateArticle }
}
