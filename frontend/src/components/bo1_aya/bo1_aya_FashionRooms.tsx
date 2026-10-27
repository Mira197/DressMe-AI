import { useEffect, useId, useReducer, useRef, useState } from "react"
import type { BO1AyaGarment, BO1AyaFashionReview } from "../../types/bo1_aya_types"
import { BO1_AYA_FASHION_ROOMS, bo1AyaRoomsGroups, bo1AyaRoomsStatus, bo1AyaRoomsInitial, bo1AyaRoomsNavigate } from "./bo1_aya_fashionRoomsPolicy"
import BO1AyaFashionRoomStage from "./bo1_aya_FashionRoomStage"
import { BO1AyaFashionImage, bo1AyaFashionLabel } from "./bo1_aya_FashionCornerGallery"

export default function BO1AyaFashionRooms({ items, assignments, failures, loading, error, active, confirmedCorner, confirmationKey, onArticle, onArrange, onAdd, onAskAya, onRefresh }: {
  items: BO1AyaGarment[]; assignments: ReadonlyMap<string, BO1AyaFashionReview | null>; failures: string[]
  loading: boolean; error: string | null; active: boolean; confirmedCorner?: string | null; confirmationKey?: string
  onArticle: (id: string) => void; onArrange: () => void; onAdd?: () => void; onAskAya?: () => void; onRefresh: () => void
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
  const total = (corners: readonly (readonly string[])[]) => corners.reduce((n,c) => n + (groups.get(c[0])?.length || 0),0)
  const countSuffix = status === "ready" ? "" : " · décompte partiel"
  useEffect(() => {
    if (!active || !confirmedCorner || !confirmationKey || seenConfirmation.current === confirmationKey) return
    seenConfirmation.current = confirmationKey
    navigate({type:"corner",corner:confirmedCorner})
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
      <div className="rooms-utility"><span className="eyebrow">MY FASHION ROOMS</span><button type="button" className="quiet" disabled={loading} onClick={onRefresh}>Actualiser les collections ↗</button></div>
      {status === "loading" && <p className="rooms-message" role="status">Vérification de vos collections… Les décomptes ne sont pas encore complets.</p>}
      {status === "error" && <div className="rooms-message rooms-error" role="alert"><p>{error || "Impossible de vérifier les classements Fashion. Aucun état vide ne peut être confirmé."}</p><button type="button" disabled={loading} onClick={onRefresh}>Réessayer la lecture</button></div>}
      {status === "partial" && <p className="rooms-message rooms-warning" role="alert">Certains classements n’ont pas pu être vérifiés. Les galeries et compteurs sont partiels.</p>}
      {!room ? <>
        <section className="home-intro fade"><div><p className="eyebrow">A LITTLE SPACE. ALL YOUR OWN.</p><h1 data-focus="home" tabIndex={-1}>Le style se vit.<br /><em>Entrez chez vous.</em></h1><p>Quatre pièces. Vos essentiels. Une autre façon<br className="desktop-break" /> de retrouver ce qui vous ressemble.</p></div><div className="intro-aside" aria-hidden="true"><span className="intro-number">04</span><span>ROOMS TO<br />MAKE YOURS</span></div></section>
        <section className="rooms" aria-label="Les quatre Fashion Rooms">{BO1_AYA_FASHION_ROOMS.map((r,index) =>
          <button type="button" className={`room-card room-card-${r.id}`} key={r.id} data-focus={r.id} data-room={r.id}
            onClick={() => { navigate({type:"room",id:r.id}); setFocusTarget("room") }}>
            <BO1AyaFashionRoomStage room={r} groups={groups} />
            <div className="room-copy"><span className="room-index">0{index+1}</span><div><span className="eyebrow">{r.note}</span><h2>{r.name}</h2></div><span className="room-arrow" aria-hidden="true">↗</span></div>
            <span className="room-enter">Explorer la pièce <span aria-hidden="true">→</span>{status !== "error" && <small> · {total(r.corners)} pièce(s) confirmée(s){countSuffix}</small>}</span>
          </button>)}</section>
      </> : <>
        <nav className="crumb" aria-label="Fil d’Ariane"><button type="button" className="text-action" onClick={() => { navigate({type:"home"}); setFocusTarget(room.id) }}>← My Fashion Rooms</button><span aria-hidden="true">/</span><span>{room.name}</span></nav>
        <header className="room-heading fade"><div><p className="eyebrow">{room.short}</p><h1 data-focus="room" tabIndex={-1}>{room.name}</h1><p>{room.subtitle}</p></div><div className="view-switch" role="group" aria-label="Mode de présentation">
          {(["showroom","gallery"] as const).map(value => <button key={value} type="button" aria-pressed={mode === value} onClick={() => navigate({type:"mode",mode:value})}>{value === "showroom" ? "Showroom" : "Mode galerie"}</button>)}</div></header>
        {mode === "showroom" && <div className="showroom-wrap fade"><BO1AyaFashionRoomStage room={room} interactive groups={groups} selectedCorner={corner} selectedId={selectedId} onCorner={openCorner} onArticle={openArticle} /><p className="stage-hint">↖ Choisissez un portant, une étagère ou un présentoir. Toutes les zones sont accessibles au clavier.</p></div>}
        <nav className="collection-nav" aria-label="Accès direct aux collections">{room.corners.map(c => <button type="button" key={c[0]} aria-pressed={corner === c[0]} onClick={() => openCorner(c[0])}>{c[1]}</button>)}</nav>
        {!selected ? <div className="collection-invitation"><span className="tiny-spark" aria-hidden="true">✧</span><div><h2>Où commence votre visite ?</h2><p>Chaque espace a sa propre collection.</p></div></div> :
          <section className="collection-spotlight" aria-labelledby={`${ids}-collection`}>
            <div className="collection-heading"><div><span className="eyebrow">COLLECTION SPOTLIGHT</span><h2 id={`${ids}-collection`} data-focus="collection" tabIndex={-1}>{selected[1]}</h2></div><button type="button" className="quiet" onClick={() => {navigate({type:"clear"});setFocusTarget("room")}}>Revoir toute la pièce ↗</button></div>
            {status !== "error" && <p className="preview-caption">{members.length} pièce(s) confirmée(s){countSuffix}</p>}
            {!!members.length && <div className={`product-gallery gallery-${room.id}`}>{members.map(item =>
              <button key={item.metadata.garment_id} type="button" className={`product${selectedId === item.metadata.garment_id ? " is-selected" : ""}`} data-room-article={item.metadata.garment_id} onClick={() => openArticle(item.metadata.garment_id)}>
                <span className="product-photo"><BO1AyaFashionImage key={item.image_url} item={item} /><span className="product-open" aria-hidden="true">↗</span></span><span className="product-copy"><strong>{bo1AyaFashionLabel(item)}</strong><small>Collection confirmée · consulter</small></span>
              </button>)}</div>}
            {!members.length && status === "ready" && <div className={`smart-empty empty-${room.id}`}><span className="empty-motif" aria-hidden="true">✧</span><div><h3>Une place vous attend.</h3><p>{selected[1]} attend sa première pièce.</p></div><button type="button" className="primary" onClick={onAdd || onArrange}>{onAdd ? "Ajouter une pièce +" : "Ranger une pièce existante"}</button></div>}
            {!members.length && status !== "ready" && <p role="status">Les articles de cette collection ne sont pas encore vérifiés. Ce résultat ne signifie pas qu’elle est vide.</p>}
            <button type="button" className="text-action arrangement-link" onClick={onArrange}>Choisir la collection d’une pièce existante →</button>
          </section>}
      </>}
      <div className="rooms-actions"><button type="button" className="primary" onClick={onArrange}>Ranger une pièce existante</button>{onAskAya && <button type="button" className="quiet" onClick={onAskAya}>✧ Demander à Aya</button>}</div>
    </div>
  </div>
}
