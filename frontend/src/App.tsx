import { useEffect, useMemo, useRef, useState, type ReactNode } from "react"
import {
  Bell, CalendarDays, Camera, Check, ChevronLeft, ChevronRight, CircleUserRound,
  CloudSun, Compass, Heart, ImagePlus, Menu, MessageCircle, PersonStanding,
  Palette, Plus, Search, Send, Shirt, ShoppingBag, Sparkles, Sun, Trash2, Upload,
  WandSparkles, X,
} from "lucide-react"
import { initialWardrobe, looks, palette, photos, sampleProducts, stylistLooks, type Garment, type Look } from "./data"
import { useStylist_bo2 } from "./useStylist_bo2"
import { OutfitCard_bo2 } from "./OutfitCard_bo2"
import { StylistChat_bo2 } from "./StylistChat_bo2"
import { StyleDna_bo2 } from "./StyleDna_bo2"
import { TryOnModal_bo2, type TryOnItemBO2 } from "./TryOnModal_bo2"
import { SavedLooksPage_bo2 } from "./SavedLooksPage_bo2"
import { getFavorites_bo2, saveFavorite_bo2, deleteFavorite_bo2 } from "./favorites_api_bo2"
import type { FavoriteOutfitBO2 } from "./favorites_types_bo2"
import type { OutfitItemBO2 } from "./stylist_types_bo2"

type Route = "wardrobe" | "stylist" | "colors" | "saved" | "shopping" | "discover" | "planner"
type EventItem = { id: string; date: string; day: string; occasion: string; outfit: string; temp: number }
type TryOnItem = TryOnItemBO2

const nav = [
  { id: "wardrobe", label: "My Wardrobe", icon: Shirt },
  { id: "stylist", label: "AI Stylist", icon: Sparkles },
  { id: "colors", label: "My Colors", icon: Palette },
  { id: "saved", label: "My Saved Looks", icon: Heart },
  { id: "shopping", label: "Smart Shopping", icon: ShoppingBag },
  { id: "discover", label: "Discover Looks", icon: Compass },
  { id: "planner", label: "Style Planner", icon: CalendarDays },
] as const

const initialEvents: EventItem[] = [
  { id: "e1", date: "14", day: "Mon", occasion: "Work", outfit: "Beige Tailored Blazer", temp: 18 },
  { id: "e2", date: "15", day: "Tue", occasion: "University", outfit: "Cream Knit Cardigan", temp: 20 },
  { id: "e3", date: "16", day: "Wed", occasion: "Coffee", outfit: "Soft Neutral Layers", temp: 19 },
  { id: "e4", date: "17", day: "Thu", occasion: "Presentation", outfit: "Black Tailored Suit", temp: 17 },
  { id: "e5", date: "18", day: "Fri", occasion: "Dinner", outfit: "Rose Midi Dress", temp: 21 },
]

function useLocal<T>(key: string, fallback: T) {
  const [value, setValue] = useState<T>(() => {
    try { const saved = localStorage.getItem(key); return saved ? JSON.parse(saved) : fallback } catch { return fallback }
  })
  useEffect(() => { localStorage.setItem(key, JSON.stringify(value)) }, [key, value])
  return [value, setValue] as const
}

function Button({ children, onClick, variant = "primary", className = "", type = "button", disabled = false }: {
  children: ReactNode; onClick?: () => void; variant?: "primary" | "soft" | "outline" | "ghost"; className?: string; type?: "button" | "submit"; disabled?: boolean
}) {
  return <button type={type} disabled={disabled} onClick={onClick} className={`btn btn-${variant} ${className}`}>{children}</button>
}

function IconButton({ label, children, onClick, active = false }: { label: string; children: ReactNode; onClick?: () => void; active?: boolean }) {
  return <button type="button" aria-label={label} title={label} onClick={onClick} className={`icon-button ${active ? "active" : ""}`}>{children}</button>
}

function Field({ icon, ...props }: React.InputHTMLAttributes<HTMLInputElement> & { icon?: ReactNode }) {
  return <label className="field">{icon}{<input {...props} />}</label>
}

function Modal({ title, children, onClose, wide = false }: { title: string; children: ReactNode; onClose: () => void; wide?: boolean }) {
  useEffect(() => {
    const close = (event: KeyboardEvent) => event.key === "Escape" && onClose()
    window.addEventListener("keydown", close)
    return () => window.removeEventListener("keydown", close)
  }, [onClose])
  return <div className="modal-backdrop" role="presentation" onMouseDown={onClose}>
    <section className={`modal ${wide ? "modal-wide" : ""}`} role="dialog" aria-modal="true" aria-label={title} onMouseDown={(e) => e.stopPropagation()}>
      <div className="modal-head"><div><span className="eyebrow">DressMe</span><h2>{title}</h2></div><IconButton label="Close dialog" onClick={onClose}><X /></IconButton></div>
      {children}
    </section>
  </div>
}

function Toast({ text }: { text: string }) {
  return <div className="toast" role="status"><Check size={16} />{text}</div>
}

function PageTitle({ eyebrow, title, subtitle, action }: { eyebrow?: string; title: string; subtitle?: string; action?: ReactNode }) {
  return <header className="page-title"><div>{eyebrow && <span className="eyebrow">{eyebrow}</span>}<h1>{title}</h1>{subtitle && <p>{subtitle}</p>}</div>{action}</header>
}

