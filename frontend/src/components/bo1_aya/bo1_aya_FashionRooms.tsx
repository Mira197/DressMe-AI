import { useEffect, useId, useReducer, useRef, useState } from "react"
import type { BO1AyaGarment, BO1AyaFashionReview } from "../../types/bo1_aya_types"
import { BO1_AYA_FASHION_ROOMS, bo1AyaRoomsGroups, bo1AyaRoomsUnassigned, bo1AyaRoomsStatus, bo1AyaRoomsInitial, bo1AyaRoomsNavigate } from "./bo1_aya_fashionRoomsPolicy"
import BO1AyaFashionRoomStage from "./bo1_aya_FashionRoomStage"
import { BO1AyaFashionImage, bo1AyaFashionLabel } from "./bo1_aya_FashionCornerGallery"

export default function BO1AyaFashionRooms({ items, assignments, failures, loading, error, active, confirmedCorner, confirmationKey, onArticle, onArrange, onAdd, onAskAya, onRefresh, verificationErrors = new Map(), onRetryItem }: {
  verificationErrors?: ReadonlyMap<string, string>; onRetryItem?: (id: string) => void
  items: BO1AyaGarment[]; assignments: ReadonlyMap<string, BO1AyaFashionReview | null>; failures: string[]
  loading: boolean; error: string | null; active: boolean; confirmedCorner?: string | null; confirmationKey?: string
  onArticle: (id: string) => void; onArrange: (id?: string) => void; onAdd?: () => void; onAskAya?: () => void; onRefresh: () => void
}) {
  const [nav, navigate] = useReducer(bo1AyaRoomsNavigate, bo1AyaRoomsInitial)
  const [selectedId, setSelectedId] = useState<string | null>(null)
  const [focusTarget, setFocusTarget] = useState<string | null>(null)
  const root = useRef<HTMLDivElement>(null), seenConfirmation = useRef<string | null>(null)
  const ids = useId(), room = BO1_AYA_FASHION_ROOMS.find(r => r.id === nav.room)
  const corner = nav.room ? nav.selections[nav.room] : undefined
  const mode = nav.room ? nav.modes[nav.room] || "showroom" : "showroom"
  const status = bo1AyaRoomsStatus(items,assignments,failures,loading,error)
  const groups = bo1AyaRoomsGroups(items,assignments)
  const unassigned = bo1AyaRoomsUnassigned(items, assignments, failures)
  const unknown = items.filter(item => failures.includes(item.metadata.garment_id))
  const total = (corners: readonly (readonly string[])[]) => corners.reduce((n,c) => n + (groups.get(c[0])?.length || 0),0)
  const totalConfirmed = (corners: readonly (readonly string[])[]) => corners.reduce((n,c) => {
    return n + (groups.get(c[0]) || []).filter(item => assignments.get(item.metadata.garment_id)?.status === "consumed").length
  }, 0)
  const countSuffix = status === "ready" ? "" : " · partial count"
  useEffect(() => {
    if (!active || !confirmedCorner || !confirmationKey || seenConfirmation.current === confirmationKey) return
    seenConfirmation.current = confirmationKey
    if (!nav.room) navigate({type:"corner",corner:confirmedCorner})
  }, [active,confirmedCorner,confirmationKey])
  useEffect(() => {
    if (!active || !focusTarget) return
    const target = root.current?.querySelector<HTMLElement>(`[data-focus="${focusTarget}"]`)
    target?.focus({preventScroll:true})
    target?.scrollIntoView({block:focusTarget === "collection" ? "nearest" : "start"})
    setFocusTarget(null)
  }, [active,focusTarget,nav])
  const openCorner = (value: string) => { navigate({type:"corner",corner:value}); setFocusTarget("collection") }
  const openArticle = (id: string) => { setSelectedId(id); onArticle(id) }
  const selected = room?.corners.find(c => c[0] === corner), members = corner ? groups.get(corner) || [] : []
  return <div className="bo1-rooms" ref={root}>
    <div className="rooms-main">
      <div className="rooms-utility"><span className="eyebrow">MY FASHION ROOMS</span><button type="button" className="quiet" disabled={loading} onClick={onRefresh}>Refresh Collections ↗</button></div>
      {status === "loading" && <p className="rooms-message" role="status">Checking your collections… Counts are not complete yet.</p>}
      {status === "error" && <div className="rooms-message rooms-error" role="alert"><p>{error || "We could not verify your collections. Their contents are currently unknown."}</p><button type="button" disabled={loading} onClick={onRefresh}>Check Again</button></div>}
      {status === "partial" && <p className="rooms-message rooms-warning" role="alert">Some collections could not be verified. Galleries and counts may be incomplete.</p>}
      {status === "ready" && unassigned.length > 0 && <p className="preview-caption">Your rooms show confirmed collections. Pieces waiting for your choice are listed below.</p>}
      {!room ? <>
        <section className="home-intro fade"><div><p className="eyebrow">A LITTLE SPACE. ALL YOUR OWN.</p><h1 data-focus="home" tabIndex={-1}>Style, lived in.<br /><em>Make yourself at home.</em></h1><p>Four rooms. Your essentials. A fresh perspective.<br className="desktop-break" /> to rediscover your personal style.</p></div><div className="intro-aside" aria-hidden="true"><span className="intro-number">04</span><span>ROOMS TO<br />MAKE YOURS</span></div></section>
        <section className="rooms" aria-label="Your Four Fashion Rooms">{BO1_AYA_FASHION_ROOMS.map((r,index) =>
          <button type="button" className={`room-card room-card-${r.id}`} key={r.id} data-focus={r.id} data-room={r.id}
            onClick={() => { navigate({type:"room",id:r.id}); setFocusTarget("room") }}>
            <BO1AyaFashionRoomStage room={r} groups={groups} />
            <div className="room-copy"><span className="room-index">0{index+1}</span><div><span className="eyebrow">{r.note}</span><h2>{r.name}</h2></div><span className="room-arrow" aria-hidden="true">↗</span></div>
            <span className="room-enter">
              Explore the room <span aria-hidden="true">→</span>
              {status !== "error" && (
                <small>
                  {" "}· {total(r.corners)} item(s){totalConfirmed(r.corners) < total(r.corners) ? ` (${totalConfirmed(r.corners)} confirmed)` : " confirmed"}{countSuffix}
                </small>
              )}
            </span>
          </button>)}</section>
      </> : <>
        <nav className="crumb" aria-label="Fil d’Ariane"><button type="button" className="text-action" onClick={() => { navigate({type:"home"}); setFocusTarget(room.id) }}>← My Fashion Rooms</button><span aria-hidden="true">/</span><span>{room.name}</span></nav>
        <header className="room-heading fade"><div><p className="eyebrow">{room.short}</p><h1 data-focus="room" tabIndex={-1}>{room.name}</h1><p>{room.subtitle}</p></div><div className="view-switch" role="group" aria-label="Display mode">
          {(["showroom","gallery"] as const).map(value => <button key={value} type="button" aria-pressed={mode === value} onClick={() => navigate({type:"mode",mode:value})}>{value === "showroom" ? "Showroom" : "Mode galerie"}</button>)}</div></header>
        {mode === "showroom" && <div className="showroom-wrap fade"><BO1AyaFashionRoomStage room={room} interactive groups={groups} selectedCorner={corner} selectedId={selectedId} onCorner={openCorner} onArticle={openArticle} /><p className="stage-hint">Choose a rail, shelf, or display. Every collection is also accessible by keyboard.</p></div>}
        <nav className="collection-nav" aria-label="Go to a collection">{room.corners.map(c => <button type="button" key={c[0]} aria-pressed={corner === c[0]} onClick={() => openCorner(c[0])}>{c[1]}</button>)}</nav>
        {!selected ? <div className="collection-invitation"><span className="tiny-spark" aria-hidden="true">✧</span><div><h2>Where would you like to start?</h2><p>A place for every part of your style.</p></div></div> :
          <section className="collection-spotlight" aria-labelledby={`${ids}-collection`}>
            <div className="collection-heading"><div><span className="eyebrow">COLLECTION SPOTLIGHT</span><h2 id={`${ids}-collection`} data-focus="collection" tabIndex={-1}>{selected[1]}</h2></div><button type="button" className="quiet" onClick={() => {navigate({type:"clear"});setFocusTarget("room")}}>View the Whole Room ↗</button></div>
            {status !== "error" && (
              <p className="preview-caption">
                {members.length} item(s) displayed
                {members.filter(item => assignments.get(item.metadata.garment_id)?.status === "consumed").length < members.length && (
                  ` · ${members.filter(item => assignments.get(item.metadata.garment_id)?.status === "consumed").length} confirmed`
                )}
                {countSuffix}
              </p>
            )}
            {!!members.length && <div className={`product-gallery gallery-${room.id}`}>{members.map(item => {
              const isConfirmed = assignments.get(item.metadata.garment_id)?.status === "consumed"
              return (
                <button
                  key={item.metadata.garment_id}
                  type="button"
                  className={`product${selectedId === item.metadata.garment_id ? " is-selected" : ""}${!isConfirmed ? " is-provisional" : ""}`}
                  data-room-article={item.metadata.garment_id}
                  data-confirmed-article={item.metadata.garment_id}
                  onClick={() => openArticle(item.metadata.garment_id)}
                >
                  <span className="product-photo">
                    <BO1AyaFashionImage key={item.image_url} item={item} />
                    {!isConfirmed && <span className="product-badge-provisional">Please review</span>}
                    <span className="product-open" aria-hidden="true">↗</span>
                  </span>
                  <span className="product-copy">
                    <strong>{bo1AyaFashionLabel(item)}</strong>
                    <small>{isConfirmed ? "Confirmed collection" : "Suggested collection · please review"}</small>
                  </span>
                </button>
              )
            })}</div>}
            {!members.length && status === "ready" && <div className={`smart-empty empty-${room.id}`}><span className="empty-motif" aria-hidden="true">✧</span><div><h3>A space of its own.</h3><p>{selected[1]} is waiting for its first item.</p></div><button type="button" className="primary" onClick={() => onArrange()}>View Items to Organize</button>{onAdd && <button type="button" className="quiet" onClick={onAdd}>Add a New Item +</button>}</div>}
            {!members.length && status !== "ready" && <p role="status">We could not verify this collection's contents. It may contain items.</p>}
            <button type="button" className="text-action arrangement-link" onClick={() => onArrange()}>Choose a Collection for an Existing Item →</button>
          </section>}
      </>}
      {!!unassigned.length && <section className="rooms-unassigned rooms-pieces" aria-label="Pieces Looking for a Home">
        <h2>Pieces Looking for a Home <small>· {unassigned.length}</small></h2>
        <p>Saved in your wardrobe, but not yet confirmed in a collection. Choose a collection to give each piece a place.</p>
        <div className="rooms-piece-grid">{unassigned.map(item => <article className="rooms-piece" key={item.metadata.garment_id}>
          <BO1AyaFashionImage item={item} /><div><h3>{bo1AyaFashionLabel(item)}</h3><span>{item.metadata.category.replace(/_/g, " ")}</span><p>No confirmed collection</p>
          <button type="button" className="primary" disabled={loading} onClick={() => onArrange(item.metadata.garment_id)} aria-label={`Choose a Collection for ${bo1AyaFashionLabel(item)}`}>Choose a Collection</button></div>
        </article>)}</div>
      </section>}
      {!!unknown.length && <section className="rooms-unassigned rooms-pieces" aria-label="Collection checks">
        <h2>A Quick Check Needed</h2><div className="rooms-piece-grid">{unknown.map(item => <article className="rooms-piece" key={item.metadata.garment_id}>
          <BO1AyaFashionImage item={item}/><div><h3>{bo1AyaFashionLabel(item)}</h3><p>We couldn't check this item's collection.</p><small>{verificationErrors.get(item.metadata.garment_id)}</small>
          <button type="button" disabled={loading} onClick={() => onRetryItem ? onRetryItem(item.metadata.garment_id) : onRefresh()}>{loading ? "Checking…" : "Try Again"}</button></div>
        </article>)}</div>
      </section>}
      {!unassigned.length && status === "ready" && items.length > 0 && <p className="rooms-sorted" role="status">Every piece has a place.</p>}
      {!items.length && status === "ready" && <p className="rooms-sorted">Your collections are ready for your first piece.</p>}
      <div className="rooms-actions">{onAskAya && <button type="button" className="quiet" onClick={onAskAya}>Ask My Stylist ✨</button>}</div>
    </div>
  </div>
}
