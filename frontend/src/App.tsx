import { lazy, Suspense, useEffect, useMemo, useState, type ReactNode } from "react"

import {
  Bell,
  CalendarDays,
  Camera,
  Check,
  ChevronLeft,
  ChevronRight,
  CircleUserRound,
  CloudSun,
  Compass,
  Heart,
  ImagePlus,
  Menu,
  MessageCircle,
  PersonStanding,
  Palette,
  Plus,
  Search,
  Send,
  Shirt,
  ShoppingBag,
  Sparkles,
  Sun,
  Trash2,
  Upload,
  WandSparkles,
  X,
} from "lucide-react"

import {
  initialWardrobe,
  looks,
  palette,
  photos,
  sampleProducts,
  stylistLooks,
  type Garment,
  type Look,
} from "./data"

import BO4FarahShoppingPage from "./pages/bo4_farah_ShoppingPage"
import BO6PlannerPage from "./PlannerPage"
import BO3ColorsPage from "./pages/ColorsPage"
import BO5DiscoveryPage from "./DiscoveryPage"
import type { BO5Look } from "./OutfitBoard"
import BO1AyaWardrobePage from "./pages/bo1_aya_WardrobePage"
import BO2Feature from "./BO2Feature"
const BO1AyaClosetPage = lazy(() => import("./pages/bo1_aya_My3DClosetPage"))

type Route = "wardrobe" | "stylist" | "colors" | "saved" | "shopping" | "discover" | "planner" | "my-3d-closet"

type EventItem = {
  id: string
  date: string
  day: string
  occasion: string
  outfit: string
  temp: number
}

type TryOnItem = {
  name: string;
  image: string;
  details?: string;
};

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
  {
    id: "e1",
    date: "14",
    day: "Mon",
    occasion: "Work",
    outfit: "Beige Tailored Blazer",
    temp: 18,
  },

  {
    id: "e2",
    date: "15",
    day: "Tue",
    occasion: "University",
    outfit: "Cream Knit Cardigan",
    temp: 20,
  },

  {
    id: "e3",
    date: "16",
    day: "Wed",
    occasion: "Coffee",
    outfit: "Soft Neutral Layers",
    temp: 19,
  },

  {
    id: "e4",
    date: "17",
    day: "Thu",
    occasion: "Presentation",
    outfit: "Black Tailored Suit",
    temp: 17,
  },

  {
    id: "e5",
    date: "18",
    day: "Fri",
    occasion: "Dinner",
    outfit: "Rose Midi Dress",
    temp: 21,
  },
]

function useLocal<T>(key: string, fallback: T) {
  const [value, setValue] = useState<T>(() => {
    try {
      const saved = localStorage.getItem(key)
      return saved ? JSON.parse(saved) : fallback
    } catch {
      return fallback
    }
  })

  useEffect(() => {
    localStorage.setItem(key, JSON.stringify(value))
  }, [key, value])

  return [value, setValue] as const
}

function Button({
  children,
  onClick,
  variant = "primary",
  className = "",
  type = "button",
  disabled = false,
}: {
  children: ReactNode
  onClick?: () => void
  variant?: "primary" | "soft" | "outline" | "ghost"
  className?: string
  type?: "button" | "submit"
  disabled?: boolean
}) {
  return (
    <button
      type={type}
      disabled={disabled}
      onClick={onClick}
      className={`btn btn-${variant} ${className}`}
    >
      {children}
    </button>
  )
}

function IconButton({
  label,
  children,
  onClick,
  active = false,
}: {
  label: string
  children: ReactNode
  onClick?: () => void
  active?: boolean
}) {
  return (
    <button
      type="button"
      aria-label={label}
      title={label}
      onClick={onClick}
      className={`icon-button ${active ? "active" : ""}`}
    >
      {children}
    </button>
  )
}

function Field({
  icon,
  ...props
}: React.InputHTMLAttributes<HTMLInputElement> & { icon?: ReactNode }) {
  return (
    <label className="field">
      {icon}
      {<input {...props} />}
    </label>
  )
}

function Modal({
  title,
  children,
  onClose,
  wide = false,
}: {
  title: string
  children: ReactNode
  onClose: () => void
  wide?: boolean
}) {
  useEffect(() => {
    const close = (event: KeyboardEvent) => event.key === "Escape" && onClose()

    window.addEventListener("keydown", close)

    return () => window.removeEventListener("keydown", close)
  }, [onClose])

  return (
    <div className="modal-backdrop" role="presentation" onMouseDown={onClose}>
      <section
        className={`modal ${wide ? "modal-wide" : ""}`}
        role="dialog"
        aria-modal="true"
        aria-label={title}
        onMouseDown={(e) => e.stopPropagation()}
      >
        <div className="modal-head">
          <div>
            <span className="eyebrow">DressMe</span>
            <h2>{title}</h2>
          </div>
          <IconButton label="Close dialog" onClick={onClose}>
            <X />
          </IconButton>
        </div>
        {children}
      </section>
    </div>
  )
}

function Toast({ text }: { text: string }) {
  return (
    <div className="toast" role="status">
      <Check size={16} />
      {text}
    </div>
  )
}

function PageTitle({
  eyebrow,
  title,
  subtitle,
  action,
}: {
  eyebrow?: string
  title: string
  subtitle?: string
  action?: ReactNode
}) {
  return (
    <header className="page-title">
      <div>
        {eyebrow && <span className="eyebrow">{eyebrow}</span>}
        <h1>{title}</h1>
        {subtitle && <p>{subtitle}</p>}
      </div>
      {action}
    </header>
  )
}