function Shell({ route, navigate, children, openTryOn }: { route: Route; navigate: (r: Route) => void; children: ReactNode; openTryOn: () => void }) {
  const [drawer, setDrawer] = useState(false)
  const [topMenu, setTopMenu] = useState<"notifications" | "profile" | null>(null)
  const go = (r: Route) => { navigate(r); setDrawer(false) }
  return <div className="app-shell">
    <aside className={`sidebar ${drawer ? "open" : ""}`}>
      <div className="brand"><PersonStanding /><div><strong>DressMe</strong><small>Your Style, Smarter</small></div></div>
      <nav aria-label="Primary navigation">
        {nav.map((item) => <button type="button" key={item.id} className={route === item.id ? "nav-active" : ""} onClick={() => go(item.id)}><item.icon /><span>{item.label}</span></button>)}
      </nav>
      <div className="sidebar-bottom">
        <button type="button" onClick={openTryOn}><Camera /><span>Virtual Try-On</span></button>
        <button type="button" className="profile"><span className="avatar">N</span><span><strong>Nour</strong><small>Personal wardrobe</small></span><ChevronRight /></button>
      </div>
    </aside>
    {drawer && <button aria-label="Close menu" className="drawer-scrim" onClick={() => setDrawer(false)} />}
    <div className="main-wrap">
      <header className="topbar">
        <IconButton label="Open navigation" onClick={() => setDrawer(true)}><Menu /></IconButton>
        <Field icon={<Search />} placeholder="Search outfits, items or occasions..." aria-label="Global search" onKeyDown={(e) => { if (e.key === "Enter") navigate("discover") }} />
        <div className="top-actions"><IconButton label="Notifications" active={topMenu === "notifications"} onClick={() => setTopMenu(topMenu === "notifications" ? null : "notifications")}><Bell /></IconButton><button type="button" className="mini-avatar" aria-label="Open profile" onClick={() => setTopMenu(topMenu === "profile" ? null : "profile")}>N</button></div>
        {topMenu && <div className="top-popover">{topMenu === "notifications" ? <><span className="eyebrow">Updates</span><strong>Your Paris packing list is ready.</strong><p>3 of 8 pieces selected.</p><Button variant="soft" onClick={() => { navigate("planner"); setTopMenu(null) }}>Open planner</Button></> : <><span className="eyebrow">Your profile</span><strong>Nour</strong><p>Soft Autumn Â· Casual chic</p><Button variant="soft" onClick={() => { navigate("colors"); setTopMenu(null) }}>View preferences</Button></>}</div>}
      </header>
      <main>{children}</main>
    </div>
  </div>
}

function GarmentCard({ item, favorite, onFavorite, onOpen, onTry }: { item: Garment; favorite: boolean; onFavorite: () => void; onOpen: () => void; onTry: () => void }) {
  return <article className="garment-card">
    <button type="button" className="garment-image" onClick={onOpen}><img src={item.image} alt={item.name} /></button>
    <IconButton label={favorite ? `Remove ${item.name} from favorites` : `Favorite ${item.name}`} active={favorite} onClick={onFavorite}><Heart fill={favorite ? "currentColor" : "none"} /></IconButton>
    <button type="button" className="card-copy" onClick={onOpen}><strong>{item.name}</strong><span>{item.category} Â· {item.color}</span></button>
    <Button variant="soft" onClick={onTry}><Shirt /> Try It On</Button>
  </article>
}

