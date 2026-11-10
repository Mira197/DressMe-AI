import type { Look } from './data'
import type { ProductColorChange } from './ProductColorEditor'

export type OutfitProduct = ProductColorChange & { title: string; category: string; gender?: string; image: string; score: number; matched_style?: string; style_match_source?: string }
export type OutfitPiece = { pieceId: string; label: string; product: OutfitProduct; primaryColor?: string; secondaryColor?: string }
export type BO5Look = Look & { outfitPieces?: OutfitPiece[]; createdAt?: string }

export function OutfitBoard({ pieces }: { pieces: OutfitPiece[] }) {
  return <div className="bo5-look-board">{pieces.map(piece => <article key={piece.pieceId}>
    <img src={piece.product.image} alt={piece.product.title} loading="lazy" />
    <small>{piece.label}</small><strong>{piece.product.title}</strong>
    <span>{[piece.product.color, piece.product.secondary_color, piece.product.gender].filter(Boolean).join(' · ')}</span>
    {piece.secondaryColor && <small>Requested colors: {piece.primaryColor || 'Any'} + {piece.secondaryColor}</small>}
  </article>)}</div>
}

export function SavedOutfits({ saved, onRemove }: { saved: BO5Look[]; onRemove: (id: string) => void }) {
  return <section className="bo5-saved-outfits" aria-label="Saved recreated outfits">
    <div className="section-head"><h2>Saved recreated outfits</h2><span>{saved.length} outfits</span></div>
    <p>Your recreated outfits are saved in this browser within Discover Looks.</p>
    {!saved.length && <p>No recreated outfit yet. Upload a look, search its pieces, then choose a product for each piece.</p>}
    {saved.map(look => <details className="panel bo5-saved-look" key={look.id}>
      <summary>{look.name} · {look.outfitPieces?.length || 0} pieces</summary>
      <OutfitBoard pieces={look.outfitPieces || []} />
      <button type="button" className="btn btn-outline" onClick={() => onRemove(look.id)}>Delete saved outfit</button>
    </details>)}
  </section>
}
