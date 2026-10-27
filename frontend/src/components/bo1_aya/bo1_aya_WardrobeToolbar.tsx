import { Camera, Search } from "lucide-react"
import type { ChangeEvent } from "react"
export default function BO1AyaWardrobeToolbar({ query, onQuery, category, onCategory, categories, color, onColor, colors, season, onSeason, seasonLabel, busy, onSearch, onImage }: {
  query: string; onQuery: (v: string) => void; category: string; onCategory: (v: string) => void; categories: string[];
  color: string; onColor: (v: string) => void; colors: string[]; season: string; onSeason: (v: string) => void;
  seasonLabel: (v: string) => string; busy: boolean; onSearch: () => void; onImage: (file: File) => void;
}) {
  return <div className="bo1-ux-toolbar"><form onSubmit={e => { e.preventDefault(); onSearch() }} className="bo1-ux-search">
    <Search aria-hidden="true" /><input aria-label="Rechercher une pièce" placeholder="Une veste noire, une robe légère…" value={query} onChange={e => onQuery(e.target.value)} />
    <button type="submit" disabled={busy || !query.trim()}>Rechercher</button></form>
    <label className="bo1-ux-photo-search"><Camera aria-hidden="true" /><span>Avec une photo</span><input aria-label="Rechercher avec une photo" type="file" accept="image/jpeg,image/png,image/webp" disabled={busy}
      onChange={(e: ChangeEvent<HTMLInputElement>) => { const file = e.target.files?.[0]; if (file) onImage(file); e.target.value = "" }} /></label>
    <div className="bo1-ux-filters"><label>Catégorie<select value={category} onChange={e => onCategory(e.target.value)}>{categories.map(c => <option key={c} value={c}>{c === "All" ? "Toutes les catégories" : c}</option>)}</select></label>
      <label>Couleur<select value={color} onChange={e => onColor(e.target.value)}>{["All", ...colors].map(c => <option key={c} value={c}>{c === "All" ? "Toutes les couleurs" : c === "Unknown" ? "Non renseignée" : c}</option>)}</select></label>
      <label>Saison<select value={season} onChange={e => onSeason(e.target.value)}>{["All", "spring", "summer", "autumn", "winter", "all_seasons", "Unknown"].map(s => <option key={s} value={s}>{s === "All" ? "Toutes les saisons" : seasonLabel(s)}</option>)}</select></label></div>
  </div>
}