function WardrobePage({ wardrobe, setWardrobe, favorites, setFavorites, saved, navigate, tryOn, notify }: {
  wardrobe: Garment[]; setWardrobe: (x: Garment[]) => void; favorites: string[]; setFavorites: (x: string[]) => void; saved: Look[]; navigate: (r: Route) => void; tryOn: (x: TryOnItem) => void; notify: (x: string) => void
}) {
  const [query, setQuery] = useState("")
  const [category, setCategory] = useState("All")
  const [color, setColor] = useState("All")
  const [season, setSeason] = useState("All")
  const [tab, setTab] = useState("All Items")
  const [adding, setAdding] = useState(false)
  const [detail, setDetail] = useState<Garment | null>(null)
  const [upload, setUpload] = useState<string>("")
  const nameRef = useRef<HTMLInputElement>(null)
  const categories = ["All", "Tops", "Bottoms", "Dresses", "Outerwear", "Shoes", "Accessories"]
  const filtered = wardrobe.filter((item) =>
    item.name.toLowerCase().includes(query.toLowerCase()) &&
    (category === "All" || item.category === category) &&
    (color === "All" || item.color === color) &&
    (season === "All" || item.season === season) &&
    (tab !== "Favorites" || favorites.includes(item.id))
  )
  const saveNew = () => {
    const name = nameRef.current?.value.trim() || "New Wardrobe Find"
    setWardrobe([...wardrobe, { id: `item-${Date.now()}`, name, category: "Tops", color: "Cream", season: "All season", image: upload || photos.cozy }])
    setAdding(false); notify(`${name} added to your wardrobe`)
  }
  return <div className="page">
    <PageTitle title="Your wardrobe, reimagined." subtitle="Rediscover what you already own." action={<Button onClick={() => setAdding(true)}><Plus /> Add Clothes</Button>} />
    <div className="wardrobe-layout">
      <section>
        <div className="tabs">
          {["All Items", "Favorites", "Outfits"].map((x) => <button type="button" className={tab === x ? "active" : ""} onClick={() => setTab(x)} key={x}>{x}<span>{x === "All Items" ? wardrobe.length : x === "Favorites" ? favorites.length : saved.length}</span></button>)}
        </div>
        {tab === "Outfits" ? <div className="saved-grid">{saved.length ? saved.map((look) => <button type="button" key={look.id} className="saved-look" onClick={() => tryOn({ name: look.name, image: look.image })}><img src={look.image} alt="" /><span>{look.name}</span></button>) : <Empty title="No saved outfits yet" copy="Save a look from your stylist or Discover." action={<Button onClick={() => navigate("stylist")}>Meet your stylist</Button>} />}</div> : <>
          <div className="filter-row"><Field icon={<Search />} value={query} onChange={(e) => setQuery(e.target.value)} placeholder="Search by garment name" aria-label="Search wardrobe" /><select value={color} onChange={(e) => setColor(e.target.value)} aria-label="Filter by color"><option>All</option>{[...new Set(wardrobe.map((x) => x.color))].map((x) => <option key={x}>{x}</option>)}</select><select value={season} onChange={(e) => setSeason(e.target.value)} aria-label="Filter by season"><option>All</option><option>All season</option><option>Summer</option><option>Winter</option></select></div>
          <div className="chips">{categories.map((x) => <button type="button" key={x} onClick={() => setCategory(x)} className={category === x ? "active" : ""}>{x}</button>)}</div>
          {filtered.length ? <div className="garment-grid">{filtered.map((item) => <GarmentCard key={item.id} item={item} favorite={favorites.includes(item.id)} onFavorite={() => setFavorites(favorites.includes(item.id) ? favorites.filter((x) => x !== item.id) : [...favorites, item.id])} onOpen={() => setDetail(item)} onTry={() => tryOn({ name: item.name, image: item.image, details: `${item.color} Â· ${item.category}` })} />)}</div> : <Empty title="Nothing here yet" copy="Try another filter or add something new." action={<Button onClick={() => { setQuery(""); setCategory("All"); setColor("All"); setSeason("All") }}>Clear filters</Button>} />}</>}
      </section>
      <aside className="insights">
        <div className="panel"><span className="eyebrow">Closet insights</span><h3>{wardrobe.length} pieces, endless possibilities</h3><div className="insight-number">{wardrobe.length}<small>curated pieces</small></div><div className="breakdown">{categories.slice(1).map((x) => <div key={x}><span>{x}</span><b>{wardrobe.filter((i) => i.category === x).length}</b></div>)}</div></div>
        <div className="panel underused"><span className="eyebrow">Give this another moment</span><img src={photos.cozy} alt="Cream knit cardigan" /><h3>Cream Knit Cardigan</h3><p>Last worn 3 months ago. Pair it with denim and your white shirt.</p><Button className="full" onClick={() => navigate("stylist")}><Sparkles /> Create an Outfit</Button></div>
      </aside>
    </div>
    {adding && <Modal title="Add something you love" onClose={() => setAdding(false)}><div className="upload-preview">{upload ? <img src={upload} alt="Uploaded garment preview" /> : <ImagePlus />}</div><label className="upload-btn"><Upload /> Upload garment photo<input type="file" accept="image/*" onChange={(e) => filePreview(e, setUpload)} /></label><label className="form-label">Garment name<input ref={nameRef} defaultValue="Cream Ribbed Top" /></label><div className="form-grid"><label className="form-label">Category<select defaultValue="Tops"><option>Tops</option><option>Bottoms</option><option>Dresses</option><option>Outerwear</option><option>Shoes</option></select></label><label className="form-label">Color<select defaultValue="Cream"><option>Cream</option><option>Rose</option><option>Black</option><option>Blue</option></select></label></div><Button className="full" onClick={saveNew}>Add to My Wardrobe</Button></Modal>}
    {detail && <Modal title={detail.name} onClose={() => setDetail(null)}><img className="detail-image" src={detail.image} alt={detail.name} /><div className="detail-meta"><span>{detail.category}</span><span>{detail.color}</span><span>{detail.season}</span></div><p>A versatile piece selected to complement your warm, polished wardrobe.</p><div className="modal-actions"><Button onClick={() => tryOn({ name: detail.name, image: detail.image })}>Try It On</Button><Button variant="outline" onClick={() => { setWardrobe(wardrobe.filter((x) => x.id !== detail.id)); setDetail(null); notify("Item removed") }}><Trash2 /> Remove</Button></div></Modal>}
  </div>
}

function Empty({ title, copy, action }: { title: string; copy: string; action?: ReactNode }) {
  return <div className="empty"><Shirt /><h3>{title}</h3><p>{copy}</p>{action}</div>
}