function Shell({
  route,
  navigate,
  children,
  openTryOn,
}: {
  route: Route
  navigate: (r: Route) => void
  children: ReactNode
  openTryOn: () => void
}) {
  const [drawer, setDrawer] = useState(false)

  const [topMenu, setTopMenu] = useState<"notifications" | "profile" | null>(
    null,
  )

  const go = (r: Route) => {
    navigate(r)
    setDrawer(false)
  }

  return (
    <div className="app-shell">
      <aside className={`sidebar ${drawer ? "open" : ""}`}>
        <div className="brand">
          <PersonStanding />
          <div>
            <strong>DressMe</strong>
            <small>Your Style, Smarter</small>
          </div>
        </div>
        <nav aria-label="Primary navigation">
          {nav.map((item) => (
            <button
              type="button"
              key={item.id}
              className={route === item.id ? "nav-active" : ""}
              onClick={() => go(item.id)}
            >
              <item.icon />
              <span>{item.label}</span>
            </button>
          ))}
        </nav>
        <div className="sidebar-bottom">
          <button type="button" onClick={openTryOn}>
            <Camera />
            <span>Virtual Try-On</span>
          </button>
          <button type="button" className="profile">
            <span className="avatar">N</span>
            <span>
              <strong>Nour</strong>
              <small>Personal wardrobe</small>
            </span>
            <ChevronRight />
          </button>
        </div>
      </aside>
      {drawer && (
        <button
          aria-label="Close menu"
          className="drawer-scrim"
          onClick={() => setDrawer(false)}
        />
      )}
      <div className="main-wrap">
        <header className="topbar">
          <IconButton label="Open navigation" onClick={() => setDrawer(true)}>
            <Menu />
          </IconButton>
          <Field
            icon={<Search />}
            placeholder="Search outfits, items or occasions..."
            aria-label="Global search"
            onKeyDown={(e) => {
              if (e.key === "Enter") navigate("discover")
            }}
          />
          <div className="top-actions">
            <IconButton
              label="Notifications"
              active={topMenu === "notifications"}
              onClick={() =>
                setTopMenu(topMenu === "notifications" ? null : "notifications")
              }
            >
              <Bell />
            </IconButton>
            <button
              type="button"
              className="mini-avatar"
              aria-label="Open profile"
              onClick={() =>
                setTopMenu(topMenu === "profile" ? null : "profile")
              }
            >
              N
            </button>
          </div>
          {topMenu && (
            <div className="top-popover">
              {topMenu === "notifications" ? (
                <>
                  <span className="eyebrow">Updates</span>
                  <strong>Your Paris packing list is ready.</strong>
                  <p>3 of 8 pieces selected.</p>
                  <Button
                    variant="soft"
                    onClick={() => {
                      navigate("planner")
                      setTopMenu(null)
                    }}
                  >
                    Open planner
                  </Button>
                </>
              ) : (
                <>
                  <span className="eyebrow">Your profile</span>
                  <strong>Nour</strong>
                  <p>Soft Autumn · Casual chic</p>
                  <Button
                    variant="soft"
                    onClick={() => {
                      navigate("colors")
                      setTopMenu(null)
                    }}
                  >
                    View preferences
                  </Button>
                </>
              )}
            </div>
          )}
        </header>
        <main>{children}</main>
      </div>
    </div>
  )
}

function Empty({
  title,
  copy,
  action,
}: {
  title: string
  copy: string
  action?: ReactNode
}) {
  return (
    <div className="empty">
      <Shirt />
      <h3>{title}</h3>
      <p>{copy}</p>
      {action}
    </div>
  )
}

