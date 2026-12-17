/**
 * BO2 Personalized AI Stylist — Featured Outfit Card Component.
 *
 * Renders:
 *   - Real outfit recommendations returned from the BO2 scoring engine
 *   - Top-3 outfit selector tabs allowing users to explore different ranked combinations
 *   - Transparent heuristic style match scores and sub-score breakdown
 *   - Complete list of garments (name, category, color)
 *   - Grounded styling explanations and style chips
 *   - Actions: 'Try This Look' and 'Save Outfit'
 */

import { useState } from 'react'
import { Heart, Info, RefreshCw, Share2, Shirt, Sparkles } from 'lucide-react'
import { photos, type Look } from './data'
import type { OutfitItemBO2, GarmentItemBO2 } from './stylist_types_bo2'
import type { FavoriteOutfitBO2 } from './favorites_types_bo2'
import { OutfitCollageBO2 } from './OutfitCollageBO2'

const OCCASION_PHOTOS: Record<string, string> = {
  University: photos.discover,
  Work: photos.suit,
  Casual: photos.trench,
  Evening: photos.pink,
}

interface OutfitCardProps {
  outfits: OutfitItemBO2[]
  activeOutfit: OutfitItemBO2 | null
  activeOutfitIndex: number
  onSelectOutfitIndex: (idx: number) => void
  occasion: string
  loading: boolean
  saved: Look[]
  savedFavorites?: FavoriteOutfitBO2[]
  onToggleSave: (look: Look) => void
  onToggleFavorite?: (outfit: OutfitItemBO2) => Promise<void> | void
  onTryOn: (item: {
    name: string
    image: string
    details?: string
    outfit?: OutfitItemBO2
    garments?: GarmentItemBO2[]
  }) => void
  onRefresh: () => void
  isStylistPicks?: boolean
  onShare?: () => void
}

