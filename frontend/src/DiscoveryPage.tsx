import ResultPager from './ResultPager'
import { useEffect, useRef, useState } from 'react'
import { Camera, Search, Upload, X } from 'lucide-react'
import OutfitSearch, { type OutfitSearchHandle } from './OutfitSearch'
import { SavedOutfits, type OutfitProduct, type BO5Look } from './OutfitBoard'
import ProductColorEditor, { matchesProductColors } from './ProductColorEditor'
import CatalogueEditor from './CatalogueEditor'
import './bo5-discovery.css'
import { productColors } from './discoveryOptions'
import WebShopSearch from './WebShopSearch'
import { textShoppingQuery, type ShoppingMarket } from './webShopping'

type Product = OutfitProduct & { source: string }
type AppliedFilters = { types: string[]; colors: string[]; genders: string[]; style?: string }
type Status = { count: number; categories: string[]; sources: string[]; job: { state: string; imported: number; target: number; error: string | null } }
const categories = ['Tops', 'Bottoms', 'Dresses', 'Outerwear', 'Shoes', 'Accessories']

async function api<T>(url: string, data?: FormData): Promise<T> {
  const response = await fetch(`/api/discovery/${url}`, data ? { method: 'POST', body: data } : undefined)
  if (!response.ok) {
    const body = await response.json().catch(() => ({}))
    throw new Error(typeof body.detail === 'string' ? body.detail : `Request failed (${response.status}).`)
  }
  return response.json()
}