function StylistPage({
  saved,
  setSaved,
  tryOn,
  notify,
}: {
  saved: Look[]
  setSaved: (x: Look[]) => void
  tryOn: (x: TryOnItem) => void
  notify: (x: string) => void
}) {
  const [occasion, setOccasion] =
    useState<keyof typeof stylistLooks>("University")

  const [messages, setMessages] = useState([
    { from: "user", text: "A chic outfit for university, using my clothes." },
    {
      from: "stylist",
      text: "Try your beige blazer with a white shirt and straight-leg jeans. Comfortable, polished, and already in your wardrobe.",
    },
  ])

  const [text, setText] = useState("")

  const [loading, setLoading] = useState(false)

  const [replacement, setReplacement] = useState(false)

  const look = stylistLooks[occasion]

  const send = (prompt = text) => {
    if (!prompt.trim()) return

    setMessages((m) => [...m, { from: "user", text: prompt }])
    setText("")
    setLoading(true)

    const lower = prompt.toLowerCase()

    const next: keyof typeof stylistLooks = lower.includes("dinner")
      ? "Evening"
      : lower.includes("work")
        ? "Work"
        : lower.includes("casual") || lower.includes("favorite")
          ? "Casual"
          : "University"

    setTimeout(() => {
      setOccasion(next)
      setMessages((m) => [
        ...m,
        {
          from: "stylist",
          text: `I made a ${next.toLowerCase()} look in your signature neutrals. Every piece works together and most are already in your wardrobe.`,
        },
      ])
      setLoading(false)
    }, 650)
  }

  const savedAlready = saved.some((x) => x.id === `stylist-${occasion}`)

  const save = () => {
    if (savedAlready) {
      setSaved(saved.filter((x) => x.id !== `stylist-${occasion}`))
      notify("Outfit removed from saved looks")
    } else {
      setSaved([
        ...saved,
        {
          id: `stylist-${occasion}`,
          name: look.title,
          subtitle: `${occasion} outfit`,
          image: look.image,
          items: [],
        },
      ])
      notify("Outfit saved")
    }
  }

  return (
    <div className="page">
      <PageTitle
        eyebrow="Personal stylist"
        title="Your style. A little smarter."
        subtitle="Thoughtful outfits, styled from what you own."
      />
      <div className="occasion-row">
        {(["Casual", "Work", "University", "Evening"] as const).map((x) => (
          <button
            type="button"
            className={occasion === x ? "active" : ""}
            onClick={() => setOccasion(x)}
            key={x}
          >
            {x}
          </button>
        ))}
      </div>
      <div className="stylist-layout">
        <section className="outfit-board panel">
          <div className="section-head">
            <div>
              <span className="eyebrow">Today's edit</span>
              <h2>{look.title}</h2>
            </div>
            <span className="match">
              <Sparkles /> 94% style match
            </span>
          </div>
          <div className="outfit-visual">
            <img src={look.image} alt={`${occasion} outfit inspiration`} />
            <div className="outfit-list">
              {look.items.map((x, i) => (
                <button
                  type="button"
                  onClick={() => i === 0 && setReplacement(true)}
                  key={x}
                >
                  <span>{String(i + 1).padStart(2, "0")}</span>
                  {x}
                  {i === 0 && <small>Replace</small>}
                </button>
              ))}
            </div>
          </div>
          <div className="explain-chips">
            <span>Your neutral palette</span>
            <span>Great for mild weather</span>
            <span>All items owned</span>
          </div>
          <div className="two-actions">
            <Button
              onClick={() =>
                tryOn({
                  name: look.title,
                  image: look.image,
                  details: look.items.join(" · "),
                })
              }
            >
              <Shirt /> Try This Look
            </Button>
            <Button variant="outline" onClick={save}>
              <Heart fill={savedAlready ? "currentColor" : "none"} />{" "}
              {savedAlready ? "Saved" : "Save Outfit"}
            </Button>
          </div>
        </section>
        <aside className="chat panel">
          <div className="chat-title">
            <MessageCircle />
            <div>
              <h3>Your personal stylist</h3>
              <p>Here to make getting dressed feel easy.</p>
            </div>
          </div>
          <div className="messages">
            {messages.map((m, i) => (
              <div className={`message ${m.from}`} key={i}>
                {m.text}
              </div>
            ))}
            {loading && (
              <div className="message stylist loading">
                Styling your edit<span>...</span>
              </div>
            )}
          </div>
          <div className="quick-prompts">
            {["For university", "A dinner look", "Use my favorites"].map(
              (x) => (
                <button type="button" key={x} onClick={() => send(x)}>
                  {x}
                </button>
              ),
            )}
          </div>
          <form
            className="chat-input"
            onSubmit={(e) => {
              e.preventDefault()
              send()
            }}
          >
            <input
              value={text}
              onChange={(e) => setText(e.target.value)}
              placeholder="What would you like to wear?"
              aria-label="Message your stylist"
            />
            <IconButton label="Send message" onClick={() => send()}>
              <Send />
            </IconButton>
          </form>
        </aside>
      </div>
      <section className="dna">
        <div className="section-head">
          <h2>Your Style DNA</h2>
          <button
            type="button"
            onClick={() => notify("Style preferences updated")}
          >
            Edit preferences
          </button>
        </div>
        <div className="dna-grid">
          {[
            ["Minimal", "Clean lines, timeless pieces"],
            ["Soft neutrals", "Cream, beige and warm taupe"],
            ["Casual chic", "Polished basics for every day"],
          ].map(([a, b], i) => (
            <button
              type="button"
              key={a}
              onClick={() => notify(`${a} preference selected`)}
            >
              <img
                src={[photos.neutral, photos.cozy, photos.discover][i]}
                alt=""
              />
              <span>
                <strong>{a}</strong>
                <small>{b}</small>
              </span>
            </button>
          ))}
        </div>
      </section>
      {replacement && (
        <Modal title="Replace the blazer" onClose={() => setReplacement(false)}>
          <p>Choose a piece that keeps the same polished balance.</p>
          <div className="replacement-grid">
            {[
              ["Cream Knit Cardigan", photos.cozy],
              ["Camel Trench", photos.trench],
              ["Black Tailored Blazer", photos.suit],
            ].map(([name, image]) => (
              <button
                type="button"
                key={name}
                onClick={() => {
                  setReplacement(false)
                  notify(`${name} added to the look`)
                }}
              >
                <img src={image} alt="" />
                <span>{name}</span>
              </button>
            ))}
          </div>
        </Modal>
      )}
    </div>
  )
}

function filePreview(
  event: React.ChangeEvent<HTMLInputElement>,
  setter: (x: string) => void,
) {
  const file = event.target.files?.[0]

  if (!file) return

  const reader = new FileReader()

  reader.onload = () => setter(String(reader.result))

  reader.readAsDataURL(file)
}