function StylistPage({
  saved,
  setSaved,
  savedFavorites,
  onToggleFavorite,
  tryOn,
  notify,
}: {
  saved: Look[]
  setSaved: (x: Look[]) => void
  savedFavorites?: FavoriteOutfitBO2[]
  onToggleFavorite?: (outfit: OutfitItemBO2) => Promise<void> | void
  tryOn: (x: TryOnItem) => void
  notify: (x: string) => void
}) {
  const {
    sessionId,
    messages,
    currentOccasion,
    selectedTab,
    isStylistPicks,
    displayedOccasion,
    catalogMode,
    outfits,
    activeOutfit,
    activeOutfitIndex,
    profile,
    loadingChat,
    loadingOutfits,
    error,
    selectTab,
    selectOccasion,
    selectCatalogMode,
    setActiveOutfitIndex,
    sendMessage,
    startNewSession,
    refreshOccasion,
    saveProfile,
    savingProfile,
    profileSaveError,
  } = useStylist_bo2()

  const handleToggleSave = (look: Look) => {
    const exists = saved.some((x) => x.id === look.id)
    if (exists) {
      setSaved(saved.filter((x) => x.id !== look.id))
      notify("Outfit removed from saved looks")
    } else {
      setSaved([...saved, look])
      notify("Outfit saved to your collection")
    }
  }

  return (
    <div className="page">
      <PageTitle
        eyebrow="Personal AI Stylist"
        title="Your style. A little smarter."
        subtitle="Personalized outfits for EVERY occasion, curated from your wardrobe and style profile."
      />

      {/* Controls Header: Occasion Filter & Catalog Mode Selector */}
      <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center", flexWrap: "wrap", gap: "12px", marginBottom: "16px" }}>
        <div className="occasion-row" style={{ margin: 0, display: "flex", gap: "8px", flexWrap: "wrap", alignItems: "center" }}>
          {(["Casual", "Work", "University", "Evening"] as const).map((occ) => (
            <button
              type="button"
              className={selectedTab === occ ? "active" : ""}
              onClick={() => selectTab(occ)}
              key={occ}
            >
              {occ}
            </button>
          ))}
          <button
            type="button"
            className={selectedTab === "AI Stylist Picks" ? "active" : ""}
            onClick={() => selectTab("AI Stylist Picks")}
            style={{
              display: "inline-flex",
              alignItems: "center",
              gap: "6px",
              padding: "7px 14px",
              borderRadius: "20px",
              fontSize: "0.8rem",
              fontWeight: 600,
              cursor: "pointer",
              transition: "all 0.15s ease",
              border: selectedTab === "AI Stylist Picks" ? "1px solid var(--burgundy)" : "1px solid var(--border)",
              background: selectedTab === "AI Stylist Picks" ? "var(--burgundy)" : "#ffffff",
              color: selectedTab === "AI Stylist Picks" ? "#ffffff" : "var(--burgundy)",
              boxShadow: selectedTab === "AI Stylist Picks" ? "0 2px 8px rgba(65, 26, 43, 0.18)" : "none",
            }}
          >
            <Sparkles size={13} fill={selectedTab === "AI Stylist Picks" ? "#ffffff" : "none"} />
            AI Stylist Picks
          </button>
        </div>

        {/* Catalog Mode Selector / Indicator */}
        {selectedTab === "AI Stylist Picks" ? (
          <div
            style={{
              display: "inline-flex",
              alignItems: "center",
              gap: "8px",
            }}
          >
            <span style={{ fontSize: "0.75rem", fontWeight: 600, color: "var(--taupe)" }}>
              Catalog:
            </span>
            <span
              style={{
                background: "var(--burgundy)",
                color: "#ffffff",
                fontSize: "0.75rem",
                fontWeight: 600,
                padding: "5px 14px",
                borderRadius: "16px",
                letterSpacing: "0.02em",
              }}
            >
              Pilot V3 (1,000)
            </span>
          </div>
        ) : (
          <div
            className="catalog-mode-selector"
            style={{
              display: "inline-flex",
              alignItems: "center",
              gap: "4px",
              background: "var(--surface)",
              padding: "4px 6px",
              borderRadius: "24px",
              border: "1px solid var(--border)",
              boxShadow: "0 2px 8px rgba(65, 26, 43, 0.04)",
            }}
          >
            <span style={{ fontSize: "0.75rem", fontWeight: 600, color: "var(--taupe)", paddingLeft: "6px", paddingRight: "4px" }}>
              Catalog:
            </span>
            {([
              { id: "production", label: "Production (919)" },
              { id: "pilot_v2", label: "Pilot V2 (96)" },
              { id: "pilot_v3", label: "Pilot V3 (1000)" },
              { id: "hybrid", label: "Hybrid" },
            ] as const).map((mode) => (
              <button
                key={mode.id}
                type="button"
                onClick={() => selectCatalogMode(mode.id)}
                style={{
                  border: "none",
                  background: catalogMode === mode.id ? "var(--burgundy)" : "transparent",
                  color: catalogMode === mode.id ? "#ffffff" : "var(--wine)",
                  fontSize: "0.75rem",
                  fontWeight: catalogMode === mode.id ? 600 : 500,
                  padding: "4px 10px",
                  borderRadius: "16px",
                  cursor: "pointer",
                  transition: "all 0.15s ease",
                }}
              >
                {mode.label}
              </button>
            ))}
          </div>
        )}
      </div>

      {/* Stylist Grid: Featured Outfit Card (left) & Stylist Chat (right) */}
      <div className="stylist-layout">
        <OutfitCard_bo2
          outfits={outfits}
          activeOutfit={activeOutfit}
          activeOutfitIndex={activeOutfitIndex}
          onSelectOutfitIndex={setActiveOutfitIndex}
          occasion={displayedOccasion}
          loading={loadingOutfits}
          saved={saved}
          savedFavorites={savedFavorites}
          onToggleSave={handleToggleSave}
          onToggleFavorite={onToggleFavorite}
          onTryOn={tryOn}
          onRefresh={refreshOccasion}
          isStylistPicks={isStylistPicks}
          onShare={() => notify("Outfit link copied to clipboard")}
        />

        <StylistChat_bo2
          messages={messages}
          loading={loadingChat}
          error={error}
          sessionId={sessionId}
          onSendMessage={sendMessage}
          onNewSession={startNewSession}
        />
      </div>

      {/* Style DNA & Preferences Section */}
      <StyleDna_bo2 profile={profile} notify={notify} saveProfile={saveProfile} savingProfile={savingProfile ?? false} profileSaveError={profileSaveError ?? null} />
    </div>
  )
}


function filePreview(event: React.ChangeEvent<HTMLInputElement>, setter: (x: string) => void) {
  const file = event.target.files?.[0]
  if (!file) return
  const reader = new FileReader()
  reader.onload = () => setter(String(reader.result))
  reader.readAsDataURL(file)
}

