import type { BO1AyaView } from "./bo1_aya_wardrobeUXPolicy"
export default function BO1AyaWardrobeNavigation({ value, onChange, onOutfits }: { value: BO1AyaView; onChange: (v: BO1AyaView) => void; onOutfits: () => void }) {
  return <div className="bo1-ux-navigation"><nav aria-label="Votre dressing">
    <button type="button" aria-current={value !== "fashion" ? "page" : undefined} onClick={() => onChange("classic")}>Mon dressing</button>
    <button type="button" aria-current={value === "fashion" ? "page" : undefined} onClick={() => onChange("fashion")}>My Fashion Rooms</button>
  </nav><div className="bo1-ux-options"><label>Affichage<select aria-label="Affichage du dressing" value={value === "fashion" ? "classic" : value} onChange={e => onChange(e.target.value as BO1AyaView)}>
    <option value="classic">Grille</option><option value="gallery">Galerie</option><option value="immersive">Immersion 3D</option><option value="insights">Mon dressing en bref</option>
  </select></label><button type="button" onClick={onOutfits}>Mes tenues enregistrées</button></div></div>
}