function ColorsPage({
  favorites,
  setFavorites,
  tryOn,
  notify,
}: {
  favorites: string[]
  setFavorites: (x: string[]) => void
  tryOn: (x: TryOnItem) => void
  notify: (x: string) => void
}) {
  const [portrait, setPortrait] = useState("")

  const [analyzed, setAnalyzed] = useState(false)

  const [selected, setSelected] = useState("Cream")

  const recs = [
    {
      id: "color-1",
      title: "Everyday Warmth",
      item: "Camel knit sweater",
      image: photos.neutral,
    },
    {
      id: "color-2",
      title: "Effortless Balance",
      item: "Olive wrap blouse",
      image: photos.blazerModel,
    },
    {
      id: "color-3",
      title: "Soft Statement",
      item: "Terracotta slip dress",
      image: photos.pink,
    },
  ]

  return (
    <div className="page">
      <PageTitle
        eyebrow="My Colors"
        title="Find the colors that feel like you."
        subtitle="A playful way to explore shades that complement your style."
        action={
          <Button
            variant="soft"
            onClick={() => notify("Preferences are ready to adjust")}
          >
            <WandSparkles /> Adjust Preferences
          </Button>
        }
      />
      <div className="color-layout">
        <section className="portrait-card panel">
          <img
            src={portrait || photos.neutral}
            alt={portrait ? "Your uploaded portrait" : "Sample portrait"}
          />
          <label className="upload-btn">
            <Upload /> Upload Your Photo
            <input
              type="file"
              accept="image/*"
              onChange={(e) => filePreview(e, setPortrait)}
            />
          </label>
          <p>Use a photo in natural light.</p>
          <Button
            variant="outline"
            className="full"
            onClick={() => {
              setAnalyzed(true)
              notify("Sample analysis ready")
            }}
          >
            Preview Sample Analysis
          </Button>
        </section>
        <section className="palette-card panel">
          <div className="palette-hero">
            <div>
              <span className="eyebrow">
                {analyzed ? "Sample result" : "Preview palette"}
              </span>
              <h2>Soft Autumn</h2>
              <p>Soft, warm tones to explore.</p>
            </div>
            <div className="fabric-shapes">
              <i />
              <i />
              <i />
            </div>
          </div>
          <div className="swatch-groups">
            {["neutral", "signature"].map((group) => (
              <div key={group}>
                <h3>
                  {group === "neutral"
                    ? "Your best neutrals"
                    : "Your signature colors"}
                </h3>
                <div className="swatches">
                  {palette
                    .filter((x) => x.group === group)
                    .map((x) => (
                      <button
                        type="button"
                        key={x.name}
                        className={selected === x.name ? "active" : ""}
                        onClick={() => setSelected(x.name)}
                      >
                        <i style={{ background: x.hex }} />
                        <span>{x.name}</span>
                      </button>
                    ))}
                </div>
              </div>
            ))}
          </div>
          <div className="palette-footer">
            <span>
              Exploring <b>{selected}</b>
            </span>
            <Button onClick={() => notify("Soft Autumn palette saved")}>
              Save Palette
            </Button>
          </div>
        </section>
      </div>
      <section>
        <div className="section-head">
          <div>
            <span className="eyebrow">Styled in {selected}</span>
            <h2>Bring your palette to life</h2>
          </div>
        </div>
        <div className="recommendation-grid">
          {recs.map((rec) => (
            <article className="recommend-card" key={rec.id}>
              <img src={rec.image} alt={rec.title} />
              <div>
                <span className="eyebrow">Soft Autumn edit</span>
                <h3>{rec.title}</h3>
                <p>{rec.item}</p>
                <div className="mini-swatches">
                  {palette.slice(0, 4).map((x) => (
                    <i key={x.name} style={{ background: x.hex }} />
                  ))}
                </div>
                <div className="card-actions">
                  <Button
                    onClick={() =>
                      tryOn({
                        name: rec.title,
                        image: rec.image,
                        details: rec.item,
                      })
                    }
                  >
                    Try It On
                  </Button>
                  <IconButton
                    label={`Favorite ${rec.title}`}
                    active={favorites.includes(rec.id)}
                    onClick={() =>
                      setFavorites(
                        favorites.includes(rec.id)
                          ? favorites.filter((x) => x !== rec.id)
                          : [...favorites, rec.id],
                      )
                    }
                  >
                    <Heart
                      fill={
                        favorites.includes(rec.id) ? "currentColor" : "none"
                      }
                    />
                  </IconButton>
                </div>
              </div>
            </article>
          ))}
        </div>
      </section>
    </div>
  )
}

