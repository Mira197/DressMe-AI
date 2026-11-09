import ResultPager from './ResultPager'
import { forwardRef, useEffect, useImperativeHandle, useRef, useState } from 'react'
import { OutfitBoard, type OutfitProduct, type OutfitPiece } from './OutfitBoard'
import type { Look } from './data'
import { productColors as colors } from './discoveryOptions'
import ProductColorEditor, { matchesProductColors, type ProductColorChange } from './ProductColorEditor'
import WebShopSearch from './WebShopSearch'
import { pieceShoppingQuery, type ShoppingMarket } from './webShopping'

type Product = OutfitProduct
type Piece = { id: string; kind: string; color: string; secondary_color?: string; style?: string; style_uncertain?: boolean; grouped_count?: number; component_count?: number; box: number[]; preview: string; selected?: boolean; type_uncertain?: boolean; color_uncertain?: boolean; learned_kind?: string; needs_review?: boolean; review_confirmed?: boolean; review_exclude_default?: boolean; review_reasons?: string[] }
type Analysis = { items: Piece[]; supported_types?: Record<string, string>; supported_styles?: Record<string, string[]>; quality_warnings?: string[]; feedback_applied?: boolean }
type Group = Piece & { strict_fit?: boolean; gender: string; results: Product[] }
export type OutfitSearchHandle = { search: () => Promise<void> }
const initialKinds: Record<string, string> = { jackets: 'Jacket', blazers: 'Blazer', coats: 'Coat', tshirts: 'T-shirt', shirts: 'Shirt', sweaters: 'Sweater', jeans: 'Jeans', trousers: 'Trousers', shorts: 'Shorts', skirts: 'Skirt', dresses: 'Dress', shoes: 'Shoes', sneakers: 'Sneakers', boots: 'Boots', sandals: 'Sandals', slippers: 'Slippers', bags: 'Bag', hats: 'Hat', watches: 'Watch' }
const footwear = new Set(['shoes', 'sneakers', 'boots', 'sandals', 'slippers', 'heels', 'flats', 'loafers'])

async function request<T>(route: string, data: FormData): Promise<T> {
  const response = await fetch(`/api/discovery/${route}`, { method: 'POST', body: data })
  const payload = await response.json().catch(() => ({}))
  if (!response.ok) throw new Error(typeof payload.detail === 'string' ? payload.detail : 'The request failed. Please retry.')
  return payload
}

