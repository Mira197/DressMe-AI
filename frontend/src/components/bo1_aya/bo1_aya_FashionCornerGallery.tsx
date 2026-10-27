import { ArrowLeft, ImageOff, Plus } from "lucide-react"
import type { BO1AyaGarment } from "../../types/bo1_aya_types"
import { bo1AyaWardrobeApi } from "../../services/bo1_aya_wardrobeApi"
import { bo1AyaCollectionLabel } from "./bo1_aya_wardrobeUXPolicy"
import { bo1AyaTranslateAttributeValue } from "./bo1_aya_passportPolicy"
export function bo1AyaFashionLabel(item: BO1AyaGarment) { return [item.metadata.category, item.metadata.color].filter((value): value is string => !!value).map(bo1AyaTranslateAttributeValue).join(" · ") }
export function BO1AyaFashionImage({ item }: { item: BO1AyaGarment }) {
  return item.image_url ? <img src={bo1AyaWardrobeApi.imageUrl(item.image_url)} alt={bo1AyaFashionLabel(item)} loading="lazy"
    onError={e => { e.currentTarget.hidden = true; e.currentTarget.parentElement?.classList.add("bo1-fu-image-missing") }} /> : <ImageOff aria-label="Image indisponible" />
}
export default function BO1AyaFashionCornerGallery({ corner, items, partial, onBack, onSelect }: {
  corner: string; items: BO1AyaGarment[]; partial: boolean; onBack: () => void; onSelect: (id: string) => void
}) {
  return <section aria-label={`Articles confirmés : ${corner}`}>
    <button type="button" className="bo1-fu-link" onClick={onBack}><ArrowLeft aria-hidden="true" />Mes collections</button>
    <div className="bo1-fu-section-heading"><div><p className="bo1-fu-eyebrow">CHOISIES PAR VOUS</p><h3>{bo1AyaCollectionLabel(corner)}</h3></div><span>{items.length} pièce{items.length > 1 ? "s" : ""}{partial ? " · partiel" : ""}</span></div>
    {partial && <p role="status">Certains classements restent à charger ou à vérifier. Cette galerie n’est pas exhaustive.</p>}
    {items.length ? <div className="bo1-fu-garments">{items.map(item => <button type="button" key={item.metadata.garment_id} onClick={() => onSelect(item.metadata.garment_id)}>
      <span className="bo1-fu-photo"><BO1AyaFashionImage item={item} /><span className="bo1-fu-photo-fallback">Image indisponible</span></span>
      <strong>{bo1AyaFashionLabel(item)}</strong><span>{item.metadata.season || "Saison non renseignée"}</span><small>Classement confirmé · consulter</small>
    </button>)}</div> : <div className="bo1-fu-empty"><Plus aria-hidden="true" /><h4>Votre prochain chapitre commence ici.</h4>
      <p>{partial ? "Aucun article confirmé chargé pour le moment." : "Aucun article n’a encore de classement confirmé dans ce corner."}</p><p>Sélectionnez un article existant ci-dessous et vérifiez la proposition de CLIP.</p></div>}
  </section>
}
