import { useState } from 'react'
import { productColors } from './discoveryOptions'

export type ProductColorChange = { id: string; color: string; secondary_color?: string; original_color?: string; original_secondary_color?: string; colors_corrected?: boolean; color_origin?: string; color_review_required?: boolean; suggested_color?: string; color_audit_status?: string }
type EditableProduct = ProductColorChange & { title: string; image: string }
const catalogueColors = [...new Set([...productColors, 'bronze', 'copper', 'lavender', 'tan', 'steel', 'turquoise', 'peach', 'rust'])]

function canonicalColor(value: string) {
  const normalized = value.toLowerCase().trim()
  if (catalogueColors.includes(normalized)) return normalized
  if (normalized.includes('navy')) return 'navy'
  if (normalized.includes('white')) return 'white'
  if (normalized === 'gray') return 'grey'
  if (normalized === 'multi') return 'multicolor'
  return ''
}

export function matchesProductColors(color: string, requested: string[]) {
  const tokens = color.toLowerCase().split(/[^a-z]+/)
  return requested.every(value => tokens.includes(value) || (value === 'grey' && tokens.includes('gray')) || (value === 'multicolor' && tokens.includes('multi')))
}

export default function ProductColorEditor({ product, onUpdated }: { product: EditableProduct; onUpdated: (product: ProductColorChange) => void }) {
  const [open, setOpen] = useState(false)
  const [primary, setPrimary] = useState('')
  const [secondary, setSecondary] = useState('')
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState('')
  const save = async (restore = false) => {
    setBusy(true); setError('')
    try {
      const response = await fetch(`/api/discovery/products/${encodeURIComponent(product.id)}/colors${restore ? '/reset' : ''}`, {
        method: restore ? 'POST' : 'PATCH', headers: { 'Content-Type': 'application/json' },
        ...(restore ? {} : { body: JSON.stringify({ color: primary, secondary_color: secondary }) }),
      })
      const data = await response.json()
      if (!response.ok) throw new Error(typeof data.detail === 'string' ? data.detail : 'Unable to update colors.')
      const result = data.product
      onUpdated({ id: result.id, color: result.color, secondary_color: result.secondary_color || '',
        original_color: result.original_color, original_secondary_color: result.original_secondary_color || '', colors_corrected: result.colors_corrected,
        color_origin: result.color_origin, color_review_required: result.color_review_required, suggested_color: result.suggested_color, color_audit_status: result.color_audit_status })
      setOpen(false)
    } catch (e) { setError((e as Error).message) }
    finally { setBusy(false) }
  }
  return <div className="bo5-product-editor">
    {product.colors_corrected && <small className="bo5-corrected-label">Colors corrected {product.color_origin === 'automatic' ? 'automatically' : 'locally'} · Original: {product.original_color || 'Unspecified'}</small>}
    {product.color_review_required && <p>Color needs review{product.suggested_color ? ` · Suggested: ${product.suggested_color}` : ''}. Original label retained.</p>}
    <button type="button" className="btn btn-ghost" aria-expanded={open} onClick={() => {
      if (!open) { setPrimary(canonicalColor(product.color)); setSecondary(canonicalColor(product.secondary_color || '')); setError('') }
      setOpen(!open)
    }}>Edit product colors</button>
    {open && <div role="group" aria-label={`Edit colors: ${product.title}`}>
      <p>Correct this catalogue product. Its photo stays unchanged.</p>
      <label className="form-label">Product primary color<select aria-label="Product primary color" value={primary} disabled={busy} onChange={e => { setPrimary(e.target.value); if (secondary === e.target.value) setSecondary('') }}>
        <option value="" disabled>Choose corrected color</option>{catalogueColors.map(color => <option key={color}>{color}</option>)}
      </select></label>
      <label className="form-label">Product secondary color<select aria-label="Product secondary color" value={secondary} disabled={busy} onChange={e => setSecondary(e.target.value)}>
        <option value="">None / unspecified</option>{catalogueColors.filter(color => color !== primary && color !== 'multicolor').map(color => <option key={color}>{color}</option>)}
      </select></label>
      <button type="button" className="btn btn-primary" disabled={busy || !primary} onClick={() => { void save() }}>{busy ? 'Saving…' : 'Save product colors'}</button>
      {product.colors_corrected && <button type="button" className="btn btn-outline" disabled={busy} onClick={() => { void save(true) }}>Restore original colors</button>}
      {error && <p role="alert">{error}</p>}
    </div>}
  </div>
}