function ShoppingPage({
  wishlist,
  setWishlist,
  tryOn,
  notify,
}: {
  wishlist: string[]
  setWishlist: (x: string[]) => void
  tryOn: (x: TryOnItem) => void
  notify: (x: string) => void
}) {
  const [productIndex, setProductIndex] = useState(0)

  const [budget, setBudget] = useState(180)

  const [link, setLink] = useState("")

  const [upload, setUpload] = useState("")

  const [loading, setLoading] = useState(false)

  const product = sampleProducts[productIndex]

  const evaluate = () => {
    setLoading(true)
    setTimeout(() => {
      setLoading(false)
      notify(
        link
          ? "Sample evaluation shown — links aren't fetched in this prototype"
          : "Sample product evaluation ready",
      )
    }, 650)
  }

  return (
    <div className="page">
      <PageTitle
        eyebrow="Smart Shopping"
        title="Buy less. Choose better."
        subtitle="A considered second opinion before you buy."
      />
      <div className="shopping-search">
        <Field
          icon={<Search />}
          value={link}
          onChange={(e) => setLink(e.target.value)}
          placeholder="Paste a product link"
          aria-label="Product link"
        />
        <label className="icon-upload" title="Upload a product photo">
          <ImagePlus />
          <input
            type="file"
            accept="image/*"
            onChange={(e) => filePreview(e, setUpload)}
          />
        </label>
        <Button onClick={evaluate}>
          {loading ? "Checking..." : "Check This Item"} <ChevronRight />
        </Button>
      </div>
      <div className="sample-switch">
        <span>Try a demo product</span>
        {sampleProducts.map((x, i) => (
          <button
            type="button"
            className={i === productIndex ? "active" : ""}
            onClick={() => setProductIndex(i)}
            key={x.id}
          >
            {x.name}
          </button>
        ))}
      </div>
      <div className="shopping-layout">
        <section className="product-showcase">
          <div className="product-photo">
            <img src={upload || product.image} alt={product.name} />
            <span>{upload ? "Uploaded preview" : "Demo product"}</span>
          </div>
          <div className="product-copy">
            <span className="eyebrow">The considered edit</span>
            <h2>{product.name}</h2>
            <p>{product.color}</p>
            <strong>{product.price} TND</strong>
            <div className="product-points">
              <span>Tailored silhouette</span>
              <span>All-season styling</span>
              <span>Versatile with neutrals</span>
            </div>
          </div>
        </section>
        <aside className="evaluation panel">
          <div className="score">{product.match}%</div>
          <h2>
            {product.match > 85 ? "A thoughtful addition" : "Worth considering"}
          </h2>
          <p>
            This piece fits beautifully with your personal palette and wardrobe.
          </p>
          <ul>
            <li>
              <Check /> Works with {product.works} pieces
            </li>
            <li>
              <Check />{" "}
              {product.price <= budget
                ? `Within your ${budget} TND budget`
                : `${product.price - budget} TND over your budget`}
            </li>
            <li>
              <Check />{" "}
              {product.duplicate
                ? "One similar accessory found"
                : "No close duplicate found"}
            </li>
          </ul>
          <Button
            className="full"
            onClick={() =>
              tryOn({
                name: product.name,
                image: upload || product.image,
                details: `${product.color} · ${product.price} TND`,
              })
            }
          >
            Try It On
          </Button>
          <Button
            variant="outline"
            className="full"
            onClick={() => {
              setWishlist(
                wishlist.includes(product.id)
                  ? wishlist.filter((x) => x !== product.id)
                  : [...wishlist, product.id],
              )
              notify(
                wishlist.includes(product.id)
                  ? "Removed from wishlist"
                  : "Saved to wishlist",
              )
            }}
          >
            <Heart
              fill={wishlist.includes(product.id) ? "currentColor" : "none"}
            />
            {wishlist.includes(product.id)
              ? "Saved to Wishlist"
              : "Save to Wishlist"}
          </Button>
        </aside>
      </div>
      <div className="shopping-bottom">
        <section className="panel compatible">
          <div className="section-head">
            <div>
              <span className="eyebrow">Styles this piece pairs with</span>
              <h2>Already in your wardrobe</h2>
            </div>
          </div>
          <div>
            {initialWardrobe.slice(1, 5).map((x) => (
              <article key={x.id}>
                <img src={x.image} alt={x.name} />
                <span>{x.name}</span>
                <small>In your wardrobe</small>
              </article>
            ))}
          </div>
        </section>
        <aside className="panel budget">
          <div className="section-head">
            <h3>Monthly budget</h3>
            <b>
              {product.price} / {budget} TND
            </b>
          </div>
          <input
            type="range"
            min="100"
            max="400"
            value={budget}
            onChange={(e) => setBudget(Number(e.target.value))}
            aria-label="Monthly budget"
          />
          <p>
            {product.price <= budget
              ? `You will have ${budget - product.price} TND left this month.`
              : `This is ${product.price - budget} TND above your current budget.`}
          </p>
          <label>
            Set budget{" "}
            <input
              type="number"
              min="1"
              value={budget}
              onChange={(e) => setBudget(Number(e.target.value))}
            />{" "}
            TND
          </label>
          {product.duplicate && (
            <div className="duplicate">
              <strong>Similar item you own</strong>
              <span>Taupe Handbag · similar structure, different color</span>
            </div>
          )}
        </aside>
      </div>
    </div>
  )
}