function ColorsPage({ favorites, setFavorites, tryOn, notify }: { favorites: string[]; setFavorites: (x: string[]) => void; tryOn: (x: TryOnItem) => void; notify: (x: string) => void }) {
  const [portrait, setPortrait] = useState("")
  const [analyzed, setAnalyzed] = useState(false)
  const [selected, setSelected] = useState("Cream")
  const recs = [{ id: "color-1", title: "Everyday Warmth", item: "Camel knit sweater", image: photos.neutral }, { id: "color-2", title: "Effortless Balance", item: "Olive wrap blouse", image: photos.blazerModel }, { id: "color-3", title: "Soft Statement", item: "Terracotta slip dress", image: photos.pink }]
  return <div className="page">
    <PageTitle eyebrow="My Colors" title="Find the colors that feel like you." subtitle="A playful way to explore shades that complement your style." action={<Button variant="soft" onClick={() => notify("Preferences are ready to adjust")}><WandSparkles /> Adjust Preferences</Button>} />
    <div className="color-layout">
      <section className="portrait-card panel"><img src={portrait || photos.neutral} alt={portrait ? "Your uploaded portrait" : "Sample portrait"} /><label className="upload-btn"><Upload /> Upload Your Photo<input type="file" accept="image/*" onChange={(e) => filePreview(e, setPortrait)} /></label><p>Use a photo in natural light.</p><Button variant="outline" className="full" onClick={() => { setAnalyzed(true); notify("Sample analysis ready") }}>Preview Sample Analysis</Button></section>
      <section className="palette-card panel"><div className="palette-hero"><div><span className="eyebrow">{analyzed ? "Sample result" : "Preview palette"}</span><h2>Soft Autumn</h2><p>Soft, warm tones to explore.</p></div><div className="fabric-shapes"><i /><i /><i /></div></div><div className="swatch-groups">{["neutral", "signature"].map((group) => <div key={group}><h3>{group === "neutral" ? "Your best neutrals" : "Your signature colors"}</h3><div className="swatches">{palette.filter((x) => x.group === group).map((x) => <button type="button" key={x.name} className={selected === x.name ? "active" : ""} onClick={() => setSelected(x.name)}><i style={{ background: x.hex }} /><span>{x.name}</span></button>)}</div></div>)}</div><div className="palette-footer"><span>Exploring <b>{selected}</b></span><Button onClick={() => notify("Soft Autumn palette saved")}>Save Palette</Button></div></section>
    </div>
    <section><div className="section-head"><div><span className="eyebrow">Styled in {selected}</span><h2>Bring your palette to life</h2></div></div><div className="recommendation-grid">{recs.map((rec) => <article className="recommend-card" key={rec.id}><img src={rec.image} alt={rec.title} /><div><span className="eyebrow">Soft Autumn edit</span><h3>{rec.title}</h3><p>{rec.item}</p><div className="mini-swatches">{palette.slice(0, 4).map((x) => <i key={x.name} style={{ background: x.hex }} />)}</div><div className="card-actions"><Button onClick={() => tryOn({ name: rec.title, image: rec.image, details: rec.item })}>Try It On</Button><IconButton label={`Favorite ${rec.title}`} active={favorites.includes(rec.id)} onClick={() => setFavorites(favorites.includes(rec.id) ? favorites.filter((x) => x !== rec.id) : [...favorites, rec.id])}><Heart fill={favorites.includes(rec.id) ? "currentColor" : "none"} /></IconButton></div></div></article>)}</div></section>
  </div>
}

function ShoppingPage({ wishlist, setWishlist, tryOn, notify }: { wishlist: string[]; setWishlist: (x: string[]) => void; tryOn: (x: TryOnItem) => void; notify: (x: string) => void }) {
  const [productIndex, setProductIndex] = useState(0)
  const [budget, setBudget] = useState(180)
  const [link, setLink] = useState("")
  const [upload, setUpload] = useState("")
  const [loading, setLoading] = useState(false)
  const product = sampleProducts[productIndex]
  const evaluate = () => { setLoading(true); setTimeout(() => { setLoading(false); notify(link ? "Sample evaluation shown â€” links aren't fetched in this prototype" : "Sample product evaluation ready") }, 650) }
  return <div className="page">
    <PageTitle eyebrow="Smart Shopping" title="Buy less. Choose better." subtitle="A considered second opinion before you buy." />
    <div className="shopping-search"><Field icon={<Search />} value={link} onChange={(e) => setLink(e.target.value)} placeholder="Paste a product link" aria-label="Product link" /><label className="icon-upload" title="Upload a product photo"><ImagePlus /><input type="file" accept="image/*" onChange={(e) => filePreview(e, setUpload)} /></label><Button onClick={evaluate}>{loading ? "Checking..." : "Check This Item"} <ChevronRight /></Button></div>
    <div className="sample-switch"><span>Try a demo product</span>{sampleProducts.map((x, i) => <button type="button" className={i === productIndex ? "active" : ""} onClick={() => setProductIndex(i)} key={x.id}>{x.name}</button>)}</div>
    <div className="shopping-layout">
      <section className="product-showcase"><div className="product-photo"><img src={upload || product.image} alt={product.name} /><span>{upload ? "Uploaded preview" : "Demo product"}</span></div><div className="product-copy"><span className="eyebrow">The considered edit</span><h2>{product.name}</h2><p>{product.color}</p><strong>{product.price} TND</strong><div className="product-points"><span>Tailored silhouette</span><span>All-season styling</span><span>Versatile with neutrals</span></div></div></section>
      <aside className="evaluation panel"><div className="score">{product.match}%</div><h2>{product.match > 85 ? "A thoughtful addition" : "Worth considering"}</h2><p>This piece fits beautifully with your personal palette and wardrobe.</p><ul><li><Check /> Works with {product.works} pieces</li><li><Check /> {product.price <= budget ? `Within your ${budget} TND budget` : `${product.price - budget} TND over your budget`}</li><li><Check /> {product.duplicate ? "One similar accessory found" : "No close duplicate found"}</li></ul><Button className="full" onClick={() => tryOn({ name: product.name, image: upload || product.image, details: `${product.color} Â· ${product.price} TND` })}>Try It On</Button><Button variant="outline" className="full" onClick={() => { setWishlist(wishlist.includes(product.id) ? wishlist.filter((x) => x !== product.id) : [...wishlist, product.id]); notify(wishlist.includes(product.id) ? "Removed from wishlist" : "Saved to wishlist") }}><Heart fill={wishlist.includes(product.id) ? "currentColor" : "none"} />{wishlist.includes(product.id) ? "Saved to Wishlist" : "Save to Wishlist"}</Button></aside>
    </div>
    <div className="shopping-bottom"><section className="panel compatible"><div className="section-head"><div><span className="eyebrow">Styles this piece pairs with</span><h2>Already in your wardrobe</h2></div></div><div>{initialWardrobe.slice(1, 5).map((x) => <article key={x.id}><img src={x.image} alt={x.name} /><span>{x.name}</span><small>In your wardrobe</small></article>)}</div></section><aside className="panel budget"><div className="section-head"><h3>Monthly budget</h3><b>{product.price} / {budget} TND</b></div><input type="range" min="100" max="400" value={budget} onChange={(e) => setBudget(Number(e.target.value))} aria-label="Monthly budget" /><p>{product.price <= budget ? `You will have ${budget - product.price} TND left this month.` : `This is ${product.price - budget} TND above your current budget.`}</p><label>Set budget <input type="number" min="1" value={budget} onChange={(e) => setBudget(Number(e.target.value))} /> TND</label>{product.duplicate && <div className="duplicate"><strong>Similar item you own</strong><span>Taupe Handbag Â· similar structure, different color</span></div>}</aside></div>
  </div>
}

