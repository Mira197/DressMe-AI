/**
 * DressMe BO2 — Phase 8: My Saved Looks Page (V1)
 *
 * Dedicated page displaying the user's saved outfit recommendations in the
 * EXACT same 2D collage format used by the AI Stylist.
 *
 * Key principles:
 * - Direct reuse of OutfitCollageBO2 component (Zero duplication, zero visual difference).
 * - Instant local occasion filtering: All, Casual, Work, University, Evening, Formal.
 * - Instant local search filtering by outfit title, garment name, and color.
 * - Single-click removal with confirmation/toast notification.
 * - Direct 'Try This Look' action opening the Virtual Try-On modal.
 * - ZERO AI model calls, ZERO Qdrant queries, ZERO Groq/LLM tokens, ZERO Leffa calls.
 */

import React, { useMemo, useState } from 'react'
import {
  Bookmark,
  Briefcase,
  Calendar,
  GraduationCap,
  Heart,
  RefreshCw,
  Search,
  Shirt,
  Sparkles,
  Trash2,
  Wine,
} from 'lucide-react'
import { OutfitCollageBO2 } from './OutfitCollageBO2'
import type { FavoriteOutfitBO2 } from './favorites_types_bo2'
import type { GarmentItemBO2, OutfitItemBO2 } from './stylist_types_bo2'
import { photos } from './data'
import './SavedLooksPage_bo2.css'

interface SavedLooksPageProps {
  favorites: FavoriteOutfitBO2[]
  loading: boolean
  error: string | null
  onRemoveFavorite: (favoriteIdOrOutfitId: string) => Promise<void> | void
  onTryOn: (item: {
    name: string
    image: string
    details?: string
    outfit?: OutfitItemBO2
    garments?: GarmentItemBO2[]
  }) => void
  onNavigate: (route: 'stylist' | 'wardrobe' | 'saved') => void
  onRefresh?: () => void
}

const OCCASION_FILTERS = ['All', 'Casual', 'Work', 'University', 'Evening', 'Formal'] as const
type OccasionFilter = (typeof OCCASION_FILTERS)[number]

function getOccasionIcon(occasion: string) {
  const occ = occasion.toLowerCase()
  if (occ.includes('work')) return <Briefcase size={13} />
  if (occ.includes('univ') || occ.includes('school')) return <GraduationCap size={13} />
  if (occ.includes('evening') || occ.includes('dinner')) return <Wine size={13} />
  if (occ.includes('formal')) return <Sparkles size={13} />
  return <Shirt size={13} />
}