function DiscoverPage({
  saved,
  setSaved,
  tryOn,
  notify,
}: {
  saved: Look[]
  setSaved: (x: Look[]) => void
  tryOn: (x: TryOnItem) => void
  notify: (x: string) => void
}) {
  const [selected, setSelected] = useState(looks[0])

  const [mode, setMode] = useState<"My Wardrobe" | "Explore Catalog">(
    "My Wardrobe",
  )

  const [query, setQuery] = useState("")

  const [upload, setUpload] = useState("")

  const [loading, setLoading] = useState(false)

  const results = looks.filter((x) =>
    `${x.name} ${x.subtitle}`.toLowerCase().includes(query.toLowerCase()),
  )

  const search = () => {
    setLoading(true)
    setTimeout(() => {
      setLoading(false)
      if (results[0]) setSelected(results[0])
      notify("Sample recreation result updated")
    }, 550)
  }

  const owned = mode === "My Wardrobe" ? 4 : 1

  const isSaved = saved.some((x) => x.id === selected.id)

  return (
    <div className="page">
      <PageTitle
        eyebrow="Visual discovery"
        title="See it. Love it. Make it yours."
        subtitle="Start with a feeling, an image, or a look you already love."
      />
      <div className="discover-search">
        <Field
          icon={<Search />}
          value={query}
          onChange={(e) => setQuery(e.target.value)}
          placeholder="Describe a look or upload an image"
          aria-label="Describe a look"
        />
        <label className="icon-upload">
          <Camera />
          <input
            type="file"
            accept="image/*"
            onChange={(e) => filePreview(e, setUpload)}
          />
        </label>
        <Button onClick={search}>{loading ? "Finding..." : "Search"}</Button>
      </div>
      <div className="discover-layout">
        <div className="inspiration">
          <img
            src={upload || selected.image}
            alt="Selected fashion inspiration"
          />
          <span>
            <ImagePlus /> {upload ? "Your uploaded inspiration" : selected.name}
          </span>
        </div>
        <section className="recreate panel">
          <div className="section-head">
            <div>
              <span className="eyebrow">Sample recreation result</span>
              <h2>Recreate this look</h2>
              <p>
                <b>{owned} of 5</b> pieces found · 86% visual similarity
              </p>
            </div>
            <div className="segmented">
              {(["My Wardrobe", "Explore Catalog"] as const).map((x) => (
                <button
                  type="button"
                  className={mode === x ? "active" : ""}
                  onClick={() => setMode(x)}
                  key={x}
                >
                  {x}
                </button>
              ))}
            </div>
          </div>
          <div className="look-pieces">
            {selected.items.map((id, i) => {
              const item =
                initialWardrobe.find((x) => x.id === id) || initialWardrobe[i]
              const has = i < owned
              return (
                <article key={`${id}-${i}`}>
                  <div>
                    <img src={item.image} alt={item.name} />
                    <span className={has ? "owned" : "missing"}>
                      {has ? <Check /> : <Plus />}
                    </span>
                  </div>
                  <strong>{item.name}</strong>
                  <small>
                    {has
                      ? "In your wardrobe"
                      : mode === "My Wardrobe"
                        ? "Missing piece"
                        : "From catalog"}
                  </small>
                  {!has && (
                    <button
                      type="button"
                      onClick={() =>
                        notify(`Similar ${item.category.toLowerCase()} found`)
                      }
                    >
                      Find Similar
                    </button>
                  )}
                </article>
              )
            })}
          </div>
          <div className="two-actions">
            <Button
              onClick={() =>
                tryOn({
                  name: selected.name,
                  image: upload || selected.image,
                  details: selected.subtitle,
                })
              }
            >
              Try This Look
            </Button>
            <Button
              variant="outline"
              onClick={() => {
                setSaved(
                  isSaved
                    ? saved.filter((x) => x.id !== selected.id)
                    : [...saved, selected],
                )
                notify(isSaved ? "Outfit removed" : "Outfit saved")
              }}
            >
              <Heart fill={isSaved ? "currentColor" : "none"} />
              {isSaved ? "Saved" : "Save Outfit"}
            </Button>
          </div>
        </section>
      </div>
      <section>
        <div className="section-head">
          <div>
            <span className="eyebrow">Curated for Nour</span>
            <h2>More looks to inspire you</h2>
          </div>
        </div>
        <div className="editorial-grid">
          {(query ? results : looks).map((look) => (
            <button
              type="button"
              key={look.id}
              className={selected.id === look.id ? "active" : ""}
              onClick={() => setSelected(look)}
            >
              <img src={look.image} alt="" />
              <span>
                <strong>{look.name}</strong>
                <small>{look.subtitle}</small>
              </span>
              <ChevronRight />
            </button>
          ))}
        </div>
      </section>
    </div>
  )
}

