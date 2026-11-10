import { useEffect, useState } from 'react'
import ProductColorEditor, { type ProductColorChange } from './ProductColorEditor'

type Product = ProductColorChange & { title: string; image: string; category: string; gender?: string }
type Catalogue = { products: Product[]; total: number; offset: number; limit: number }
type Audit = { state: string; processed: number; total: number; phase?: string; corrected?: number; verified?: number; manual?: number; review?: number; error?: number; detail?: string }

export default function CatalogueEditor() {
  const [query, setQuery] = useState('')
  const [activeQuery, setActiveQuery] = useState('')
  const [offset, setOffset] = useState(0)
  const [result, setResult] = useState<Catalogue | null>(null)
  const [error, setError] = useState('')
  const [busy, setBusy] = useState(true)
  const [reviewOnly, setReviewOnly] = useState(false)
  const [refresh, setRefresh] = useState(0)
  const [audit, setAudit] = useState<Audit | null>(null)
  const [starting, setStarting] = useState(false)
  useEffect(() => {
    let active = true
    let wasRunning = false
    const poll = async () => {
      try {
        const response = await fetch('/api/discovery/color-audit')
        if (!response.ok) return
        const data: Audit = await response.json()
        if (!active) return
        setAudit(data)
        if (wasRunning && data.state !== 'running') setRefresh(value => value+1)
        wasRunning = data.state === 'running'
      } catch { /* Keep browsing available if the server is restarting. */ }
    }
    void poll()
    const timer = window.setInterval(() => { void poll() }, 4000)
    return () => { active = false; window.clearInterval(timer) }
  }, [])
  const startAudit = async () => {
    setStarting(true); setError('')
    try {
      const response = await fetch('/api/discovery/color-audit', { method: 'POST' })
      const data = await response.json()
      if (!response.ok) throw new Error(data.detail || 'Unable to start the audit.')
      setAudit(data)
    } catch (e) { setError((e as Error).message) }
    finally { setStarting(false) }
  }
  useEffect(() => {
    const controller = new AbortController()
    setBusy(true); setError('')
    fetch(`/api/discovery/products?${new URLSearchParams({ query: activeQuery, offset: String(offset), limit: '24', review_only: String(reviewOnly) })}`, { signal: controller.signal })
      .then(async response => { if (!response.ok) throw new Error('Unable to load the catalogue.'); return response.json() as Promise<Catalogue> })
      .then(data => { setResult(data); setBusy(false) })
      .catch(e => { if (!controller.signal.aborted) { setError(e.message); setBusy(false) } })
    return () => controller.abort()
  }, [activeQuery, offset, reviewOnly, refresh])
  return <section className="bo5-catalogue-browser" aria-label="Catalogue color corrections">
    <h2>Correct catalogue colors</h2>
    <p>Browse every product or find it by name. Use multicolor for checked or patterned products when one base color is misleading. Original labels remain available for restoration.</p>
    <button type="button" className="btn btn-outline" disabled={starting || audit?.state === 'running'} onClick={() => { void startAudit() }}>{audit?.state === 'running' ? 'Auditing catalogue…' : 'Audit and correct all catalogue colors'}</button>
    <p>Checks every image. Clear matches are corrected automatically; uncertain products keep their label and are flagged for review. Manual corrections are protected.</p>
    {audit && audit.state !== 'idle' && <div role="status">
      <p>{audit.phase || audit.state} · {audit.processed} / {audit.total}</p>
      {audit.state === 'running' && <progress value={audit.processed} max={Math.max(1, audit.total)} />}
      <p>{audit.corrected || 0} corrected · {audit.verified || 0} consistent · {audit.manual || 0} manual choices preserved · {audit.review || 0} need review{audit.error ? ` · ${audit.error} errors` : ''}</p>
      {audit.detail && <p>{audit.detail}</p>}
    </div>}
    <label><input type="checkbox" checked={reviewOnly} onChange={e => { setReviewOnly(e.target.checked); setOffset(0) }} /> Only products needing color review</label>
    <form className="bo5-catalogue-query" onSubmit={e => { e.preventDefault(); setOffset(0); setActiveQuery(query.trim()); setRefresh(value => value+1) }}>
      <label className="form-label">Find catalogue product<input aria-label="Find catalogue product" value={query} maxLength={200} onChange={e => setQuery(e.target.value)} placeholder="e.g. Highlander Men Blue & Beige Check Shirt" /></label>
      <button type="submit" className="btn btn-outline" disabled={busy}>Find products</button>
    </form>
    {busy && <p role="status">Loading catalogue…</p>}{error && <p role="alert">{error}</p>}
    {!busy && result && <>
      <p role="status">{result.total} products · {result.total ? `${offset+1}–${Math.min(offset+result.limit, result.total)}` : 'No matching product'}</p>
      <div className="bo5-results">{result.products.map(product => <article className="panel" key={product.id}>
        <img src={product.image} alt={product.title} loading="lazy" /><h3>{product.title}</h3>
        <p>{[product.category, product.color, product.secondary_color, product.gender].filter(Boolean).join(' · ')}</p>
        <ProductColorEditor product={product} onUpdated={update => setResult(previous => previous ? { ...previous, products: previous.products.map(item => item.id === update.id ? { ...item, ...update } : item) } : previous)} />
      </article>)}</div>
      <div className="bo5-catalogue-pagination"><button type="button" className="btn btn-outline" disabled={offset === 0} onClick={() => setOffset(Math.max(0, offset-result.limit))}>Previous products</button>
        <button type="button" className="btn btn-outline" disabled={offset+result.limit >= result.total} onClick={() => setOffset(offset+result.limit)}>Next products</button></div>
    </>}
  </section>
}