function DiscoverPage({ saved, setSaved, tryOn, notify }: { saved: Look[]; setSaved: (x: Look[]) => void; tryOn: (x: TryOnItem) => void; notify: (x: string) => void }) {
  const [selected, setSelected] = useState(looks[0])
  const [mode, setMode] = useState<"My Wardrobe" | "Explore Catalog">("My Wardrobe")
  const [query, setQuery] = useState("")
  const [upload, setUpload] = useState("")
  const [loading, setLoading] = useState(false)
  const results = looks.filter((x) => `${x.name} ${x.subtitle}`.toLowerCase().includes(query.toLowerCase()))
  const search = () => { setLoading(true); setTimeout(() => { setLoading(false); if (results[0]) setSelected(results[0]); notify("Sample recreation result updated") }, 550) }
  const owned = mode === "My Wardrobe" ? 4 : 1
  const isSaved = saved.some((x) => x.id === selected.id)
  return <div className="page">
    <PageTitle eyebrow="Visual discovery" title="See it. Love it. Make it yours." subtitle="Start with a feeling, an image, or a look you already love." />
    <div className="discover-search"><Field icon={<Search />} value={query} onChange={(e) => setQuery(e.target.value)} placeholder="Describe a look or upload an image" aria-label="Describe a look" /><label className="icon-upload"><Camera /><input type="file" accept="image/*" onChange={(e) => filePreview(e, setUpload)} /></label><Button onClick={search}>{loading ? "Finding..." : "Search"}</Button></div>
    <div className="discover-layout">
      <div className="inspiration"><img src={upload || selected.image} alt="Selected fashion inspiration" /><span><ImagePlus /> {upload ? "Your uploaded inspiration" : selected.name}</span></div>
      <section className="recreate panel"><div className="section-head"><div><span className="eyebrow">Sample recreation result</span><h2>Recreate this look</h2><p><b>{owned} of 5</b> pieces found Â· 86% visual similarity</p></div><div className="segmented">{(["My Wardrobe", "Explore Catalog"] as const).map((x) => <button type="button" className={mode === x ? "active" : ""} onClick={() => setMode(x)} key={x}>{x}</button>)}</div></div>
        <div className="look-pieces">{selected.items.map((id, i) => { const item = initialWardrobe.find((x) => x.id === id) || initialWardrobe[i]; const has = i < owned; return <article key={`${id}-${i}`}><div><img src={item.image} alt={item.name} /><span className={has ? "owned" : "missing"}>{has ? <Check /> : <Plus />}</span></div><strong>{item.name}</strong><small>{has ? "In your wardrobe" : mode === "My Wardrobe" ? "Missing piece" : "From catalog"}</small>{!has && <button type="button" onClick={() => notify(`Similar ${item.category.toLowerCase()} found`)}>Find Similar</button>}</article> })}</div>
        <div className="two-actions"><Button onClick={() => tryOn({ name: selected.name, image: upload || selected.image, details: selected.subtitle })}>Try This Look</Button><Button variant="outline" onClick={() => { setSaved(isSaved ? saved.filter((x) => x.id !== selected.id) : [...saved, selected]); notify(isSaved ? "Outfit removed" : "Outfit saved") }}><Heart fill={isSaved ? "currentColor" : "none"} />{isSaved ? "Saved" : "Save Outfit"}</Button></div>
      </section>
    </div>
    <section><div className="section-head"><div><span className="eyebrow">Curated for Nour</span><h2>More looks to inspire you</h2></div></div><div className="editorial-grid">{(query ? results : looks).map((look) => <button type="button" key={look.id} className={selected.id === look.id ? "active" : ""} onClick={() => setSelected(look)}><img src={look.image} alt="" /><span><strong>{look.name}</strong><small>{look.subtitle}</small></span><ChevronRight /></button>)}</div></section>
  </div>
}