function PlannerPage({
  events,
  setEvents,
  saved,
  tryOn,
  notify,
}: {
  events: EventItem[]
  setEvents: (x: EventItem[]) => void
  saved: Look[]
  tryOn: (x: TryOnItem) => void
  notify: (x: string) => void
}) {
  const [week, setWeek] = useState(0)

  const [editing, setEditing] = useState<EventItem | null>(null)

  const [packing, setPacking] = useState(false)

  const [packed, setPacked] = useLocal<string[]>("dressme-packing", [
    "blazer",
    "shirt",
    "jeans",
  ])

  const dateRange =
    week === 0
      ? "October 14 — 18"
      : week > 0
        ? `October ${14 + week * 7} — ${18 + week * 7}`
        : `October ${14 + week * 7} — ${18 + week * 7}`

  const remove = (id: string) => {
    setEvents(events.filter((x) => x.id !== id))
    notify("Event removed")
  }

  return (
    <div className="page">
      <PageTitle
        eyebrow="Your week"
        title="Good outfits. Great plans."
        subtitle={`${dateRange} · Weather shown is demo data`}
        action={
          <Button
            onClick={() =>
              setEditing({
                id: "",
                date: "19",
                day: "Sat",
                occasion: "Lunch",
                outfit: saved[0]?.name || "Soft Neutral Layers",
                temp: 20,
              })
            }
          >
            <Plus /> Add Event
          </Button>
        }
      />
      <div className="week-nav">
        <IconButton label="Previous week" onClick={() => setWeek(week - 1)}>
          <ChevronLeft />
        </IconButton>
        <button type="button" onClick={() => setWeek(0)}>
          This week
        </button>
        <IconButton label="Next week" onClick={() => setWeek(week + 1)}>
          <ChevronRight />
        </IconButton>
        <select
          aria-label="Occasion preference"
          onChange={() => notify("Occasion preference updated")}
        >
          <option>All occasions</option>
          <option>Work</option>
          <option>University</option>
          <option>Social</option>
        </select>
      </div>
      <section className="calendar-grid">
        {events.map((event, i) => {
          const garment = initialWardrobe[i % initialWardrobe.length]
          return (
            <article className={i === 1 ? "featured" : ""} key={event.id}>
              <div className="day">
                <span>
                  <b>{event.day}</b> {Number(event.date) + week * 7}
                </span>
                <span>
                  {i % 2 ? <CloudSun /> : <Sun />} {event.temp}°
                </span>
              </div>
              <h3>{event.occasion}</h3>
              <img src={garment.image} alt={event.outfit} />
              <strong>{event.outfit}</strong>
              <div className="event-actions">
                <Button
                  variant="outline"
                  onClick={() =>
                    tryOn({
                      name: event.outfit,
                      image: garment.image,
                      details: `${event.day} · ${event.occasion}`,
                    })
                  }
                >
                  Try It On
                </Button>
                <IconButton
                  label={`Edit ${event.occasion}`}
                  onClick={() => setEditing(event)}
                >
                  <ChevronRight />
                </IconButton>
              </div>
            </article>
          )
        })}
      </section>
      <div className="planner-bottom">
        <section className="escape panel">
          <img src={photos.paris} alt="Paris and the Eiffel Tower" />
          <div>
            <span className="eyebrow">Your next escape</span>
            <h2>Paris · 5 days</h2>
            <p>8 pieces. 12 outfits. One beautifully light suitcase.</p>
            <div className="packing-thumbs">
              {initialWardrobe.slice(0, 3).map((x) => (
                <img key={x.id} src={x.image} alt={x.name} />
              ))}
            </div>
            <Button className="full" onClick={() => setPacking(true)}>
              Build Packing List <ChevronRight />
            </Button>
          </div>
        </section>
        <section className="upcoming panel">
          <div className="section-head">
            <h2>Upcoming occasions</h2>
          </div>
          {[
            ["Wedding", "Saturday, October 25"],
            ["Weekend getaway", "October 31 — November 2"],
          ].map(([name, date], i) => (
            <article key={name}>
              <img src={[photos.pink, photos.trench][i]} alt="" />
              <span>
                <strong>{name}</strong>
                <small>{date}</small>
              </span>
              <Button
                variant="ghost"
                onClick={() =>
                  setEditing({
                    id: "",
                    date: "25",
                    day: "Sat",
                    occasion: name,
                    outfit: "Unassigned",
                    temp: 19,
                  })
                }
              >
                Plan a Look
              </Button>
            </article>
          ))}
        </section>
      </div>
      {editing && (
        <Modal
          title={editing.id ? "Edit your plan" : "Add an event"}
          onClose={() => setEditing(null)}
        >
          <form
            onSubmit={(e) => {
              e.preventDefault()
              const form = new FormData(e.currentTarget)
              const next = {
                ...editing,
                occasion: String(form.get("occasion")),
                outfit: String(form.get("outfit")),
              }
              setEvents(
                editing.id
                  ? events.map((x) => (x.id === editing.id ? next : x))
                  : [...events, { ...next, id: `event-${Date.now()}` }],
              )
              setEditing(null)
              notify(editing.id ? "Event updated" : "Event added")
            }}
          >
            <label className="form-label">
              Occasion
              <input name="occasion" defaultValue={editing.occasion} />
            </label>
            <label className="form-label">
              Assigned outfit
              <select name="outfit" defaultValue={editing.outfit}>
                <option>{editing.outfit}</option>
                {saved.map((x) => (
                  <option key={x.id}>{x.name}</option>
                ))}
                <option>Soft Neutral Layers</option>
                <option>Rose Midi Dress</option>
              </select>
            </label>
            <div className="modal-actions">
              <Button type="submit">Save Plan</Button>
              {editing.id && (
                <Button
                  variant="outline"
                  onClick={() => {
                    remove(editing.id)
                    setEditing(null)
                  }}
                >
                  <Trash2 /> Remove
                </Button>
              )}
            </div>
          </form>
        </Modal>
      )}
      {packing && (
        <Modal title="Paris packing list" onClose={() => setPacking(false)}>
          <p>Select the pieces you want to take. Your progress is saved.</p>
          <div className="packing-list">
            {initialWardrobe.map((item) => (
              <label key={item.id}>
                <input
                  type="checkbox"
                  checked={packed.includes(item.id)}
                  onChange={() =>
                    setPacked(
                      packed.includes(item.id)
                        ? packed.filter((x) => x !== item.id)
                        : [...packed, item.id],
                    )
                  }
                />
                <img src={item.image} alt="" />
                <span>
                  <strong>{item.name}</strong>
                  <small>{item.category}</small>
                </span>
              </label>
            ))}
          </div>
          <Button
            className="full"
            onClick={() => {
              setPacking(false)
              notify(`${packed.length} pieces packed for Paris`)
            }}
          >
            Save Packing List
          </Button>
        </Modal>
      )}
    </div>
  )
}

function TryOnModal({
  item,
  onClose,
  onSave,
  notify,
}: {
  item: TryOnItem
  onClose: () => void
  onSave: () => void
  notify: (x: string) => void
}) {
  const [photo, setPhoto] = useState("")

  const [sample, setSample] = useState(false)

  const [loading, setLoading] = useState(false)

  const preview = () => {
    setLoading(true)
    setTimeout(() => {
      setLoading(false)
      setSample(true)
    }, 700)
  }

  return (
    <Modal title="Virtual Try-On" onClose={onClose} wide>
      <div className="tryon-layout">
        <section>
          <span className="eyebrow">Selected look</span>
          <img className="tryon-item" src={item.image} alt={item.name} />
          <h3>{item.name}</h3>
          <p>{item.details || "Selected from your DressMe edit"}</p>
        </section>
        <section className="tryon-preview">
          <span className="demo-label">Demo preview</span>
          {sample ? (
            <div className="sample-result">
              <img src={photo || photos.discover} alt="Sample try-on result" />
              <span>Sample result</span>
            </div>
          ) : photo ? (
            <img src={photo} alt="Your uploaded preview" />
          ) : (
            <div className="model-placeholder">
              <CircleUserRound />
              <p>Upload your photo or use our sample model.</p>
            </div>
          )}
          <div className="two-actions">
            <label className="upload-btn">
              <Upload /> Upload Your Photo
              <input
                type="file"
                accept="image/*"
                onChange={(e) => filePreview(e, setPhoto)}
              />
            </label>
            <Button variant="outline" onClick={() => setPhoto(photos.discover)}>
              Use Sample Model
            </Button>
          </div>
          <p className="disclaimer">
            This prototype shows a prepared style preview. Uploading a photo
            does not perform real generation.
          </p>
          <Button className="full" onClick={preview}>
            {loading ? "Preparing sample..." : "Preview Sample Try-On"}
          </Button>
          {sample && (
            <Button
              variant="outline"
              className="full"
              onClick={() => {
                onSave()
                notify("Try-on look saved")
              }}
            >
              Save Look
            </Button>
          )}
        </section>
      </div>
    </Modal>
  )
}