export function SavedLooksPage_bo2({
  favorites,
  loading,
  error,
  onRemoveFavorite,
  onTryOn,
  onNavigate,
  onRefresh,
}: SavedLooksPageProps) {
  const [selectedOccasion, setSelectedOccasion] = useState<OccasionFilter>('All')
  const [searchQuery, setSearchQuery] = useState<string>('')
  const [removingId, setRemovingId] = useState<string | null>(null)

  // Local filtering by occasion and search query
  const filteredFavorites = useMemo(() => {
    return favorites.filter((fav) => {
      // Occasion filter
      if (selectedOccasion !== 'All') {
        const occ = (fav.occasion || '').toLowerCase()
        const filter = selectedOccasion.toLowerCase()
        if (!occ.includes(filter)) {
          return false
        }
      }

      // Search query filter
      if (searchQuery.trim()) {
        const q = searchQuery.toLowerCase()
        const titleMatch = (fav.title || '').toLowerCase().includes(q)
        const occMatch = (fav.occasion || '').toLowerCase().includes(q)
        const garmentMatch = (fav.garments || []).some(
          (g) =>
            (g.name || '').toLowerCase().includes(q) ||
            (g.color || '').toLowerCase().includes(q) ||
            (g.category || '').toLowerCase().includes(q),
        )
        if (!titleMatch && !occMatch && !garmentMatch) {
          return false
        }
      }

      return true
    })
  }, [favorites, selectedOccasion, searchQuery])

  const handleRemove = async (fav: FavoriteOutfitBO2) => {
    setRemovingId(fav.id)
    try {
      await onRemoveFavorite(fav.id)
    } finally {
      setRemovingId(null)
    }
  }

  // Format distinct color summary for outfit card footer
  const getOutfitColorsSummary = (fav: FavoriteOutfitBO2): string => {
    const colors = Array.from(
      new Set(
        fav.garments
          .map((g) => g.color)
          .filter((c): c is string => Boolean(c && c !== 'Neutral')),
      ),
    )
    if (colors.length === 0) return 'Neutral Palette'
    if (colors.length === 1) return colors[0]
    return colors.slice(0, 2).join(' & ')
  }

  return (
    <div className="saved-looks-page">
      {/* 1. Fashion Editorial Header Banner */}
      <section className="saved-looks-banner">
        <div className="saved-looks-banner-left">
          <div className="saved-looks-banner-badge" aria-hidden="true">
            <Bookmark size={26} />
          </div>
          <div className="saved-looks-banner-titles">
            <h1>My Saved Looks</h1>
            <p>All your favorite outfits in one place</p>
          </div>
        </div>

        {/* Decorative Polaroid Illustration Accent */}
        <div className="saved-looks-banner-accent" aria-hidden="true">
          <div className="banner-polaroid">
            <img src={photos.pink} alt="" />
          </div>
          <div className="banner-polaroid">
            <img src={photos.trench} alt="" />
          </div>
          <Heart size={28} className="banner-heart-doodle" fill="currentColor" />
        </div>
      </section>

      {/* 2. Controls Section: Search & Occasion Filter Pills */}
      <section className="saved-looks-controls">
        <div className="saved-looks-search-bar">
          <label className="field" aria-label="Search your saved looks">
            <Search size={16} color="var(--taupe)" />
            <input
              type="text"
              placeholder="Search your saved looks..."
              value={searchQuery}
              onChange={(e) => setSearchQuery(e.target.value)}
            />
          </label>
        </div>

        <div className="saved-looks-filter-section">
          <h2 className="saved-looks-count-title">
            Saved Outfits ({filteredFavorites.length})
          </h2>

          <div className="saved-looks-chips" role="tablist" aria-label="Filter by occasion">
            {OCCASION_FILTERS.map((occ) => (
              <button
                key={occ}
                type="button"
                role="tab"
                aria-selected={selectedOccasion === occ}
                className={`saved-filter-chip ${selectedOccasion === occ ? 'active' : ''}`}
                onClick={() => setSelectedOccasion(occ)}
              >
                {occ}
              </button>
            ))}
          </div>
        </div>
      </section>

      {/* 3. Loading State */}
      {loading && (
        <div className="saved-looks-loading">
          <RefreshCw className="animate-spin" size={24} style={{ margin: '0 auto 12px' }} />
          <p>Loading your saved looks...</p>
        </div>
      )}

      {/* 4. Error State */}
      {!loading && error && (
        <div className="saved-looks-empty">
          <div className="saved-looks-empty-icon" style={{ background: '#fdf2f2', color: '#c0392b' }}>
            <Bookmark size={28} />
          </div>
          <h3>Failed to load saved looks</h3>
          <p>{error}</p>
          {onRefresh && (
            <button type="button" className="btn btn-outline" onClick={onRefresh}>
              <RefreshCw size={14} /> Retry
            </button>
          )}
        </div>
      )}

      {/* 5. Empty State: No Outfits Saved At All */}
      {!loading && !error && favorites.length === 0 && (
        <div className="saved-looks-empty">
          <div className="saved-looks-empty-icon">
            <Heart size={28} />
          </div>
          <h3>No saved looks yet</h3>
          <p>
            When your AI Stylist recommends an outfit you love, click the save heart to collect it
            here.
          </p>
          <button
            type="button"
            className="btn btn-primary"
            onClick={() => onNavigate('stylist')}
            style={{ margin: '0 auto' }}
          >
            <Sparkles size={16} /> Meet Your AI Stylist
          </button>
        </div>
      )}

      {/* 6. Empty State: Filter Returned Zero Results */}
      {!loading && !error && favorites.length > 0 && filteredFavorites.length === 0 && (
        <div className="saved-looks-empty">
          <div className="saved-looks-empty-icon">
            <Search size={28} />
          </div>
          <h3>No matching looks found</h3>
          <p>
            No saved outfits match &ldquo;{searchQuery || selectedOccasion}&rdquo;. Try another filter
            or clear your search.
          </p>
          <button
            type="button"
            className="btn btn-outline"
            onClick={() => {
              setSelectedOccasion('All')
              setSearchQuery('')
            }}
            style={{ margin: '0 auto' }}
          >
            Clear Filters
          </button>
        </div>
      )}

      {/* 7. Saved Outfits Responsive Grid (4 per row on desktop) */}
      {!loading && !error && filteredFavorites.length > 0 && (
        <div className="saved-looks-grid">
          {filteredFavorites.map((fav, index) => {
            // Adapt favorite data directly into OutfitItemBO2 structure expected by OutfitCollageBO2
            const outfitForCollage: OutfitItemBO2 = {
              rank: index + 1,
              outfit_id: fav.outfit_id,
              title: fav.title,
              occasion: fav.occasion,
              style_match_percent: fav.style_match_percent,
              scores: fav.scores,
              garments: fav.garments,
              explanation: fav.explanation,
              style_chips: fav.style_chips || [],
            }

            const heroImg =
              fav.garments.find((g) => g.image_url)?.image_url || photos.discover
            const garmentNames = fav.garments.map((g) => g.name).join(' · ')
            const isRemoving = removingId === fav.id

            return (
              <article key={fav.id} className="saved-outfit-card">
                {/* 2D Flat-Lay Collage Container */}
                <div className="saved-card-collage-wrap">
                  {/* Reused 2D Collage Component */}
                  <OutfitCollageBO2
                    outfit={outfitForCollage}
                    occasion={fav.occasion}
                    className="saved-look-collage"
                    onTryOn={() =>
                      onTryOn({
                        name: fav.title,
                        image: heroImg,
                        details: garmentNames,
                        outfit: outfitForCollage,
                        garments: fav.garments,
                      })
                    }
                  />

                  {/* Top-Right Heart Removal Button */}
                  <button
                    type="button"
                    className="saved-card-heart-btn"
                    title="Remove from favorites"
                    aria-label={`Remove ${fav.title} from favorites`}
                    disabled={isRemoving}
                    onClick={() => handleRemove(fav)}
                  >
                    <Heart size={16} fill="var(--burgundy)" color="var(--burgundy)" />
                  </button>
                </div>

                {/* Card Content & Metadata Footer */}
                <div className="saved-card-info">
                  <div className="saved-card-header-row">
                    <h3 className="saved-card-title" title={fav.title}>
                      {fav.title}
                    </h3>
                  </div>

                  <div className="saved-card-meta-row">
                    <div className="saved-card-meta-left">
                      {getOccasionIcon(fav.occasion)}
                      <span>
                        {fav.occasion} · {getOutfitColorsSummary(fav)}
                      </span>
                    </div>
                  </div>

                  {/* Quick Card Actions */}
                  <div className="saved-card-actions">
                    <button
                      type="button"
                      className="saved-card-try-btn"
                      onClick={() =>
                        onTryOn({
                          name: fav.title,
                          image: heroImg,
                          details: garmentNames,
                          outfit: outfitForCollage,
                          garments: fav.garments,
                        })
                      }
                    >
                      <Shirt size={14} /> Try On
                    </button>

                    <button
                      type="button"
                      className="saved-card-remove-btn"
                      title="Remove"
                      aria-label="Remove outfit"
                      disabled={isRemoving}
                      onClick={() => handleRemove(fav)}
                    >
                      <Trash2 size={14} />
                    </button>
                  </div>
                </div>
              </article>
            )
          })}
        </div>
      )}
    </div>
  )
}

export default SavedLooksPage_bo2