function PlannerPage({ events, setEvents, saved, tryOn, notify }: { events: EventItem[]; setEvents: (x: EventItem[]) => void; saved: Look[]; tryOn: (x: TryOnItem) => void; notify: (x: string) => void }) {
  const [week, setWeek] = useState(0)
  const [editing, setEditing] = useState<EventItem | null>(null)
  const [packing, setPacking] = useState(false)
  const [packed, setPacked] = useLocal<string[]>("dressme-packing", ["blazer", "shirt", "jeans"])
  const dateRange = week === 0 ? "October 14 â€” 18" : week > 0 ? `October ${14 + week * 7} â€” ${18 + week * 7}` : `October ${14 + week * 7} â€” ${18 + week * 7}`
  const remove = (id: string) => { setEvents(events.filter((x) => x.id !== id)); notify("Event removed") }
  return <div className="page">
    <PageTitle eyebrow="Your week" title="Good outfits. Great plans." subtitle={`${dateRange} Â· Weather shown is demo data`} action={<Button onClick={() => setEditing({ id: "", date: "19", day: "Sat", occasion: "Lunch", outfit: saved[0]?.name || "Soft Neutral Layers", temp: 20 })}><Plus /> Add Event</Button>} />
    <div className="week-nav"><IconButton label="Previous week" onClick={() => setWeek(week - 1)}><ChevronLeft /></IconButton><button type="button" onClick={() => setWeek(0)}>This week</button><IconButton label="Next week" onClick={() => setWeek(week + 1)}><ChevronRight /></IconButton><select aria-label="Occasion preference" onChange={() => notify("Occasion preference updated")}><option>All occasions</option><option>Work</option><option>University</option><option>Social</option></select></div>
    <section className="calendar-grid">{events.map((event, i) => { const garment = initialWardrobe[i % initialWardrobe.length]; return <article className={i === 1 ? "featured" : ""} key={event.id}><div className="day"><span><b>{event.day}</b> {Number(event.date) + week * 7}</span><span>{i % 2 ? <CloudSun /> : <Sun />} {event.temp}Â°</span></div><h3>{event.occasion}</h3><img src={garment.image} alt={event.outfit} /><strong>{event.outfit}</strong><div className="event-actions"><Button variant="outline" onClick={() => tryOn({ name: event.outfit, image: garment.image, details: `${event.day} Â· ${event.occasion}` })}>Try It On</Button><IconButton label={`Edit ${event.occasion}`} onClick={() => setEditing(event)}><ChevronRight /></IconButton></div></article> })}</section>
    <div className="planner-bottom">
      <section className="escape panel"><img src={photos.paris} alt="Paris and the Eiffel Tower" /><div><span className="eyebrow">Your next escape</span><h2>Paris Â· 5 days</h2><p>8 pieces. 12 outfits. One beautifully light suitcase.</p><div className="packing-thumbs">{initialWardrobe.slice(0, 3).map((x) => <img key={x.id} src={x.image} alt={x.name} />)}</div><Button className="full" onClick={() => setPacking(true)}>Build Packing List <ChevronRight /></Button></div></section>
      <section className="upcoming panel"><div className="section-head"><h2>Upcoming occasions</h2></div>{[["Wedding", "Saturday, October 25"], ["Weekend getaway", "October 31 â€” November 2"]].map(([name, date], i) => <article key={name}><img src={[photos.pink, photos.trench][i]} alt="" /><span><strong>{name}</strong><small>{date}</small></span><Button variant="ghost" onClick={() => setEditing({ id: "", date: "25", day: "Sat", occasion: name, outfit: "Unassigned", temp: 19 })}>Plan a Look</Button></article>)}</section>
    </div>
    {editing && <Modal title={editing.id ? "Edit your plan" : "Add an event"} onClose={() => setEditing(null)}><form onSubmit={(e) => { e.preventDefault(); const form = new FormData(e.currentTarget); const next = { ...editing, occasion: String(form.get("occasion")), outfit: String(form.get("outfit")) }; setEvents(editing.id ? events.map((x) => x.id === editing.id ? next : x) : [...events, { ...next, id: `event-${Date.now()}` }]); setEditing(null); notify(editing.id ? "Event updated" : "Event added") }}><label className="form-label">Occasion<input name="occasion" defaultValue={editing.occasion} /></label><label className="form-label">Assigned outfit<select name="outfit" defaultValue={editing.outfit}><option>{editing.outfit}</option>{saved.map((x) => <option key={x.id}>{x.name}</option>)}<option>Soft Neutral Layers</option><option>Rose Midi Dress</option></select></label><div className="modal-actions"><Button type="submit">Save Plan</Button>{editing.id && <Button variant="outline" onClick={() => { remove(editing.id); setEditing(null) }}><Trash2 /> Remove</Button>}</div></form></Modal>}
    {packing && <Modal title="Paris packing list" onClose={() => setPacking(false)}><p>Select the pieces you want to take. Your progress is saved.</p><div className="packing-list">{initialWardrobe.map((item) => <label key={item.id}><input type="checkbox" checked={packed.includes(item.id)} onChange={() => setPacked(packed.includes(item.id) ? packed.filter((x) => x !== item.id) : [...packed, item.id])} /><img src={item.image} alt="" /><span><strong>{item.name}</strong><small>{item.category}</small></span></label>)}</div><Button className="full" onClick={() => { setPacking(false); notify(`${packed.length} pieces packed for Paris`) }}>Save Packing List</Button></Modal>}
  </div>
}



