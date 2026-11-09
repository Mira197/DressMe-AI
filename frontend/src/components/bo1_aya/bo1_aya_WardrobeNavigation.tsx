import type { BO1AyaView } from "./bo1_aya_wardrobeUXPolicy"
export default function BO1AyaWardrobeNavigation({ value, onChange, onOutfits, onCloset }: { value: BO1AyaView; onChange: (v: BO1AyaView) => void; onOutfits: () => void; onCloset: () => void }) {
  return <div className="bo1-ux-navigation"><nav aria-label="Your Wardrobe">
    <button type="button" aria-current={value !== "fashion" && value !== "studio3d" ? "page" : undefined} onClick={() => onChange("classic")}>My Wardrobe</button>
    <button type="button" aria-current={value === "fashion" ? "page" : undefined} onClick={() => onChange("fashion")}>My Fashion Rooms</button>
    <button type="button" aria-current={value === "studio3d" ? "page" : undefined} onClick={() => onChange("studio3d")}>3D Fashion Studio</button>
    <button type="button" onClick={onCloset}>My 3D Closet</button>
  </nav><div className="bo1-ux-options"><label>View<select aria-label="Wardrobe view" value={value === "fashion" || value === "studio3d" ? "classic" : value} onChange={e => onChange(e.target.value as BO1AyaView)}>
    <option value="classic">Classic View</option><option value="gallery">AI Gallery</option><option value="immersive">Immersive 3D</option><option value="insights">Wardrobe Overview</option>
  </select></label><button type="button" onClick={onOutfits}>Saved Outfits</button></div></div>
}