export default function DiscoveryPage({ saved, onSaveOutfit, onRemoveOutfit }: { saved: BO5Look[]; onSaveOutfit: (look: BO5Look) => void; onRemoveOutfit: (id: string) => void }) {
  const [status, setStatus] = useState<Status | null>(null)
  const [error, setError] = useState('')
  const [query, setQuery] = useState('')
  const [shoppingMarket, setShoppingMarket] = useState<ShoppingMarket>('tn')
  const [image, setImage] = useState<File | null>(null)
  const [preview, setPreview] = useState('')
  const [category, setCategory] = useState('')
  const [requiredColor, setRequiredColor] = useState('')
  const [catalogueOpen, setCatalogueOpen] = useState(false)
  const [visibleCount, setVisibleCount] = useState(8)
  const [results, setResults] = useState<Product[]>([])
  const [appliedFilters, setAppliedFilters] = useState<AppliedFilters>({ types: [], colors: [], genders: [] })
  const [searched, setSearched] = useState(false)
  const [busy, setBusy] = useState(false)
  const [setupBusy, setSetupBusy] = useState(false)
  const [catalogueSize, setCatalogueSize] = useState('5000')
  const [crop, setCrop] = useState(false)
  const [bounds, setBounds] = useState([0, 0, 1, 1])
  const [weight, setWeight] = useState(0.7)
  const [message, setMessage] = useState('')
  const [outfitBusy, setOutfitBusy] = useState(false)
  const outfitRef = useRef<OutfitSearchHandle>(null)
  const canvas = useRef<HTMLCanvasElement>(null)
  const requestId = useRef(0)

  const refresh = () => api<Status>('status').then(setStatus)
  useEffect(() => {
    let active = true
    const update = () => api<Status>('status').then(value => { if (active) {
      setStatus(value)
      setError(previous => previous === 'The discovery service is unavailable. Start the API and retry.' ? '' : previous)
    } })
      .catch(() => { if (active) setError('The discovery service is unavailable. Start the API and retry.') })
    update()
    const timer = setInterval(update, 4000)
    return () => { active = false; clearInterval(timer); requestId.current++ }
  }, [])
  useEffect(() => {
    if (!image) { setPreview(''); return }
    const url = URL.createObjectURL(image)
    setPreview(url)
    return () => URL.revokeObjectURL(url)
  }, [image])
  useEffect(() => {
    if (!preview || !canvas.current) return
    const picture = new Image()
    let active = true
    picture.onload = () => {
      if (!active || !canvas.current) return
      const target = canvas.current
      const ctx = target.getContext('2d')!
      target.width = 500; target.height = Math.round(500 * picture.height / picture.width)
      ctx.drawImage(picture, 0, 0, target.width, target.height)
      if (crop) {
        const [left, top, right, bottom] = bounds
        ctx.fillStyle = 'rgba(0,0,0,0.4)'
        ctx.fillRect(0, 0, target.width, target.height)
        ctx.drawImage(picture, left * picture.width, top * picture.height,
          (right-left) * picture.width, (bottom-top) * picture.height,
          left * target.width, top * target.height, (right-left) * target.width, (bottom-top) * target.height)
        ctx.strokeStyle = '#ffffff'; ctx.lineWidth = 3
        ctx.strokeRect(left * target.width, top * target.height, (right-left) * target.width, (bottom-top) * target.height)
      }
    }
    picture.src = preview
    return () => { active = false }
  }, [preview, crop, bounds])

  const invalidate = () => { requestId.current++; setResults([]); setSearched(false) }
  const search = async () => {
    if (image && !crop) { await outfitRef.current?.search(); return }
    setError(''); setMessage(''); setBusy(true); setVisibleCount(8); setResults([]); setSearched(false)
    const id = ++requestId.current
    const data = new FormData()
    data.set('text', query); data.set('category', category); data.set('image_weight', String(weight))
    data.set('required_color', requiredColor)
    if (image) data.set('image', image)
    if (crop && image) ['left', 'top', 'right', 'bottom'].forEach((name, i) => data.set(name, String(bounds[i])))
    try {
      const response = await api<{ results: Product[]; applied_filters: AppliedFilters }>('search', data)
      if (id === requestId.current) { setResults(response.results); setAppliedFilters(response.applied_filters); setSearched(true) }
    } catch (e) { if (id === requestId.current) setError((e as Error).message) }
    finally { setBusy(false) }
  }
  const importCatalogue = async () => {
    setError(''); setMessage(''); setSetupBusy(true)
    const data = new FormData(); data.set('limit', catalogueSize)
    try { await api('import-ashraq', data); await refresh() }
    catch (e) { setError((e as Error).message) }
    finally { setSetupBusy(false) }
  }
  const addProduct = async (event: React.FormEvent<HTMLFormElement>) => {
    event.preventDefault(); setError(''); setMessage(''); setSetupBusy(true)
    const form = event.currentTarget
    try { await api('products', new FormData(form)); form.reset(); setMessage('Garment added to the searchable catalogue.'); await refresh() }
    catch (e) { setError((e as Error).message) }
    finally { setSetupBusy(false) }
  }
  const running = status?.job.state === 'running'
  return <div className="page bo5-page">
    <header className="page-title"><div><span className="eyebrow">Visual discovery</span><h1>Find the pieces you love.</h1></div></header>
    <section className="panel bo5-catalogue">
      <strong>{status ? `${status.count} searchable garments` : 'Connecting to catalogue…'}</strong>
      {status && <p>{status.sources.length ? `Sources: ${status.sources.join(', ')}` : 'Start with a product sample or add your own garments.'}</p>}
      <label className="form-label">Dataset products to index
        <select value={catalogueSize} disabled={setupBusy || running} onChange={e => setCatalogueSize(e.target.value)}>
          <option value="200">200 products</option><option value="1000">1,000 products</option><option value="5000">5,000 products</option>
        </select>
      </label>
      <button className="btn btn-soft" disabled={!status || setupBusy || running} onClick={importCatalogue}>Import {Number(catalogueSize).toLocaleString('en-US')} products</button>
      <p>Import expands the Ashraq catalogue to the selected dataset size. Already indexed products are skipped without duplicates; your uploaded garments are kept.</p>
      {running && <p role="status">Preparing catalogue: {status.job.imported} / {status.job.target}. The first import also downloads the image model.</p>}
      {status?.job.state === 'complete' && <p role="status">Import complete: {status.job.imported} dataset products indexed.</p>}
      {status?.job.state === 'failed' && <p role="alert">{status.job.error}</p>}
      <button type="button" className="btn btn-outline" aria-expanded={catalogueOpen} onClick={() => setCatalogueOpen(!catalogueOpen)}>{catalogueOpen ? 'Close catalogue editor' : 'Browse and correct product colors'}</button>
      {catalogueOpen && <CatalogueEditor />}
      <details><summary>Add your own garment</summary><form className="bo5-add" onSubmit={addProduct}>
        <label className="form-label">Garment name<input name="title" required maxLength={200} /></label>
        <label className="form-label">Category<select name="category">{categories.map(x => <option key={x}>{x}</option>)}</select></label>
        <label className="form-label">Color<input name="color" maxLength={80} /></label>
        <label className="form-label">Catalogue gender label<select name="gender"><option value="">Unspecified</option>{['Men', 'Women', 'Unisex', 'Boys', 'Girls'].map(value => <option key={value}>{value}</option>)}</select></label>
        <label className="form-label">Garment photo<input name="image" type="file" accept="image/jpeg,image/png,image/webp" required /></label>
        <button className="btn btn-outline" disabled={setupBusy || running}><Upload size={16} />{setupBusy ? 'Adding…' : 'Add to catalogue'}</button>
      </form></details>
    </section>
    <form className="discover-search" onSubmit={e => { e.preventDefault(); search() }}>
      <label className="field"><Search /><input disabled={Boolean(image && !crop)} value={query} onChange={e => { invalidate(); setQuery(e.target.value) }} placeholder={image && !crop ? 'Edit detected pieces below to search this outfit' : 'e.g. blue jeans or white cotton shirt'} aria-label="Describe a garment" maxLength={500} /></label>
      <label className="icon-upload" title="Upload inspiration"><Camera /><input aria-label="Upload inspiration" type="file" accept="image/jpeg,image/png,image/webp" onChange={e => {
        const file = e.target.files?.[0]; if (!file) return
        if (file.size > 10 * 1024 * 1024) { setError('Choose an image smaller than 10 MB.'); return }
        invalidate(); setQuery(''); setCategory(''); setImage(file); setCrop(false); setBounds([0, 0, 1, 1])
      }} /></label>
      <button className="btn btn-primary" disabled={busy || outfitBusy || !status?.count || (!query.trim() && !image)}>{busy || outfitBusy ? 'Working…' : 'Search'}</button>
    </form>
    <div className="bo5-controls"><label>Category<select disabled={Boolean(image && !crop)} aria-label="Search category" value={category} onChange={e => { invalidate(); setCategory(e.target.value) }}><option value="">All categories</option>{categories.map(x => <option key={x}>{x}</option>)}</select></label>
      <label>Required color<select aria-label="Required color" value={requiredColor} onChange={e => { invalidate(); setRequiredColor(e.target.value) }}><option value="">Use text or detected colors</option>{productColors.map(color => <option key={color} value={color}>{color === 'white' ? 'White / Blanc' : color.charAt(0).toUpperCase() + color.slice(1)}</option>)}</select></label>
      {image && crop && query.trim() && <label>Image influence: {Math.round(weight * 100)}%<input aria-label="Image influence" type="range" min={0} max={1} step={0.1} value={weight} onChange={e => { invalidate(); setWeight(Number(e.target.value)) }} /></label>}
    </div>
    {requiredColor && <p role="status">Required color: {requiredColor}. This overrides text and detected colors for every searched piece. Products labelled with other colors are excluded.</p>}
    <p className="disclaimer">Type, color and men/women terms filter the catalogue before ranking by similarity. For example, “black tops men” only shows black tops labelled Men. English descriptions work best.</p>
    <label className="form-label bo5-shopping-market">Marché pour la recherche web<select aria-label="Marché pour la recherche web" value={shoppingMarket} onChange={event => setShoppingMarket(event.target.value as ShoppingMarket)}><option value="international">International</option><option value="tn">Tunisie</option><option value="fr">France</option></select></label>
    {(!image || crop) && <WebShopSearch query={textShoppingQuery(query, requiredColor, productColors)} market={shoppingMarket} label="la description" />}
    {image && <section className="panel bo5-inspiration"><div className="section-head"><strong>{image.name}</strong><button aria-label="Remove inspiration" className="icon-button" onClick={() => { invalidate(); setImage(null) }}><X /></button></div>
      <canvas ref={canvas} style={{ display: crop ? 'block' : 'none' }} aria-label="Selected image and crop preview" />
      <label><input type="checkbox" checked={crop} onChange={e => { invalidate(); setCrop(e.target.checked) }} /> Select one garment from this look</label>
      {crop && <div className="bo5-controls">{['Left', 'Top', 'Right', 'Bottom'].map((label, i) => <label key={label}>{label}: {Math.round(bounds[i] * 100)}%<input aria-label={`Crop ${label.toLowerCase()}`} type="range" min={0} max={1} step={0.01} value={bounds[i]} onChange={e => { invalidate(); setBounds(bounds.map((x, j) => j === i ? Number(e.target.value) : x)) }} /></label>)}</div>}
      {!crop && <OutfitSearch ref={outfitRef} image={image} preview={preview} onBusyChange={setOutfitBusy} onSaveOutfit={onSaveOutfit} requiredColor={requiredColor} shoppingMarket={shoppingMarket} />}
    </section>}
    {error && <p className="bo5-alert" role="alert">{error}</p>}{message && <p role="status">{message}</p>}
    {searched && <section><div className="section-head"><div><h2>{results.length ? 'Matching products' : 'No products match your search'}</h2>
      {(appliedFilters.types.length > 0 || appliedFilters.colors.length > 0 || appliedFilters.genders?.length > 0) && <p>{[appliedFilters.types.length ? `Product type: ${appliedFilters.types.map(type => type.replace(/_/g, ' ')).join(', ')}` : '', appliedFilters.colors.length ? `Color: ${appliedFilters.colors.join(', ')}` : '', appliedFilters.genders?.length ? `Gender: ${appliedFilters.genders.join(', ')}` : ''].filter(Boolean).join(' · ')}</p>}
    </div><span>{results.length} results</span></div>
      {appliedFilters.style && <p>Coupe / style exigé : {appliedFilters.style}. Les styles différents ou incertains sont exclus.{!results.length ? ' Aucun produit suffisamment compatible dans le catalogue actuel.' : ''}</p>}
      <div className="bo5-results">{results.slice(0, visibleCount).map(item => <article className="panel" key={item.id}><img src={item.image} alt={item.title} loading="lazy" /><h3>{item.title}</h3><p>{[item.category, item.color, item.secondary_color, item.gender].filter(Boolean).join(' · ')}</p><small>Cosine similarity: {item.score.toFixed(3)}</small>{item.matched_style && <small>Style : {item.matched_style}{item.style_match_source === 'visual_model_and_real_photos' ? ' · modèles concordants' : item.style_match_source === 'visual_model' ? ' · estimation visuelle' : ' · libellé catalogue'}</small>}
        <ProductColorEditor product={item} onUpdated={update => {
          setResults(previous => previous.flatMap(product => product.id === update.id ? (matchesProductColors(update.color, appliedFilters.colors) ? [{ ...product, ...update }] : []) : [product]))
          setMessage('Product colors saved. Products that no longer match the active color filter are removed from these results.')
        }} />
      </article>)}</div>
      <ResultPager shown={visibleCount} total={results.length} onMore={() => setVisibleCount(previous => Math.min(previous + 8, results.length))} onAll={() => setVisibleCount(results.length)} />
    </section>}
    <SavedOutfits saved={saved.filter(look => look.outfitPieces?.length)} onRemove={id => {
      try { onRemoveOutfit(id) } catch { setError('Unable to delete the saved outfit. Browser storage is unavailable; retry.') }
    }} />
  </div>
}