export default function App() {
  const fromPath = () => {
    const value = location.pathname.replace("/", "") as Route
    return nav.some((x) => x.id === value) ? value : "wardrobe"
  }
  const [route, setRoute] = useState<Route>(fromPath)
  const [wardrobe, setWardrobe] = useLocal<Garment[]>("dressme-wardrobe", initialWardrobe)
  const [favorites, setFavorites] = useLocal<string[]>("dressme-favorites", ["shirt", "cardigan", "bag"])
  const [saved, setSaved] = useLocal<Look[]>("dressme-outfits", [])
  const [wishlist, setWishlist] = useLocal<string[]>("dressme-wishlist", [])
  const [events, setEvents] = useLocal<EventItem[]>("dressme-events", initialEvents)
  const [tryOn, setTryOn] = useState<TryOnItem | null>(null)
  const [toast, setToast] = useState("")

  // Phase 8: Backend JSON-persisted favorites
  const [savedFavorites, setSavedFavorites] = useState<FavoriteOutfitBO2[]>([])
  const [loadingFavorites, setLoadingFavorites] = useState<boolean>(true)
  const [favoritesError, setFavoritesError] = useState<string | null>(null)

  const notify = (text: string) => { setToast(text); setTimeout(() => setToast(""), 2200) }
  const navigate = (next: Route) => { history.pushState({}, "", `/${next}`); setRoute(next); window.scrollTo({ top: 0, behavior: "smooth" }) }

  const loadFavorites = async () => {
    try {
      setLoadingFavorites(true)
      setFavoritesError(null)
      const res = await getFavorites_bo2()
      setSavedFavorites(res.favorites || [])
    } catch (err: any) {
      console.warn("Failed to load favorites from backend:", err)
      setFavoritesError("Unable to connect to favorites storage.")
    } finally {
      setLoadingFavorites(false)
    }
  }

  useEffect(() => {
    loadFavorites()
  }, [])

  const handleToggleFavoriteOutfit = async (outfit: OutfitItemBO2) => {
    const isAlreadySaved = savedFavorites.some(
      (f) => f.outfit_id === outfit.outfit_id || f.id === outfit.outfit_id
    )

    if (isAlreadySaved) {
      try {
        await deleteFavorite_bo2(outfit.outfit_id)
        setSavedFavorites((prev) =>
          prev.filter((f) => f.outfit_id !== outfit.outfit_id && f.id !== outfit.outfit_id)
        )
        setSaved((prev) => prev.filter((x) => x.id !== outfit.outfit_id))
        notify("Outfit removed from My Saved Looks")
      } catch (err) {
        console.error("Failed to remove favorite:", err)
        notify("Failed to remove outfit from favorites")
      }
    } else {
      try {
        const created = await saveFavorite_bo2(outfit)
        setSavedFavorites((prev) => [created, ...prev])
        const heroImg =
          outfit.garments?.find((g) => g.image_url)?.image_url || photos.discover
        const lookObj: Look = {
          id: outfit.outfit_id,
          name: outfit.title,
          subtitle: `${outfit.occasion} Look (${outfit.style_match_percent}% match)`,
          image: heroImg,
          items: outfit.garments.map((g) => g.name),
        }
        setSaved((prev) => (prev.some((x) => x.id === lookObj.id) ? prev : [lookObj, ...prev]))
        notify("Outfit saved to My Saved Looks")
      } catch (err) {
        console.error("Failed to save favorite:", err)
        notify("Failed to save outfit to favorites")
      }
    }
  }

  const handleRemoveFavoriteById = async (favId: string) => {
    try {
      await deleteFavorite_bo2(favId)
      setSavedFavorites((prev) =>
        prev.filter((f) => f.id !== favId && f.outfit_id !== favId)
      )
      setSaved((prev) => prev.filter((x) => x.id !== favId))
      notify("Outfit removed from My Saved Looks")
    } catch (err) {
      console.error("Failed to remove favorite:", err)
      notify("Failed to remove outfit from favorites")
    }
  }

  useEffect(() => { const pop = () => setRoute(fromPath()); window.addEventListener("popstate", pop); if (location.pathname === "/") history.replaceState({}, "", "/wardrobe"); return () => window.removeEventListener("popstate", pop) }, [])
  const props = { saved, setSaved, tryOn: setTryOn, notify }

  return <Shell route={route} navigate={navigate} openTryOn={() => setTryOn({ name: "Your chosen look", image: photos.flatlay })}>
    {route === "wardrobe" && <WardrobePage wardrobe={wardrobe} setWardrobe={setWardrobe} favorites={favorites} setFavorites={setFavorites} saved={saved} navigate={navigate} tryOn={setTryOn} notify={notify} />}
    {route === "stylist" && (
      <StylistPage
        {...props}
        savedFavorites={savedFavorites}
        onToggleFavorite={handleToggleFavoriteOutfit}
      />
    )}
    {route === "colors" && <ColorsPage favorites={favorites} setFavorites={setFavorites} tryOn={setTryOn} notify={notify} />}
    {route === "saved" && (
      <SavedLooksPage_bo2
        favorites={savedFavorites}
        loading={loadingFavorites}
        error={favoritesError}
        onRemoveFavorite={handleRemoveFavoriteById}
        onTryOn={setTryOn}
        onNavigate={navigate}
        onRefresh={loadFavorites}
      />
    )}
    {route === "shopping" && <ShoppingPage wishlist={wishlist} setWishlist={setWishlist} tryOn={setTryOn} notify={notify} />}
    {route === "discover" && <DiscoverPage {...props} />}
    {route === "planner" && <PlannerPage events={events} setEvents={setEvents} saved={saved} tryOn={setTryOn} notify={notify} />}
    {tryOn && <TryOnModal_bo2 item={tryOn} onClose={() => setTryOn(null)} onSave={() => setSaved(saved.some((x) => x.name === tryOn.name) ? saved : [...saved, { id: `try-${Date.now()}`, name: tryOn.name, subtitle: "Saved from try-on", image: tryOn.image, items: [] }])} notify={notify} />}
    {toast && <Toast text={toast} />}
  </Shell>
}