const OutfitSearch = forwardRef<OutfitSearchHandle, { image: File; preview: string; onBusyChange: (busy: boolean) => void; onSaveOutfit: (look: Look) => void; requiredColor: string; shoppingMarket: ShoppingMarket }>(function OutfitSearch({ image, preview, onBusyChange, onSaveOutfit, requiredColor, shoppingMarket }, ref) {
  const [pieces, setPieces] = useState<Piece[]>([])
  const [kinds, setKinds] = useState(initialKinds)
  const [styles, setStyles] = useState<Record<string, string[]>>({})
  const [gender, setGender] = useState('')
  const [feedbackBusy, setFeedbackBusy] = useState(false)
  const [feedbackApplied, setFeedbackApplied] = useState(false)
  const [feedbackMessage, setFeedbackMessage] = useState('')
  const [qualityWarnings, setQualityWarnings] = useState<string[]>([])
  const [analyzing, setAnalyzing] = useState(true)
  const [searching, setSearching] = useState(false)
  const [error, setError] = useState('')
  const [visibleCounts, setVisibleCounts] = useState<Record<string, number>>({})
  const [groups, setGroups] = useState<Group[] | null>(null)
  const [chosen, setChosen] = useState<Record<string, Product>>({})
  const [outfitName, setOutfitName] = useState('My recreated look')
  const [savedMessage, setSavedMessage] = useState('')
  const generation = useRef(0)
  const analyze = async (refresh = false) => {
    const current = ++generation.current
    setAnalyzing(true); setSearching(false); setError(''); setPieces([]); setVisibleCounts({}); setGroups(null); setChosen({}); setSavedMessage('')
    const data = new FormData(); data.set('image', image); data.set('refresh', String(refresh))
    try {
      const result = await request<Analysis>('analyze-outfit', data)
      if (generation.current !== current) return
      const supported = result.supported_types || kinds
      setKinds(supported)
      setStyles(result.supported_styles || {})
      setQualityWarnings(result.quality_warnings || [])
      setFeedbackApplied(Boolean(result.feedback_applied))
      setFeedbackMessage('')
      setPieces(result.items.map(item => ({ ...item, kind: Object.keys(supported).includes(item.kind) ? item.kind : '', selected: !item.review_exclude_default })))
    } catch (e) { if (generation.current === current) setError((e as Error).message) }
    finally { if (generation.current === current) setAnalyzing(false) }
  }
  useEffect(() => { void analyze(); return () => { generation.current++ } }, [image])
  useEffect(() => { onBusyChange(analyzing || searching || feedbackBusy); return () => onBusyChange(false) }, [analyzing, searching, feedbackBusy, onBusyChange])
  const invalidate = () => { generation.current++; setGroups(null); setSearching(false); setChosen({}); setSavedMessage('') }
  const previousColor = useRef(requiredColor)
  useEffect(() => {
    if (previousColor.current === requiredColor) return
    previousColor.current = requiredColor
    if (!analyzing) invalidate()
  }, [requiredColor])
  const update = (id: string, patch: Partial<Piece>) => {
    invalidate(); setFeedbackMessage(''); setPieces(previous => previous.map(item => item.id === id ? { ...item, ...patch, review_confirmed: false } : item))
  }
  const saveCorrections = async (reset = false) => {
    const selected = pieces.filter(item => item.selected)
    if (!reset && selected.some(item => !Object.keys(kinds).includes(item.kind))) {
      setError('Choose the correct type for every selected piece before saving corrections.'); return
    }
    const current = generation.current
    setFeedbackBusy(true); setError(''); setFeedbackMessage('')
    const data = new FormData(); data.set('image', image); data.set('reset', String(reset))
    data.set('parts', JSON.stringify(selected.map(({ kind, color, secondary_color, style, box }) => ({ kind, color, secondary_color: secondary_color || '', style: style || '', box }))))
    try {
      await request('outfit-feedback', data)
      if (generation.current !== current) return
      if (reset) { await analyze(true) }
      else {
        invalidate(); setFeedbackApplied(true)
        setPieces(previous => previous.filter(item => item.selected).map(item => ({ ...item, review_confirmed: true, needs_review: false, review_reasons: [], type_uncertain: false, color_uncertain: false, style_uncertain: false })))
        setFeedbackMessage('Corrections saved locally for this exact image. The original photo is not stored; model weights are unchanged.')
      }
    } catch (e) { if (generation.current === current) setError((e as Error).message) }
    finally { setFeedbackBusy(false) }
  }
  const search = async () => {
    if (analyzing || searching || feedbackBusy) return
    const selected = pieces.filter(item => item.selected)
    if (!selected.length) { setError('Select a detected garment, or use a manual crop.'); return }
    if (selected.some(item => !Object.keys(kinds).includes(item.kind))) { setError('Choose a supported type for each selected piece before searching.'); return }
    const current = ++generation.current
    setSearching(true); setError(''); setVisibleCounts({}); setGroups(null); setChosen({}); setSavedMessage('')
    const data = new FormData(); data.set('image', image); data.set('gender', gender)
    data.set('required_color', requiredColor)
    data.set('parts', JSON.stringify(selected.map(({ kind, color, secondary_color, style, box }) => ({ kind, color, style: style || '', secondary_color: secondary_color || '', box }))))
    try {
      const result = await request<{ groups: Group[] }>('search-outfit', data)
      if (generation.current === current) setGroups(result.groups)
    } catch (e) { if (generation.current === current) setError((e as Error).message) }
    finally { if (generation.current === current) setSearching(false) }
  }
  useImperativeHandle(ref, () => ({ search }))
  const selectedPieces: OutfitPiece[] = (groups || []).flatMap(group => chosen[group.id]
    ? [{ pieceId: group.id, label: [group.style, kinds[group.kind]].filter(Boolean).join(' '), product: chosen[group.id], primaryColor: group.color, secondaryColor: group.secondary_color }] : [])
  const complete = Boolean(groups?.length && selectedPieces.length === groups.length)
  const updateProductColors = (update: ProductColorChange) => {
    setGroups(previous => previous?.map(group => ({ ...group, results: group.results.flatMap(product =>
      product.id === update.id ? (matchesProductColors(update.color, group.color ? [group.color] : []) ? [{ ...product, ...update }] : []) : [product]) })) || null)
    setChosen(previous => {
      const next = { ...previous }
      for (const [id, product] of Object.entries(next)) {
        if (product.id !== update.id) continue
        const group = groups?.find(item => item.id === id)
        if (matchesProductColors(update.color, group?.color ? [group.color] : [])) next[id] = { ...product, ...update }
        else delete next[id]
      }
      return next
    })
    setSavedMessage('')
  }
  const selectedFootwear = pieces.filter(item => item.selected && footwear.has(item.kind))
  const mergeSelectedShoes = () => {
    if (selectedFootwear.length !== 2) return
    const first = selectedFootwear[0]
    const ids = new Set(selectedFootwear.map(item => item.id))
    const box = [Math.min(...selectedFootwear.map(item => item.box[0])), Math.min(...selectedFootwear.map(item => item.box[1])),
      Math.max(...selectedFootwear.map(item => item.box[2])), Math.max(...selectedFootwear.map(item => item.box[3]))]
    const merged = { ...first, box, grouped_count: 2, secondary_color: first.secondary_color || selectedFootwear.find(item => item.color !== first.color)?.color || '' }
    invalidate(); setPieces(previous => previous.flatMap(item => item.id === first.id ? [merged] : ids.has(item.id) ? [] : [item]))
  }
  const saveOutfit = () => {
    if (!complete || !outfitName.trim() || savedMessage) return
    try {
      onSaveOutfit({ id: `discovery-${crypto.randomUUID()}`, name: outfitName.trim(),
        subtitle: `${selectedPieces.length} pieces recreated from an image`,
        image: selectedPieces[0].product.image, items: selectedPieces.map(piece => piece.product.id),
        outfitPieces: selectedPieces, createdAt: new Date().toISOString() })
      setError('')
      setSavedMessage('Outfit saved. Find it below in Saved recreated outfits or in My Wardrobe → Outfits.')
    } catch { setError('Unable to save this outfit. Browser storage may be full or unavailable. Your selection is still here; retry saving.') }
  }
  return <section className="bo5-outfit">
    <h2>Detect clothing and accessories</h2>
    {analyzing && <p role="status">Detecting visible garments and their colors. The first analysis may take longer while the model loads.</p>}
    {!analyzing && <>
      {qualityWarnings.map(warning => <p className="bo5-review-notice" key={warning}>{warning}</p>)}
      {feedbackApplied && <p className="bo5-review-notice">Using your saved corrections for this image.</p>}
      <div className="bo5-outfit-photo"><img src={preview} alt="Uploaded outfit with detected garment regions" />
        <svg viewBox="0 0 100 100" preserveAspectRatio="none" aria-label="Detected garment boxes">
          {pieces.map((item, index) => <g key={item.id}><rect x={item.box[0] * 100} y={item.box[1] * 100} width={(item.box[2] - item.box[0]) * 100} height={(item.box[3] - item.box[1]) * 100} fill="none" stroke={item.selected ? '#f59e0b' : '#9ca3af'} strokeWidth="0.6" />
            <text x={item.box[0] * 100 + 1} y={Math.max(3, item.box[1] * 100 + 3)} fill="white" stroke="#500724" strokeWidth="0.15" fontSize="3">{index + 1}</text></g>)}
        </svg>
      </div>
      <p>{Object.keys(kinds).length} supported item types. Check the suggested types and colors before searching. Items outside the photo cannot be detected.</p>
      <button type="button" className="btn btn-outline" disabled={searching} onClick={() => { void analyze(true) }}>Re-detect image</button>
      <label className="form-label">Catalogue target
        <select aria-label="Outfit catalogue target" value={gender} onChange={e => { invalidate(); setGender(e.target.value) }}><option value="">Any catalogue label</option>{['Men', 'Women', 'Unisex', 'Boys', 'Girls'].map(value => <option key={value}>{value}</option>)}</select>
        <small>Choose Men, Women or Unisex to filter by the product's catalogue label. No label is inferred from the photo. Any catalogue label includes all products matching the detected type and color.</small>
      </label>
      {pieces.some(item => item.needs_review) && <p className="bo5-review-notice">{pieces.filter(item => item.needs_review).length} pieces need review. Compare each crop with the photo before confirming type, colors and fit. Scores are similarities, not probabilities.</p>}
      {!pieces.length && !error && <p>No clothing or supported accessory was detected with sufficient confidence. Add a piece manually, choose its type and color, then search. Use a crop if the image contains several objects.</p>}
      <button type="button" className="btn btn-outline" disabled={searching || pieces.length >= 12} onClick={() => {
        invalidate(); setPieces(previous => [...previous, { id: `manual-${crypto.randomUUID()}`, kind: '', color: '', box: [0, 0, 1, 1], preview, selected: true }])
      }}>Add a piece manually</button>
      <div className="bo5-detected-pieces">{pieces.map((item, index) => <article className="panel" key={item.id}>
        <label><input type="checkbox" checked={Boolean(item.selected)} onChange={e => update(item.id, { selected: e.target.checked })} /> Piece {index + 1}{item.grouped_count === 2 ? ' · One pair' : ''}{item.kind === 'watches' && (item.component_count || 0) > 1 ? ' · One watch' : ''}</label>
        {item.review_confirmed ? <span className="bo5-review-badge confirmed">Confirmed by you</span> : item.needs_review && <span className="bo5-review-badge">Check this piece</span>}
        {item.review_reasons?.length ? <details className="bo5-review-details"><summary>Why review?</summary><ul>{item.review_reasons.map(reason => <li key={reason}>{reason}</li>)}</ul></details> : null}
        <img src={item.preview} alt={`Detected ${kinds[item.kind] || 'item'} crop`} />
        <label className="form-label">Type<select aria-label={`Piece ${index + 1} type`} value={item.kind} onChange={e => update(item.id, { kind: e.target.value, style: '', style_uncertain: false, type_uncertain: false })}><option value="" disabled>Choose type</option>{Object.entries(kinds).map(([value, label]) => <option key={value} value={value}>{label}</option>)}</select>{!item.kind && <small>Unknown detected type. Choose the correct product type.</small>}{item.type_uncertain && <small>Type needs confirmation; check the visible shape and details before searching.</small>}</label>
        <label className="form-label">Style / fit<select aria-label={`Piece ${index + 1} style`} value={item.style || ''} onChange={e => update(item.id, { style: e.target.value, style_uncertain: false })}><option value="">Any style / not detected</option>{(styles[item.kind] || []).map(value => <option key={value}>{value}</option>)}</select>{item.style_uncertain && item.style && <small>Suggested style; confirm the visible cut or design.</small>}<small>Style strict : seuls les produits au style indiqué ou suffisamment reconnu sont affichés. Les styles incertains sont exclus.</small></label>
        <label className="form-label">Primary color<select aria-label={`Piece ${index + 1} color`} value={requiredColor || item.color} disabled={Boolean(requiredColor)} onChange={e => update(item.id, { color: e.target.value, secondary_color: item.secondary_color === e.target.value ? '' : item.secondary_color, color_uncertain: false })}><option value="">Any color</option>{colors.map(value => <option key={value}>{value}</option>)}</select>{requiredColor ? <small>Required color: {requiredColor}. Change or clear the filter above to use detected colors.</small> : item.color_uncertain && <small>Color needs confirmation; lighting or the background may affect it.</small>}</label>
        {<label className="form-label">Secondary color<select aria-label={`Piece ${index + 1} secondary color`} value={item.secondary_color === (requiredColor || item.color) ? '' : item.secondary_color || ''} onChange={e => update(item.id, { secondary_color: e.target.value })}><option value="">None / not detected</option>{colors.filter(value => value !== (requiredColor || item.color)).map(value => <option key={value}>{value}</option>)}</select><small>Optional. Helps rank designs with this accent color; the primary color filters the catalogue.</small></label>}
        {item.kind && <WebShopSearch compact market={shoppingMarket} label={`la pièce ${index + 1}`} query={pieceShoppingQuery({ type: kinds[item.kind], color: requiredColor || item.color, secondaryColor: item.secondary_color, style: item.style, target: gender })} />}
      </article>)}</div>
      <div className="bo5-review-actions">
        <button type="button" className="btn btn-outline" disabled={feedbackBusy || searching} onClick={() => { void saveCorrections() }}>{feedbackBusy ? 'Saving…' : 'Save these corrections for this image'}</button>
        {feedbackApplied && <button type="button" className="btn btn-ghost" disabled={feedbackBusy || searching} onClick={() => { void saveCorrections(true) }}>Use model suggestions again</button>}
      </div>
      {feedbackMessage && <p role="status">{feedbackMessage}</p>}
      {selectedFootwear.length === 2 && <button type="button" className="btn btn-outline" disabled={searching} onClick={mergeSelectedShoes}>Group selected shoes as one pair</button>}
      {pieces.length > 0 && <button type="button" className="btn btn-primary" disabled={searching || !pieces.some(item => item.selected)} onClick={search}>{searching ? 'Searching each piece…' : 'Search all selected pieces'}</button>}
    </>}
    {error && <p role="alert" className="bo5-alert">{error}</p>}
    {groups && <div className="bo5-outfit-results">
      <section className="panel bo5-compose" aria-label="Recreate your outfit">
        <div className="section-head"><h2>Recreate your outfit</h2><span>{selectedPieces.length} / {groups.length} pieces selected</span></div>
        <p>Choose one product for each detected piece below. Replacing a product updates the complete outfit preview.</p>
        {selectedPieces.length > 0 && <OutfitBoard pieces={selectedPieces} />}
        {!complete && <p>Select a product for every piece to save the complete outfit. If a piece has no matches, adjust its type, color or catalogue target above and search again, or uncheck it before searching.</p>}
        <label className="form-label">Outfit name<input value={outfitName} maxLength={120} onChange={e => { setOutfitName(e.target.value); setSavedMessage('') }} /></label>
        <button type="button" className="btn btn-primary" disabled={!complete || !outfitName.trim() || Boolean(savedMessage)} onClick={saveOutfit}>Save complete outfit</button>
        {savedMessage && <p role="status">{savedMessage}</p>}
      </section>
      {groups.map(group => <section key={group.id}>
      <div className="section-head"><h3>{group.style ? `${group.style} ` : ''}{kinds[group.kind]} · {group.color || 'Any color'}{group.secondary_color ? ` + ${group.secondary_color}` : ''}{group.gender ? ` · ${group.gender}` : ''}</h3><span>{group.results.length} matches</span></div>
      {group.strict_fit && <p className="disclaimer">Coupe / style exigé : {group.style}. Les styles différents ou incertains sont exclus. Aucun élargissement automatique des résultats.</p>}
      {!group.results.length && group.strict_fit && <p>Aucun produit du catalogue ne correspond suffisamment à ce style et aux autres filtres. Choisis « Any style / not detected » pour rechercher tous les styles.</p>}
      {!group.results.length && !group.strict_fit && <p>No catalogue product matches this piece and the selected filters. Adjust its type, color or target above if needed.</p>}
      <div className="bo5-results">{group.results.slice(0, visibleCounts[group.id] ?? 8).map(product => <article className={`panel ${chosen[group.id]?.id === product.id ? 'bo5-product-selected' : ''}`} key={product.id}><img src={product.image} alt={product.title} loading="lazy" /><h3>{product.title}</h3><p>{[product.category, product.color, product.secondary_color, product.gender].filter(Boolean).join(' · ')}</p><small>Cosine similarity: {product.score.toFixed(3)}</small>{product.matched_style && <small>Style : {product.matched_style}{product.style_match_source === 'visual_model_and_real_photos' ? ' · modèles concordants' : product.style_match_source === 'visual_model' ? ' · estimation visuelle' : ' · libellé catalogue'}</small>}
        <button type="button" className="btn btn-outline" aria-pressed={chosen[group.id]?.id === product.id} onClick={() => {
          setSavedMessage(''); setError(''); setChosen(previous => {
            const next = { ...previous }
            if (next[group.id]?.id === product.id) delete next[group.id]
            else next[group.id] = product
            return next
          })
        }}>{chosen[group.id]?.id === product.id ? 'Selected · remove' : 'Choose for outfit'}</button>
        <ProductColorEditor product={product} onUpdated={updateProductColors} />
      </article>)}</div>
      <ResultPager shown={visibleCounts[group.id] ?? 8} total={group.results.length}
        onMore={() => setVisibleCounts(previous => ({ ...previous, [group.id]: Math.min((previous[group.id] ?? 8) + 8, group.results.length) }))}
        onAll={() => setVisibleCounts(previous => ({ ...previous, [group.id]: group.results.length }))} />
    </section>)}</div>}
  </section>
})
export default OutfitSearch