export function OutfitCard_bo2({
  outfits,
  activeOutfit,
  activeOutfitIndex,
  onSelectOutfitIndex,
  occasion,
  loading,
  saved,
  savedFavorites,
  onToggleSave,
  onToggleFavorite,
  onTryOn,
  onRefresh,
  isStylistPicks = false,
  onShare,
}: OutfitCardProps) {
  const [showScoreDetails, setShowScoreDetails] = useState<boolean>(false)
  const [savingFavorite, setSavingFavorite] = useState<boolean>(false)

  // Real garment hero thumbnail with occasion photo fallback
  const heroImage =
    activeOutfit?.garments?.find((g) => g.image_url)?.image_url ||
    OCCASION_PHOTOS[occasion] ||
    photos.discover

  if (loading) {
    return (
      <section className="outfit-board panel">
        <div className="section-head">
          <div>
            <span className="eyebrow">{isStylistPicks ? "AI Stylist Picks" : "Personalized AI Stylist (BO2)"}</span>
            <h2>Generating {isStylistPicks ? "Stylist" : occasion} Recommendations...</h2>
          </div>
          <span className="match">
            <RefreshCw className="animate-spin" size={14} /> Retrieving Wardrobe...
          </span>
        </div>
        <div style={{ padding: '60px 20px', textAlign: 'center', color: 'var(--taupe)' }}>
          <p>Scoring wardrobe pieces for visual harmony, color coordination, and {occasion} suitability...</p>
        </div>
      </section>
    )
  }

  if (!activeOutfit) {
    if (isStylistPicks) {
      return (
        <section className="outfit-board panel">
          <div className="section-head">
            <div>
              <span className="eyebrow" style={{ color: 'var(--burgundy)', letterSpacing: '0.08em', fontWeight: 700 }}>
                AI STYLIST PICKS
              </span>
              <h2 style={{ fontSize: '1.6rem', marginTop: '4px' }}>No Stylist Picks Yet</h2>
              <p style={{ margin: '4px 0 0', fontSize: '0.85rem', color: 'var(--taupe)' }}>
                Curated looks based on your Style DNA
              </p>
            </div>
            <span className="match">
              <Sparkles size={14} /> Personal Stylist
            </span>
          </div>
          <div style={{ padding: '60px 24px', textAlign: 'center', color: 'var(--taupe)' }}>
            <div
              style={{
                width: '64px',
                height: '64px',
                borderRadius: '50%',
                background: 'var(--blush)',
                color: 'var(--burgundy)',
                display: 'flex',
                alignItems: 'center',
                justifyContent: 'center',
                margin: '0 auto 16px',
              }}
            >
              <Sparkles size={30} />
            </div>
            <h3 style={{ fontSize: '1.15rem', color: 'var(--burgundy)', marginBottom: '8px' }}>
              Ask your stylist for an outfit!
            </h3>
            <p style={{ maxWidth: '440px', margin: '0 auto 16px', fontSize: '0.86rem', lineHeight: 1.6 }}>
              Type any request into the chat on the right, like <em>&ldquo;An evening dinner look&rdquo;</em> or <em>&ldquo;Something business formal&rdquo;</em>, to explore your personalized Top-3 recommendations here.
            </p>
          </div>
        </section>
      )
    }

    return (
      <section className="outfit-board panel">
        <div className="section-head">
          <div>
            <span className="eyebrow">Personalized AI Stylist (BO2)</span>
            <h2>No Outfits Available</h2>
          </div>
        </div>
        <div style={{ padding: '40px 20px', textAlign: 'center', color: 'var(--taupe)' }}>
          <p>No outfits could be retrieved for {occasion}. Click refresh to retry.</p>
          <button
            type="button"
            className="btn btn-outline"
            style={{ marginTop: '16px' }}
            onClick={onRefresh}
          >
            <RefreshCw size={14} /> Retry Retrieval
          </button>
        </div>
      </section>
    )
  }

  const isSaved = savedFavorites
    ? savedFavorites.some(
        (x) => x.outfit_id === activeOutfit.outfit_id || x.id === activeOutfit.outfit_id
      )
    : saved.some((x) => x.id === activeOutfit.outfit_id)

  const garmentNames = activeOutfit.garments.map((g) => g.name).join(' · ')

  const handleSaveToggle = async () => {
    if (savingFavorite) return
    if (onToggleFavorite) {
      setSavingFavorite(true)
      try {
        await onToggleFavorite(activeOutfit)
      } finally {
        setSavingFavorite(false)
      }
    } else {
      const lookToSave: Look = {
        id: activeOutfit.outfit_id,
        name: activeOutfit.title,
        subtitle: `${activeOutfit.occasion} Look (${activeOutfit.style_match_percent}% match)`,
        image: heroImage,
        items: activeOutfit.garments.map((g) => g.name),
      }
      onToggleSave(lookToSave)
    }
  }

  return (
    <section className="outfit-board panel">
      {/* Header with Title and Style Match badge */}
      <div className="section-head">
        <div>
          <span
            className="eyebrow"
            style={isStylistPicks ? { color: 'var(--burgundy)', letterSpacing: '0.08em', fontWeight: 700 } : undefined}
          >
            {isStylistPicks ? "AI STYLIST PICKS" : "Today's Edit"}
          </span>
          <h2 style={{ fontSize: '1.65rem', marginTop: '2px' }}>
            {isStylistPicks
              ? (occasion.toLowerCase() === 'evening'
                  ? 'Evening Dinner Look'
                  : occasion.toLowerCase().includes('look')
                  ? occasion
                  : `${occasion} Look`)
              : activeOutfit.title}
          </h2>
          {isStylistPicks && (
            <p style={{ margin: '2px 0 0', fontSize: '0.82rem', color: 'var(--taupe)' }}>
              3 curated looks based on your Style DNA
            </p>
          )}
        </div>
        <span
          className="match"
          title="Style-match score calculated from visual harmony, color balance, occasion fit, and user preferences."
        >
          <Sparkles size={14} /> {activeOutfit.style_match_percent}% style match
        </span>
      </div>

      {/* Top-3 Outfit Selector Tabs */}
      {outfits.length > 1 && (
        <div
          style={{
            display: 'flex',
            gap: '8px',
            marginBottom: '14px',
            flexWrap: 'wrap',
          }}
        >
          {outfits.map((o, idx) => {
            const isSelected = activeOutfitIndex === idx
            return (
              <button
                type="button"
                key={o.outfit_id || idx}
                onClick={() => onSelectOutfitIndex(idx)}
                style={{
                  border: '1px solid',
                  borderColor: isSelected ? 'var(--burgundy)' : 'var(--border)',
                  background: isSelected ? 'var(--blush)' : 'white',
                  color: isSelected ? 'var(--burgundy)' : 'var(--taupe)',
                  fontWeight: isSelected ? 600 : 400,
                  borderRadius: '20px',
                  padding: '7px 14px',
                  fontSize: '0.76rem',
                  cursor: 'pointer',
                  transition: 'all 0.15s ease',
                }}
              >
                Rank {o.rank}: {o.title} ({o.style_match_percent}%)
              </button>
            )
          })}
        </div>
      )}

      {/* Visual Presentation & Garment Breakdown */}
      <div className="outfit-visual">
        {/* Dynamic 2D Outfit Flat-Lay Collage */}
        <OutfitCollageBO2
          outfit={activeOutfit}
          occasion={occasion}
          onTryOn={onTryOn}
        />

        {/* Real Garments from Qdrant with Cloudinary thumbnails */}
        <div className="outfit-list">
          {activeOutfit.garments.map((g, i) => (
            <div
              key={`${g.name}-${i}`}
              style={{
                display: 'grid',
                gridTemplateColumns: '52px 1fr',
                alignItems: 'center',
                gap: '10px',
                border: '1px solid var(--border)',
                borderRadius: '12px',
                background: '#fffcfa',
                padding: '8px 12px',
              }}
            >
              {/* Thumbnail — real image from Cloudinary or category icon fallback */}
              {g.image_url ? (
                <img
                  src={g.image_url}
                  alt={g.name}
                  style={{
                    width: '48px',
                    height: '64px',
                    objectFit: 'cover',
                    borderRadius: '8px',
                    border: '1px solid var(--border)',
                    background: '#f5f0ec',
                    flexShrink: 0,
                  }}
                  onError={(e) => {
                    // Hide broken image and show fallback icon
                    ;(e.currentTarget as HTMLImageElement).style.display = 'none'
                    const sibling = e.currentTarget.nextElementSibling as HTMLElement | null
                    if (sibling) sibling.style.display = 'flex'
                  }}
                />
              ) : null}
              {/* Fallback: numbered label (shown when no image_url or image fails) */}
              <span
                style={{
                  display: g.image_url ? 'none' : 'flex',
                  alignItems: 'center',
                  justifyContent: 'center',
                  width: '48px',
                  height: '64px',
                  borderRadius: '8px',
                  background: 'var(--blush)',
                  border: '1px solid var(--border)',
                  color: 'var(--burgundy)',
                  fontSize: '0.78rem',
                  fontWeight: 700,
                  flexShrink: 0,
                }}
              >
                {String(i + 1).padStart(2, '0')}
              </span>

              <div>
                <div style={{ display: 'flex', alignItems: 'center', gap: '6px' }}>
                  <span
                    style={{
                      textTransform: 'uppercase',
                      fontSize: '0.62rem',
                      color: 'var(--burgundy)',
                      background: 'var(--blush)',
                      borderRadius: '4px',
                      padding: '2px 5px',
                      fontWeight: 600,
                    }}
                  >
                    {g.category}
                  </span>
                  <span style={{ fontSize: '0.68rem', color: 'var(--taupe)' }}>
                    {g.color || 'Neutral'}
                  </span>
                </div>
                <div style={{ fontSize: '0.82rem', fontWeight: 500, marginTop: '2px' }}>
                  {g.name}
                </div>
              </div>
            </div>
          ))}
        </div>
      </div>

      {/* Heuristic Explanation & Style Chips */}
      {activeOutfit.explanation && (
        <div
          style={{
            background: '#faf6f3',
            border: '1px solid var(--border)',
            borderRadius: '10px',
            padding: '10px 14px',
            fontSize: '0.76rem',
            lineHeight: 1.5,
            color: 'var(--taupe)',
            margin: '8px 0',
          }}
        >
          <strong style={{ color: 'var(--burgundy)' }}>Stylist Note: </strong>
          {activeOutfit.explanation}
        </div>
      )}

      {/* Style Chips & Sub-scores (Shown on regular occasion tabs) */}
      {!isStylistPicks && (
        <>
          <div className="explain-chips">
            {(activeOutfit.style_chips || []).map((chip, idx) => (
              <span key={idx}>{chip}</span>
            ))}
            {activeOutfit.scores && (
              <button
                type="button"
                onClick={() => setShowScoreDetails((prev) => !prev)}
                style={{
                  border: '0',
                  background: 'transparent',
                  color: 'var(--burgundy)',
                  fontSize: '0.72rem',
                  cursor: 'pointer',
                  textDecoration: 'underline',
                  display: 'flex',
                  alignItems: 'center',
                  gap: '4px',
                  padding: '6px 8px',
                }}
              >
                <Info size={12} /> {showScoreDetails ? 'Hide Sub-scores' : 'View Sub-scores'}
              </button>
            )}
          </div>

          {showScoreDetails && activeOutfit.scores && (
            <div
              style={{
                display: 'grid',
                gridTemplateColumns: 'repeat(auto-fit, minmax(140px, 1fr))',
                gap: '8px',
                background: 'white',
                border: '1px solid var(--border)',
                borderRadius: '10px',
                padding: '12px',
                marginBottom: '14px',
                fontSize: '0.72rem',
              }}
            >
              <div>Visual Harmony (CLIP): <strong>{activeOutfit.scores.visual_harmony ?? '—'}</strong></div>
              <div>Color Harmony: <strong>{activeOutfit.scores.color_harmony ?? '—'}</strong></div>
              <div>Occasion Fit: <strong>{activeOutfit.scores.occasion_suitability ?? '—'}</strong></div>
              <div>Profile Match: <strong>{activeOutfit.scores.profile_alignment ?? '—'}</strong></div>
              <div>Season Fit: <strong>{activeOutfit.scores.season_suitability ?? '—'}</strong></div>
              <div>Composite: <strong>{activeOutfit.scores.final_score ?? '—'}</strong></div>
            </div>
          )}
        </>
      )}

      {/* Action Buttons */}
      <div style={{ display: 'flex', gap: '10px', marginTop: '14px' }}>
        <button
          type="button"
          className="btn btn-primary"
          style={{ flex: 1 }}
          onClick={() =>
            onTryOn({
              name: activeOutfit.title,
              image: heroImage,
              details: garmentNames,
              outfit: activeOutfit,
              garments: activeOutfit.garments,
            })
          }
        >
          <Shirt size={16} /> Try This Look
        </button>

        <button
          type="button"
          className="btn btn-outline"
          style={{ flex: 1 }}
          onClick={handleSaveToggle}
          disabled={savingFavorite}
        >
          <Heart
            size={16}
            fill={isSaved ? 'currentColor' : 'none'}
            color={isSaved ? 'var(--burgundy)' : 'currentColor'}
          />
          {savingFavorite ? 'Updating...' : isSaved ? 'Saved in Outfits' : 'Save Outfit'}
        </button>

        <button
          type="button"
          className="icon-button"
          onClick={() => {
            if (onShare) {
              onShare()
            } else if (navigator.clipboard) {
              navigator.clipboard.writeText(
                `Look: ${activeOutfit.title} (${activeOutfit.style_match_percent}% match) — ${garmentNames}`
              )
            }
          }}
          title="Share outfit"
          aria-label="Share outfit"
          style={{
            width: '42px',
            height: '42px',
            borderRadius: '10px',
            border: '1px solid var(--border)',
            background: 'white',
            color: 'var(--taupe)',
            display: 'flex',
            alignItems: 'center',
            justifyContent: 'center',
            cursor: 'pointer',
            flexShrink: 0,
          }}
        >
          <Share2 size={16} />
        </button>
      </div>
    </section>
  )
}
