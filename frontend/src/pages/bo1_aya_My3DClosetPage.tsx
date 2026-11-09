import { Component, lazy, Suspense, useCallback, useEffect, useRef, useState, type ReactNode } from "react"
import { ArrowLeft, ArrowUp, ArrowDown, RotateCcw, X } from "lucide-react"
import { useBO1AyaWardrobe } from "../hooks/bo1_aya_useWardrobe"
import { bo1AyaWardrobeApi as api } from "../services/bo1_aya_wardrobeApi"
import type { BO1AyaGarment } from "../types/bo1_aya_types"
import { CLOSET_POSES, closetJobId, closetLabel, closetName, closetPlacement, closetSection, type ClosetSection } from "../components/bo1_aya/bo1_aya_closetPolicy"
import type { ClosetCommand, WalkInput } from "../components/bo1_aya/bo1_aya_ClosetScene"
import "../components/bo1_aya/bo1_aya_My3DCloset.css"

const Scene = lazy(() => import('../components/bo1_aya/bo1_aya_ClosetScene'))
const Inspection = lazy(() => import('../components/bo1_aya/bo1_aya_StudioShowroom'))
const sections: [ClosetSection, string][] = [['clothes','Clothes'],['shoes','Shoes'],['bags','Handbags'],['accessories','Accessories'],['other','More Pieces']]
class SceneBoundary extends Component<{children: ReactNode; onFailure: () => void}, {failed: boolean}> {
  state = { failed: false }
  static getDerivedStateFromError() { return {failed: true} }
  componentDidCatch() { this.props.onFailure() }
  render() { return this.state.failed ? null : this.props.children }
}
function webglAvailable() {
  try { const canvas = document.createElement('canvas'); const context = canvas.getContext('webgl2'); if (!context) return false; context.getExtension('WEBGL_lose_context')?.loseContext(); return true } catch { return false }
}