export default function App() {
  const fromPath = () => {
    const value = location.pathname.replace("/", "") as Route

    return value === "my-3d-closet" || nav.some((x) => x.id === value) ? value : "wardrobe"
  }

  const [route, setRoute] = useState<Route>(fromPath)

  const [wardrobe, setWardrobe] = useLocal<Garment[]>(
    "dressme-wardrobe",
    initialWardrobe,
  )

  const [favorites, setFavorites] = useLocal<string[]>("dressme-favorites", [
    "shirt",
    "cardigan",
    "bag",
  ])

  const [saved, setSaved] = useLocal<Look[]>("dressme-outfits", [])
  const [discoveryLooks, setDiscoveryLooks] = useLocal<BO5Look[]>("bo5-discovery-outfits", [])

  // BO4 try-on saves must not become BO1 wardrobe outfits through shared UI state.
  const [shoppingLooks, setShoppingLooks] = useLocal<Look[]>("bo4_farah_try_on_looks", [])
  const [colorLooks, setColorLooks] = useLocal<Look[]>("bo3_try_on_looks", [])
  const [colorFavorites, setColorFavorites] = useLocal<string[]>("bo3_favorites", [])

  const [wishlist, setWishlist] = useLocal<string[]>("dressme-wishlist", [])

  const [events, setEvents] = useLocal<EventItem[]>(
    "dressme-events",
    initialEvents,
  )

  const [tryOn, setTryOn] = useState<TryOnItem | null>(null)

  const [shoppingTryOn, setShoppingTryOn] = useState(false)
  const [colorTryOn, setColorTryOn] = useState(false)

  const [toast, setToast] = useState("")

  const notify = (text: string) => {
    setToast(text)
    setTimeout(() => setToast(""), 2200)
  }

  const navigate = (next: Route) => {
    history.pushState({}, "", `/${next}`)
    setRoute(next)
    window.scrollTo({ top: 0, behavior: "smooth" })
  }

  useEffect(() => {
    const pop = () => setRoute(fromPath())
    window.addEventListener("popstate", pop)
    if (location.pathname === "/") history.replaceState({}, "", "/wardrobe")
    return () => window.removeEventListener("popstate", pop)
  }, [])

  const props = { saved, setSaved, tryOn: setTryOn, notify }

  return (
    <Shell
      route={route}
      navigate={navigate}
      openTryOn={() =>
        setTryOn({ name: "Your chosen look", image: photos.flatlay })
      }
    >
      {route === "wardrobe" && (
        <BO1AyaWardrobePage
          wardrobe={wardrobe}
          setWardrobe={setWardrobe}
          favorites={favorites}
          setFavorites={setFavorites}
          saved={saved}
          navigate={navigate}
          tryOn={setTryOn}
          notify={notify}
          ui={{
            Button,
            IconButton,
            Field,
            Modal,
            PageTitle,
            Empty,
            filePreview,
          }}
        />
      )}
      {(route === "stylist" || route === "saved") && <BO2Feature route={route} navigate={navigate} notify={notify} />}
      {route === "my-3d-closet" && <Suspense fallback={<p role="status">Opening your closet…</p>}>
        <BO1AyaClosetPage onBack={() => navigate("wardrobe")} />
      </Suspense>}
      {route === "colors" && (
        <BO3ColorsPage
          favorites={colorFavorites}
          setFavorites={setColorFavorites}
          tryOn={item => { setColorTryOn(true); setTryOn(item) }}
          notify={notify}
        />
      )}
      {route === "shopping" && <BO4FarahShoppingPage wishlist={wishlist} setWishlist={setWishlist} tryOn={item => { setShoppingTryOn(true); setTryOn(item) }} notify={notify} ui={{ Button, Field, PageTitle }} />}
      {route === "discover" && <BO5DiscoveryPage saved={discoveryLooks} onSaveOutfit={look => { const next = [...discoveryLooks, look]; localStorage.setItem("bo5-discovery-outfits", JSON.stringify(next)); setDiscoveryLooks(next) }} onRemoveOutfit={id => { const next = discoveryLooks.filter(look => look.id !== id); localStorage.setItem("bo5-discovery-outfits", JSON.stringify(next)); setDiscoveryLooks(next) }} />}
      {route === "planner" && <BO6PlannerPage />}

      {tryOn && (
        <TryOnModal
          item={tryOn}
          onClose={() => { setTryOn(null); setShoppingTryOn(false); setColorTryOn(false) }}
          onSave={() => {
            const look = { id: `try-${Date.now()}`, name: tryOn.name, subtitle: "Saved from try-on", image: tryOn.image, items: [] }
            if (shoppingTryOn) setShoppingLooks(shoppingLooks.some(x => x.name === tryOn.name) ? shoppingLooks : [...shoppingLooks, look])
            else if (colorTryOn) setColorLooks(colorLooks.some(x => x.name === tryOn.name) ? colorLooks : [...colorLooks, look])
            else setSaved(saved.some(x => x.name === tryOn.name) ? saved : [...saved, look])
          }}
          notify={notify}
        />
      )}
      {toast && <Toast text={toast} />}
    </Shell>
  )
}