export default function BO1AyaMy3DClosetPage({ onBack }: { onBack: () => void }) {
  const {items, loading, error, refresh} = useBO1AyaWardrobe()
  const [available, setAvailable] = useState(webglAvailable)
  const [compact, setCompact] = useState(() => window.innerWidth < 700)
  const [reduced, setReduced] = useState(() => matchMedia('(prefers-reduced-motion: reduce)').matches)
  const [section, setSection] = useState<ClosetSection>('clothes')
  const [page, setPage] = useState(0)
  const [selected, setSelected] = useState<BO1AyaGarment | null>(null)
  const [command, setCommand] = useState<ClosetCommand>({...CLOSET_POSES.entrance, token: 0})
  const [input, setInput] = useState<WalkInput>({forward:0,side:0,turn:0})
  const [modelUrl, setModelUrl] = useState<string | null>(null)
  const [previewPath, setPreviewPath] = useState('')
  const [previewError, setPreviewError] = useState<string | null>(null)
  const [modelStatus, setModelStatus] = useState('')
  const [checking, setChecking] = useState(false)
  const [collection, setCollection] = useState<string | null>(null)
  const request = useRef(0)
  const inspectionStatus = useCallback((status: string) => setModelStatus(status), [])
  const fail = useCallback(() => setAvailable(false), [])
  useEffect(() => {
    const resize = () => setCompact(window.innerWidth < 700)
    const media = matchMedia('(prefers-reduced-motion: reduce)'); const change = () => setReduced(media.matches)
    window.addEventListener('resize', resize); media.addEventListener('change', change)
    return () => { window.removeEventListener('resize', resize); media.removeEventListener('change', change); request.current++ }
  }, [])
  useEffect(() => {
    if (selected && !items.some(item=>item.metadata.garment_id===selected.metadata.garment_id)) { setSelected(null); setModelUrl(null); request.current++ }
  }, [items, selected])
  useEffect(() => {
    setCollection(null)
    if (!selected) return
    const controller = new AbortController()
    api.fashionConfirmed(selected.metadata.garment_id, controller.signal).then(review => {
      if (!controller.signal.aborted) setCollection(review?.status === 'consumed' && review.final_corner ? `Collection: ${review.final_corner}` : 'Not yet organized into a collection')
    }).catch(() => { if (!controller.signal.aborted) setCollection('Collection details are temporarily unavailable') })
    return () => controller.abort()
  }, [selected?.metadata.garment_id])
  const moveTo = (next: ClosetSection | 'entrance') => {
    setCommand({...CLOSET_POSES[next], token: Date.now()}); setInput({forward:0,side:0,turn:0})
  }
  const select = (item: BO1AyaGarment) => {
    request.current++; setSelected(item); setModelUrl(null); setPreviewPath(''); setPreviewError(null); setChecking(false)
    const target = closetSection(item.metadata.category); setSection(target)
    const index = items.filter(value=>closetSection(value.metadata.category)===target).findIndex(value=>value.metadata.garment_id===item.metadata.garment_id)
    setPage(Math.floor(index/6))
    const placement = closetPlacement(target,index)
    const position: [number,number,number] = target==='clothes' ? [placement.position[0],1.65,-2.7] : [placement.position[0]>0?2.7:-2.7,1.65,placement.position[2]]
    setCommand({position,target:placement.position,token:Date.now()})
  }
  async function openPreview() {
    if (!selected || checking) return
    const id = closetJobId(previewPath)
    if (!id) { setPreviewError('Paste the saved preview link from your 3D Studio download.'); return }
    const token = ++request.current; setChecking(true); setPreviewError(null)
    try {
      const job = await api.studioJob(id)
      if (job.status !== 'completed' || !job.model_url) throw Error('This preview is not ready.')
      const response = await fetch(api.imageUrl(selected.image_url), {cache:'no-store'})
      if (!response.ok) throw Error('The item photo is unavailable.')
      const digest = [...new Uint8Array(await crypto.subtle.digest('SHA-256', await response.arrayBuffer()))].map(n=>n.toString(16).padStart(2,'0')).join('')
      if (digest !== job.source_sha256) throw Error('This preview was made from a different photo. Choose a preview created from this exact item image.')
      if (request.current === token) { setModelUrl(api.imageUrl(job.model_url)); setModelStatus('loading') }
    } catch (failure) { if (request.current === token) setPreviewError(failure instanceof Error ? failure.message : 'This preview is unavailable.') }
    finally { if (request.current === token) setChecking(false) }
  }
  const filtered = items.filter(item=>closetSection(item.metadata.category)===section)
  const displayItems = sections.flatMap(([key])=>items.filter(item=>closetSection(item.metadata.category)===key).slice(key===section?page*6:0,key===section?page*6+6:6))
  function control(label: string, value: WalkInput, icon: ReactNode) {
    return <button aria-label={label} onPointerDown={event=>{event.currentTarget.setPointerCapture(event.pointerId);setInput(value)}} onPointerUp={()=>setInput({forward:0,side:0,turn:0})} onPointerCancel={()=>setInput({forward:0,side:0,turn:0})} onBlur={()=>setInput({forward:0,side:0,turn:0})} onKeyDown={event=>{if(event.key===' '||event.key==='Enter')setInput(value)}} onKeyUp={()=>setInput({forward:0,side:0,turn:0})}>{icon}</button>
  }
  return <section className="bo1-closet">
    <header className="bo1-closet-heading"><div><span>YOUR PRIVATE DRESSING ROOM</span><h1>My 3D Closet</h1><p>Explore the pieces you already love.</p></div><button onClick={onBack}><ArrowLeft size={16}/> Back to My Wardrobe</button></header>
    <nav aria-label="Closet sections" className="bo1-closet-sections">{sections.map(([key,label])=><button key={key} aria-pressed={section===key} onClick={()=>{setSection(key);setPage(0);moveTo(key)}}>{label}<span>{items.filter(item=>closetSection(item.metadata.category)===key).length}</span></button>)}</nav>
    {loading && <p role="status">Opening your wardrobe…</p>}
    {error && <div role="alert">We could not load your wardrobe. <button onClick={()=>void refresh()}>Try Again</button></div>}
    {!loading && !error && items.length===0 && <div className="bo1-closet-notice"><h2>A little room for something you love.</h2><p>Your closet is ready. Add your first piece in My Wardrobe.</p><button onClick={onBack}>Add an Item</button></div>}
    <div className="bo1-closet-stage">
      {available ? <SceneBoundary onFailure={fail}><Suspense fallback={<p role="status">Preparing your room…</p>}><Scene items={displayItems} selected={selected?.metadata.garment_id??null} onSelect={select} command={command} input={input} compact={compact} reduced={reduced} onFailure={fail}/></Suspense></SceneBoundary> : <div className="bo1-closet-notice"><h2>Your collection, at a glance</h2><p>The walk-through view is unavailable on this device. You can still explore every piece below.</p></div>}
      <div className="bo1-closet-room-label" aria-hidden="true">DRESSME <span>THE PRIVATE COLLECTION</span></div>
      <div className="bo1-closet-tools"><button onClick={()=>moveTo('entrance')}><RotateCcw size={15}/> Entrance</button><span>Drag to look · W A S D to walk</span></div>
      <div className="bo1-closet-walk" aria-label="Walking controls">
        {control('Turn left',{forward:0,side:0,turn:1},'↶')}{control('Walk forward',{forward:1,side:0,turn:0},<ArrowUp size={18}/>)}{control('Turn right',{forward:0,side:0,turn:-1},'↷')}
        {control('Step left',{forward:0,side:-1,turn:0},'←')}{control('Walk backward',{forward:-1,side:0,turn:0},<ArrowDown size={18}/>)}{control('Step right',{forward:0,side:1,turn:0},'→')}
      </div>
    </div>
    <section className="bo1-closet-pieces" aria-label="Your items"><header><h2>{sections.find(([key])=>key===section)?.[1]}</h2><p>Photos of your saved pieces · select one to take a closer look.</p></header>
      <div className="bo1-closet-item-strip">{filtered.slice(page*6,page*6+6).map(item=><button key={item.metadata.garment_id} onClick={()=>select(item)} aria-pressed={selected?.metadata.garment_id===item.metadata.garment_id}><img loading="lazy" src={api.imageUrl(item.image_url)} alt={closetName(item)} onError={event=>{event.currentTarget.style.visibility='hidden'}}/><span>{closetName(item)}</span></button>)}</div>
      {!filtered.length && !loading && <p>No saved pieces in this section yet.</p>}
      {filtered.length>6 && <div><button disabled={!page} onClick={()=>setPage(p=>p-1)}>Previous Pieces</button><span> {page+1} of {Math.ceil(filtered.length/6)} </span><button disabled={(page+1)*6>=filtered.length} onClick={()=>setPage(p=>p+1)}>More Pieces</button></div>}
    </section>
    {selected && <aside className="bo1-closet-details" aria-label="Selected item"><button className="bo1-closet-close" aria-label="Close item details" onClick={()=>{request.current++;setSelected(null);setModelUrl(null)}}><X size={20}/></button><div className="bo1-closet-detail-media">{modelUrl && available ? <Suspense fallback={<p>Opening your preview…</p>}><Inspection url={modelUrl} active command={{view:'reset',key:0}} rotate={false} light="neutral" support={false} authored onStatus={inspectionStatus}/></Suspense> : <img src={api.imageUrl(selected.image_url)} alt={closetName(selected)}/>}</div>
      <div><span>TAKE A CLOSER LOOK</span><h2>{closetName(selected)}</h2><p>{modelUrl ? 'Saved 3D preview · drag to rotate, pinch or scroll to zoom.' : 'Photo preview · your saved item, as photographed.'}</p><dl>{(['category','color','season','style'] as const).map(key=><div key={key}><dt>{closetLabel(key)}</dt><dd>{closetLabel(selected.metadata[key])}</dd></div>)}</dl>
      {modelStatus==='error' && <p role="alert">This preview could not be opened. <button onClick={()=>setModelUrl(null)}>View Photo</button></p>}
      {collection && <p>{collection}</p>}
      <details><summary>Open an existing 3D preview</summary><p>If you have already created this item in 3D Studio, paste its download link. We check that it belongs to this photo. Nothing is generated here.</p><input aria-label="Saved preview link" value={previewPath} onChange={event=>setPreviewPath(event.target.value)} placeholder="Paste saved preview link"/><button disabled={checking} onClick={()=>void openPreview()}>{checking?'Checking…':'Open Preview'}</button>{previewError&&<p role="alert">{previewError}</p>}</details>
      {modelUrl&&<a href={modelUrl} download>Download 3D Model</a>}
      <button onClick={()=>{setSelected(null);setModelUrl(null)}}>Continue Exploring</button></div>
    </aside>}
  </section>
}
