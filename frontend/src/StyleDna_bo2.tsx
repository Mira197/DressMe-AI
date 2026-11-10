/**
 * BO2 Phase 4 — Premium Style DNA Editor Component.
 *
 * Displays a read-only Style DNA summary and opens a full-screen, multi-section
 * personalization workspace (modal) with:
 *   1. My Style     — fashion archetype cards (multi-select)
 *   2. Colors       — favorite & excluded color swatches
 *   3. Lifestyle    — single-select lifestyle context
 *   4. Body & Fit   — body shape, height, preferred fit (optional)
 *   5. Personal     — hair color, gender, season, notes
 *
 * Save → PUT /api/bo2/profile → cache invalidated → recommendations reloaded.
 * Cancel → edits discarded, no save.
 * Reset to Defaults → confirmation required, saves default profile.
 *
 * Design: DressMe premium aesthetic (deep burgundy, warm ivory, blush pink,
 *         Cormorant Garamond + Inter typography, soft shadows, editorial spacing).
 */

import { useState, useCallback } from 'react'
import {
  Ban,
  CalendarDays,
  Check,
  ChevronRight,
  Dna,
  Edit2,
  Heart,
  Info,
  Leaf,
  Palette,
  RotateCcw,
  Ruler,
  Save,
  Shirt,
  Sliders,
  Sparkles,
  SquarePen,
  Target,
  UserRound,
  UsersRound,
  X,
} from 'lucide-react'
import { photos } from './data'
import type { ProfileUpdatePayloadBO2, UserProfileBO2 } from './stylist_types_bo2'
import './StyleDNAVisuals_bo2.css'

// ── Design tokens ────────────────────────────────────────────────────────────

const S = {
  burgundy: '#790d35',
  wine: '#411a2b',
  blush: '#f9e3e5',
  ivory: '#fff9f5',
  surface: '#ffffff',
  border: '#eedfe2',
  taupe: '#7a686c',
  rose: '#c98193',
  green: '#3e7c63',
  shadow: '0 12px 34px rgba(65,26,43,.10)',
  radius: '18px',
}

// ── Style DNA archetypes ──────────────────────────────────────────────────────

const STYLE_ARCHETYPES = [
  { id: 'Minimal', label: 'Minimalist', desc: 'Clean lines, quiet luxury', image: photos.neutral },
  { id: 'Casual chic', label: 'Casual Chic', desc: 'Effortlessly put-together', image: photos.cozy },
  { id: 'Elegant', label: 'Elegant', desc: 'Refined sophistication', image: photos.blazerModel },
  { id: 'Streetwear', label: 'Streetwear', desc: 'Urban, bold, expressive', image: photos.paris },
  { id: 'Sporty', label: 'Sporty / Athleisure', desc: 'Active & versatile', image: photos.discover },
  { id: 'Classic', label: 'Classic', desc: 'Timeless, never overdone', image: photos.flatlay },
  { id: 'Bohemian', label: 'Bohemian', desc: 'Free-spirited & textural', image: photos.pink },
  { id: 'Relaxed', label: 'Relaxed', desc: 'Loose, soft, comfortable', image: photos.trench },
]

// ── Color palette ─────────────────────────────────────────────────────────────

const ALL_COLORS = [
  { name: 'Beige', hex: '#D4B895' },
  { name: 'White', hex: '#F5F5F5' },
  { name: 'Navy Blue', hex: '#1B2A4A' },
  { name: 'Black', hex: '#1C1C1C' },
  { name: 'Cream', hex: '#F3E4CC' },
  { name: 'Grey', hex: '#9E9E9E' },
  { name: 'Blue', hex: '#4A76A8' },
  { name: 'Brown', hex: '#7B5230' },
  { name: 'Taupe', hex: '#8B7D77' },
  { name: 'Olive', hex: '#708238' },
  { name: 'Camel', hex: '#C19A6B' },
  { name: 'Rust', hex: '#B7410E' },
  { name: 'Terracotta', hex: '#C9593A' },
  { name: 'Pink', hex: '#E06287' },
  { name: 'Blush', hex: '#F4A7B9' },
  { name: 'Mauve', hex: '#9E697C' },
  { name: 'Coral', hex: '#E07A5F' },
  { name: 'Forest Green', hex: '#2D5A27' },
  { name: 'Burgundy', hex: '#800020' },
  { name: 'Neon', hex: '#39FF14' },
  { name: 'Yellow', hex: '#FFD700' },
  { name: 'Orange', hex: '#FF6F00' },
  { name: 'Magenta', hex: '#D80073' },
  { name: 'Purple', hex: '#800080' },
  { name: 'Red', hex: '#CC2222' },
]

// ── Pattern options (Phase 6.2 — Catalog V3 Taxonomy Alignment) ───────────────

const PATTERN_OPTIONS = [
  {
    id: 'Floral',
    label: 'Floral',
    desc: 'Botanical, botanical prints & blooms',
    image: '/images/patterns_bo2/floral.jfif',
  },
  {
    id: 'Striped',
    label: 'Striped',
    desc: 'Linear stripes, pinstripes & bands',
    image: '/images/patterns_bo2/striped.jfif',
  },
  {
    id: 'Plaid',
    label: 'Plaid',
    desc: 'Checks, tartan & houndstooth',
    image: '/images/patterns_bo2/plaid.jfif',
  },
  {
    id: 'Graphic',
    label: 'Graphic',
    desc: 'Artistic prints, logos & bold motifs',
    image: '/images/patterns_bo2/graphic.jfif',
  },
  {
    id: 'Textured',
    label: 'Textured',
    desc: 'Knits, waffle weave, ribbing & grains',
    image: '/images/patterns_bo2/textured.jfif',
  },
  {
    id: 'Animal Print',
    label: 'Animal Print',
    desc: 'Leopard, zebra & wild animal motifs',
    image: '/images/patterns_bo2/animal-print.jfif',
  },
]

const PATTERN_PREFERENCE_MODES = [
  {
    id: 'No preference',
    label: 'No Preference',
    desc: 'Both clean solids and patterned garments are curated with balanced styling.',
  },
  {
    id: 'I like patterns',
    label: 'I Like Patterns',
    desc: 'Receive a boost for tasteful statement prints paired with solid essentials.',
  },
  {
    id: 'I prefer no patterns',
    label: 'I Prefer No Patterns',
    desc: 'Strongly prioritize clean solid/plain garments and avoid printed pieces.',
  },
]

const SEASONS = ['Fall', 'Winter', 'Spring', 'Summer']
const OCCASIONS = ['University', 'Work', 'Casual', 'Evening']

// ── BO2 Visual Assets ─────────────────────────────────────────────────────────

const SEASON_CARDS_BO2 = [
  { id: 'Fall', label: 'Fall', image: '/images/style_dna_bo2/season_fall_bo2.jpg' },
  { id: 'Winter', label: 'Winter', image: '/images/style_dna_bo2/season_winter_bo2.jpg' },
  { id: 'Spring', label: 'Spring', image: '/images/style_dna_bo2/season_spring_bo2.jpg' },
  { id: 'Summer', label: 'Summer', image: '/images/style_dna_bo2/season_summer_bo2.jpg' },
] as const

const OCCASION_CARDS_BO2 = [
  { id: 'University', label: 'University', image: '/images/style_dna_bo2/occasion_university_bo2.jpg' },
  { id: 'Work', label: 'Work', image: '/images/style_dna_bo2/occasion_work_bo2.jpg' },
  { id: 'Casual', label: 'Casual', image: '/images/style_dna_bo2/occasion_casual_bo2.jpg' },
  { id: 'Evening', label: 'Evening', image: '/images/style_dna_bo2/occasion_evening_bo2.jpg' },
] as const

const GENDERS = ['Women', 'Men', 'Unisex']

const GENDER_OPTIONS_BO2 = [
  { id: 'Women', label: 'Women', image: '/images/style_dna_bo2/gender_women_bo2.png' },
  { id: 'Men', label: 'Men', image: '/images/style_dna_bo2/gender_men_bo2.png' },
  { id: 'Unisex', label: 'Unisex', image: '/images/style_dna_bo2/gender_unisex_bo2.png' },
] as const

const LIFESTYLE_HERO_IMAGE_BO2 = '/images/style_dna_bo2/lifestyle_hero_bo2.jpg'

const LIFESTYLES = [
  {
    id: 'School Student',
    desc: 'Casual everyday fits, easy layers',
    image: '/images/style_dna_bo2/lifestyle_school_bo2.jpg',
  },
  {
    id: 'University Student',
    desc: 'Smart-casual, campus-to-social looks',
    image: '/images/style_dna_bo2/lifestyle_university_bo2.jpg',
  },
  {
    id: 'Casual Workplace',
    desc: 'Business-casual office attire',
    image: '/images/style_dna_bo2/lifestyle_casual_work_bo2.jpg',
  },
  {
    id: 'Formal Workplace',
    desc: 'Polished, elevated professional looks',
    image: '/images/style_dna_bo2/lifestyle_formal_work_bo2.jpg',
  },
  {
    id: 'Stay at Home',
    desc: 'Comfortable, relaxed everyday wear',
    image: '/images/style_dna_bo2/lifestyle_home_bo2.jpg',
  },
  {
    id: 'Other',
    desc: 'Flexible across all contexts',
    image: null,
  },
]
const BODY_SHAPES = ['Not Sure', 'Hourglass', 'Pear', 'Inverted Triangle', 'Rectangle', 'Apple']
const FITS = ['Fitted', 'Regular', 'Relaxed', 'Oversized']
const HAIR_COLORS = [
  { id: 'Blonde', hex: '#F5DEB3' },
  { id: 'Brown', hex: '#8B4513' },
  { id: 'Dark Brown / Black', hex: '#2C1810' },
  { id: 'Red / Auburn', hex: '#8B2500' },
  { id: 'Grey / Silver', hex: '#C0C0C0' },
  { id: 'Other', hex: '#9E9E9E' },
  { id: 'Prefer Not to Say', hex: '#EEDFE2' },
]

// ── Shared UI primitives ──────────────────────────────────────────────────────

function SectionNav({
  sections,
  active,
  onSelect,
}: {
  sections: {
    id: string
    label: string
    icon?: React.ComponentType<{ size?: number | string; style?: React.CSSProperties }>
  }[]
  active: string
  onSelect: (id: string) => void
}) {
  return (
    <nav
      style={{
        display: 'flex',
        gap: '6px',
        borderBottom: `1px solid ${S.border}`,
        marginBottom: '20px',
        overflowX: 'auto',
        paddingBottom: '0',
        flexShrink: 0,
      }}
    >
      {sections.map((s) => {
        const isActive = active === s.id
        const IconComponent = s.icon
        return (
          <button
            key={s.id}
            type="button"
            onClick={() => onSelect(s.id)}
            style={{
              border: 'none',
              borderBottom: isActive ? `2.5px solid ${S.burgundy}` : '2.5px solid transparent',
              background: 'transparent',
              padding: '10px 14px',
              fontSize: '0.78rem',
              fontWeight: isActive ? 700 : 500,
              color: isActive ? S.burgundy : S.taupe,
              cursor: 'pointer',
              whiteSpace: 'nowrap',
              transition: 'all 0.15s ease',
              marginBottom: '-1px',
              display: 'inline-flex',
              alignItems: 'center',
              gap: '7px',
            }}
          >
            {IconComponent && (
              <IconComponent
                size={14}
                style={{
                  flexShrink: 0,
                  color: isActive ? S.burgundy : S.taupe,
                  transition: 'color 0.15s ease',
                }}
              />
            )}
            <span>{s.label}</span>
          </button>
        )
      })}
    </nav>
  )
}

function Chip({
  label,
  selected,
  onClick,
  danger = false,
}: {
  label: string
  selected: boolean
  onClick: () => void
  danger?: boolean
}) {
  return (
    <button
      type="button"
      onClick={onClick}
      style={{
        border: `1px solid ${selected ? (danger ? '#cc2222' : S.burgundy) : S.border}`,
        borderRadius: '999px',
        background: selected ? (danger ? '#fff0f0' : S.blush) : S.surface,
        color: selected ? (danger ? '#cc2222' : S.burgundy) : S.taupe,
        padding: '7px 14px',
        fontSize: '0.77rem',
        fontWeight: selected ? 600 : 400,
        cursor: 'pointer',
        transition: 'all 0.15s ease',
        display: 'flex',
        alignItems: 'center',
        gap: '5px',
      }}
    >
      {selected && <Check size={11} strokeWidth={2.5} />}
      {label}
    </button>
  )
}

// ── Section: My Style ─────────────────────────────────────────────────────────

function MyStyleSection({
  selected,
  onToggle,
}: {
  selected: string[]
  onToggle: (id: string) => void
}) {
  return (
    <div>
      <p style={{ color: S.taupe, fontSize: '0.82rem', marginBottom: '16px' }}>
        Select one or more style archetypes that feel like you. These guide the visual aesthetic of your outfit recommendations.
      </p>
      <div
        style={{
          display: 'grid',
          gridTemplateColumns: 'repeat(auto-fill, minmax(140px, 1fr))',
          gap: '10px',
        }}
      >
        {STYLE_ARCHETYPES.map((arch) => {
          const isSelected = selected.includes(arch.id)
          return (
            <button
              key={arch.id}
              type="button"
              onClick={() => onToggle(arch.id)}
              style={{
                border: `2px solid ${isSelected ? S.burgundy : S.border}`,
                borderRadius: '14px',
                background: isSelected ? S.blush : S.surface,
                padding: 0,
                cursor: 'pointer',
                overflow: 'hidden',
                transition: 'all 0.18s ease',
                textAlign: 'left',
                boxShadow: isSelected ? `0 4px 14px rgba(121,13,53,0.15)` : 'none',
              }}
            >
              <div style={{ position: 'relative', height: '90px', overflow: 'hidden' }}>
                <img
                  src={arch.image}
                  alt={arch.label}
                  style={{ width: '100%', height: '100%', objectFit: 'cover', transition: 'transform 0.3s ease' }}
                />
                {isSelected && (
                  <div
                    style={{
                      position: 'absolute',
                      top: '7px',
                      right: '7px',
                      width: '22px',
                      height: '22px',
                      borderRadius: '50%',
                      background: S.burgundy,
                      display: 'grid',
                      placeItems: 'center',
                    }}
                  >
                    <Check size={12} color="white" strokeWidth={2.5} />
                  </div>
                )}
              </div>
              <div style={{ padding: '9px 10px 10px' }}>
                <strong style={{ display: 'block', fontSize: '0.78rem', color: isSelected ? S.burgundy : S.wine }}>
                  {arch.label}
                </strong>
                <small style={{ color: S.taupe, fontSize: '0.68rem' }}>{arch.desc}</small>
              </div>
            </button>
          )
        })}
      </div>
    </div>
  )
}

// ── Section: Colors & Palette ─────────────────────────────────────────────────

function ColorsSection({
  preferredColors,
  dislikedColors,
  season,
  occasions,
  onTogglePreferred,
  onToggleDisliked,
  onSetSeason,
  onToggleOccasion,
  conflictColors,
}: {
  preferredColors: string[]
  dislikedColors: string[]
  season: string
  occasions: string[]
  onTogglePreferred: (name: string) => void
  onToggleDisliked: (name: string) => void
  onSetSeason: (s: string) => void
  onToggleOccasion: (occ: string) => void
  conflictColors: string[]
}) {
  return (
    <div style={{ display: 'grid', gap: '16px' }}>
      {conflictColors.length > 0 && (
        <div
          style={{
            background: '#fff0f0',
            border: '1px solid #f5c2c2',
            borderRadius: '12px',
            padding: '10px 14px',
            fontSize: '0.75rem',
            color: '#8b1e1e',
            display: 'flex',
            alignItems: 'center',
            gap: '8px',
          }}
        >
          <X size={14} style={{ flexShrink: 0 }} />
          <span>
            These colors appear in both lists — please resolve the conflict before saving:{' '}
            <strong>{conflictColors.join(', ')}</strong>
          </span>
        </div>
      )}

      <div className="dna-colors-layout-bo2">
        {/* Left column: Favorite Colors + Excluded Colors */}
        <div className="dna-colors-card-bo2">
          {/* Favorite Colors */}
          <div>
            <div className="dna-section-header-bo2">
              <Palette size={16} className="dna-section-icon-bo2" />
              <h3>Favorite Colors</h3>
            </div>
            <div className="dna-swatches-grid-bo2">
              {ALL_COLORS.map((c) => {
                const isPreferred = preferredColors.includes(c.name)
                const isDisliked = dislikedColors.includes(c.name)
                const conflict = conflictColors.includes(c.name)
                return (
                  <button
                    key={`pref-${c.name}`}
                    type="button"
                    onClick={() => !isDisliked && onTogglePreferred(c.name)}
                    title={isDisliked ? `${c.name} is in your excluded list` : c.name}
                    aria-pressed={isPreferred}
                    aria-label={`Favorite color: ${c.name}`}
                    className={`dna-swatch-button-bo2 ${isPreferred ? 'is-selected' : ''} ${
                      conflict ? 'is-conflict' : ''
                    } ${isDisliked ? 'is-disabled' : ''}`}
                  >
                    {isPreferred && (
                      <span className="dna-swatch-badge-bo2">
                        <Check size={9} strokeWidth={3} />
                      </span>
                    )}
                    <span
                      className="dna-swatch-circle-bo2"
                      style={{ background: c.hex }}
                    />
                    <span className="dna-swatch-label-bo2">{c.name}</span>
                  </button>
                )
              })}
            </div>
          </div>

          <div className="dna-section-divider-bo2" />

          {/* Excluded Colors (Never Recommended) */}
          <div>
            <div className="dna-section-header-bo2 dna-section-header-danger-bo2">
              <Ban size={16} className="dna-section-icon-danger-bo2" />
              <h3>Excluded Colors (Never Recommended)</h3>
            </div>
            <div className="dna-swatches-grid-bo2">
              {ALL_COLORS.map((c) => {
                const isDisliked = dislikedColors.includes(c.name)
                const isPreferred = preferredColors.includes(c.name)
                const conflict = conflictColors.includes(c.name)
                return (
                  <button
                    key={`dis-${c.name}`}
                    type="button"
                    onClick={() => !isPreferred && onToggleDisliked(c.name)}
                    title={isPreferred ? `${c.name} is in your favorites` : c.name}
                    aria-pressed={isDisliked}
                    aria-label={`Excluded color: ${c.name}`}
                    className={`dna-swatch-button-bo2 ${isDisliked ? 'is-selected-danger' : ''} ${
                      conflict ? 'is-conflict' : ''
                    } ${isPreferred ? 'is-disabled' : ''}`}
                  >
                    {isDisliked && (
                      <span className="dna-swatch-badge-bo2 dna-swatch-badge-danger-bo2">
                        <Check size={9} strokeWidth={3} />
                      </span>
                    )}
                    <span
                      className="dna-swatch-circle-bo2"
                      style={{ background: c.hex }}
                    />
                    <span className="dna-swatch-label-bo2">{c.name}</span>
                  </button>
                )
              })}
            </div>
          </div>
        </div>

        {/* Right column: Active Season + Preferred Occasions */}
        <div className="dna-right-column-bo2">
          {/* Active Season */}
          <div className="dna-colors-card-bo2">
            <div className="dna-section-header-bo2">
              <Leaf size={16} className="dna-section-icon-bo2" />
              <h3>Active Season</h3>
            </div>
            <div className="dna-season-grid-bo2">
              {SEASON_CARDS_BO2.map((s) => {
                const isSelected = season === s.id
                return (
                  <button
                    key={s.id}
                    type="button"
                    onClick={() => onSetSeason(s.id)}
                    aria-pressed={isSelected}
                    aria-label={`Season: ${s.label}`}
                    className={`dna-image-card-bo2 ${isSelected ? 'is-selected' : ''}`}
                  >
                    <div className="dna-card-image-box-bo2">
                      <img src={s.image} alt={s.label} loading="lazy" />
                      {isSelected && (
                        <div className="dna-card-check-badge-bo2">
                          <Check size={11} strokeWidth={3} />
                        </div>
                      )}
                    </div>
                    <span className="dna-card-title-bo2">{s.label}</span>
                  </button>
                )
              })}
            </div>
          </div>

          {/* Preferred Occasions */}
          <div className="dna-colors-card-bo2">
            <div className="dna-section-header-bo2">
              <CalendarDays size={16} className="dna-section-icon-bo2" />
              <h3>Preferred Occasions</h3>
            </div>
            <div className="dna-occasion-grid-bo2">
              {OCCASION_CARDS_BO2.map((occ) => {
                const isSelected = occasions.includes(occ.id)
                return (
                  <button
                    key={occ.id}
                    type="button"
                    onClick={() => onToggleOccasion(occ.id)}
                    aria-pressed={isSelected}
                    aria-label={`Occasion: ${occ.label}`}
                    className={`dna-image-card-bo2 ${isSelected ? 'is-selected' : ''}`}
                  >
                    <div className="dna-card-image-box-bo2">
                      <img src={occ.image} alt={occ.label} loading="lazy" />
                      {isSelected && (
                        <div className="dna-card-check-badge-bo2">
                          <Check size={11} strokeWidth={3} />
                        </div>
                      )}
                    </div>
                    <span className="dna-card-title-bo2">{occ.label}</span>
                  </button>
                )
              })}
            </div>
          </div>
        </div>
      </div>
    </div>
  )
}

// ── Section: Patterns & Prints (Phase 6.2) ────────────────────────────────────

function PatternsSection({
  preference,
  preferredPatterns,
  onSelectPreference,
  onTogglePattern,
}: {
  preference: string
  preferredPatterns: string[]
  onSelectPreference: (mode: string) => void
  onTogglePattern: (patternId: string) => void
}) {
  return (
    <div style={{ display: 'grid', gap: '22px' }}>
      <div>
        <p style={{ color: S.taupe, fontSize: '0.82rem', marginBottom: '14px' }}>
          Personalize whether outfit recommendations feature statement prints, clean solid garments, or a natural mix of both.
        </p>

        <strong style={{ display: 'block', fontSize: '0.8rem', color: S.burgundy, marginBottom: '10px' }}>
          Pattern Preference Mode
        </strong>
        <div style={{ display: 'grid', gap: '8px' }}>
          {PATTERN_PREFERENCE_MODES.map((mode) => {
            const isSelected = preference === mode.id
            return (
              <button
                key={mode.id}
                type="button"
                onClick={() => onSelectPreference(mode.id)}
                style={{
                  display: 'flex',
                  alignItems: 'center',
                  justifyContent: 'space-between',
                  border: `1.5px solid ${isSelected ? S.burgundy : S.border}`,
                  borderRadius: '12px',
                  background: isSelected ? S.blush : S.surface,
                  padding: '12px 16px',
                  cursor: 'pointer',
                  transition: 'all 0.15s ease',
                  textAlign: 'left',
                }}
              >
                <div>
                  <strong
                    style={{
                      display: 'block',
                      fontSize: '0.82rem',
                      color: isSelected ? S.burgundy : S.wine,
                    }}
                  >
                    {mode.label}
                  </strong>
                  <small style={{ color: S.taupe, fontSize: '0.72rem' }}>{mode.desc}</small>
                </div>
                {isSelected && (
                  <div
                    style={{
                      width: '20px',
                      height: '20px',
                      borderRadius: '50%',
                      background: S.burgundy,
                      display: 'grid',
                      placeItems: 'center',
                      flexShrink: 0,
                      marginLeft: '12px',
                    }}
                  >
                    <Check size={11} color="white" strokeWidth={2.8} />
                  </div>
                )}
              </button>
            )
          })}
        </div>
      </div>

      {preference === 'I like patterns' && (
        <div style={{ borderTop: `1px solid ${S.border}`, paddingTop: '18px' }}>
          <div style={{ marginBottom: '14px' }}>
            <strong style={{ display: 'block', fontSize: '0.84rem', color: S.burgundy, marginBottom: '4px' }}>
              Favorite Pattern Types (Optional)
            </strong>
            <p style={{ color: S.taupe, fontSize: '0.74rem', margin: 0 }}>
              Select specific prints you enjoy wearing. Selected patterns receive a tailored personalization boost.
            </p>
          </div>

          <div
            style={{
              display: 'grid',
              gridTemplateColumns: 'repeat(auto-fill, minmax(120px, 1fr))',
              gap: '12px',
            }}
          >
            {PATTERN_OPTIONS.map((pat) => {
              const isSelected = preferredPatterns.includes(pat.id)
              return (
                <button
                  key={pat.id}
                  type="button"
                  onClick={() => onTogglePattern(pat.id)}
                  aria-pressed={isSelected}
                  aria-label={`${pat.label}: ${pat.desc}`}
                  style={{
                    display: 'flex',
                    flexDirection: 'column',
                    alignItems: 'center',
                    gap: '8px',
                    border: `1.5px solid ${isSelected ? S.burgundy : S.border}`,
                    borderRadius: '14px',
                    background: isSelected ? S.blush : S.surface,
                    padding: '14px 10px 12px',
                    cursor: 'pointer',
                    transition: 'all 0.18s ease',
                    textAlign: 'center',
                    boxShadow: isSelected
                      ? '0 4px 14px rgba(121, 13, 53, 0.12)'
                      : '0 1px 3px rgba(0, 0, 0, 0.02)',
                    outline: 'none',
                    height: '100%',
                  }}
                  onMouseEnter={(e) => {
                    if (!isSelected) {
                      e.currentTarget.style.borderColor = S.rose
                      e.currentTarget.style.transform = 'translateY(-2px)'
                      e.currentTarget.style.boxShadow = '0 4px 12px rgba(65, 26, 43, 0.08)'
                    }
                  }}
                  onMouseLeave={(e) => {
                    if (!isSelected) {
                      e.currentTarget.style.borderColor = S.border
                      e.currentTarget.style.transform = 'translateY(0)'
                      e.currentTarget.style.boxShadow = '0 1px 3px rgba(0, 0, 0, 0.02)'
                    }
                  }}
                >
                  <div
                    style={{
                      width: '62px',
                      height: '62px',
                      borderRadius: '50%',
                      overflow: 'hidden',
                      display: 'flex',
                      alignItems: 'center',
                      justifyContent: 'center',
                      background: '#f2eae5',
                      boxShadow: isSelected
                        ? '0 2px 8px rgba(121, 13, 53, 0.16)'
                        : '0 2px 6px rgba(0, 0, 0, 0.08)',
                      border: isSelected
                        ? '1px solid rgba(121, 13, 53, 0.22)'
                        : '1px solid rgba(0, 0, 0, 0.06)',
                      flexShrink: 0,
                      transition: 'all 0.18s ease',
                    }}
                  >
                    <img
                      src={pat.image}
                      alt={pat.label}
                      loading="lazy"
                      style={{
                        width: '100%',
                        height: '100%',
                        objectFit: 'cover',
                        objectPosition: 'center',
                        display: 'block',
                      }}
                    />
                  </div>
                  <strong
                    style={{
                      fontSize: '0.8rem',
                      fontWeight: 700,
                      color: isSelected ? S.burgundy : S.wine,
                      marginTop: '2px',
                      lineHeight: 1.2,
                    }}
                  >
                    {pat.label}
                  </strong>
                  <small
                    style={{
                      fontSize: '0.67rem',
                      color: S.taupe,
                      lineHeight: 1.25,
                      marginTop: '2px',
                    }}
                  >
                    {pat.desc}
                  </small>
                </button>
              )
            })}
          </div>
        </div>
      )}

      {preference === 'I prefer no patterns' && (
        <div
          style={{
            background: '#fcf8f5',
            border: `1px dashed ${S.border}`,
            borderRadius: '12px',
            padding: '12px 16px',
            fontSize: '0.75rem',
            color: S.taupe,
            display: 'flex',
            alignItems: 'center',
            gap: '10px',
          }}
        >
          <Info size={16} color={S.burgundy} style={{ flexShrink: 0 }} />
          <span>
            Clean solids mode is active. Solid and monochromatic textured garments will be strongly prioritized over prints across all recommendations.
          </span>
        </div>
      )}
    </div>
  )
}

// ── Section: Lifestyle ────────────────────────────────────────────────────────

function LifestyleSection({
  lifestyle,
  onSelect,
}: {
  lifestyle: string
  onSelect: (l: string) => void
}) {
  return (
    <div className="dna-lifestyle-layout-bo2">
      {/* Left Column: Hero Editorial Image + Heading + Preserved Explanation */}
      <div className="dna-lifestyle-left-col-bo2">
        <div className="dna-lifestyle-hero-box-bo2">
          <img
            src={LIFESTYLE_HERO_IMAGE_BO2}
            alt="Lifestyle personalization editorial illustration"
            loading="lazy"
          />
        </div>
        <h3 className="dna-lifestyle-heading-bo2">Your Lifestyle Preferences</h3>
        <p className="dna-lifestyle-explanation-bo2">
          Your lifestyle shapes which occasion types get a relevance boost in the recommendation engine.
          For example, "University Student" subtly lifts University and Casual outfit scores.
        </p>
      </div>

      {/* Right Column: Subheader Banner + 3x2 Responsive Card Grid */}
      <div className="dna-lifestyle-right-col-bo2">
        <div className="dna-lifestyle-banner-bo2">
          <Target size={17} className="dna-lifestyle-banner-icon-bo2" />
          <span>Select all that apply</span>
        </div>

        <div className="dna-lifestyle-grid-bo2">
          {LIFESTYLES.map((l) => {
            const isSelected = lifestyle === l.id
            return (
              <button
                key={l.id}
                type="button"
                className={`dna-lifestyle-card-bo2 ${isSelected ? 'is-selected' : ''}`}
                onClick={() => onSelect(l.id)}
                aria-pressed={isSelected}
              >
                <div
                  className={`dna-lifestyle-image-box-bo2 ${
                    !l.image ? 'dna-lifestyle-other-box-bo2' : ''
                  }`}
                >
                  {l.image ? (
                    <img src={l.image} alt={l.id} loading="lazy" />
                  ) : (
                    <div className="dna-lifestyle-other-art-bo2" aria-hidden="true">
                      <span className="dna-lifestyle-other-dot-bo2" />
                      <span className="dna-lifestyle-other-dot-bo2" />
                      <span className="dna-lifestyle-other-dot-bo2" />
                    </div>
                  )}
                  <div className="dna-lifestyle-badge-bo2">
                    {isSelected && <Check size={12} color="#ffffff" strokeWidth={2.8} />}
                  </div>
                </div>

                <div className="dna-lifestyle-card-body-bo2">
                  <strong className="dna-lifestyle-card-title-bo2">{l.id}</strong>
                  <small className="dna-lifestyle-card-desc-bo2">{l.desc}</small>
                </div>
              </button>
            )
          })}
        </div>
      </div>
    </div>
  )
}

// ── Section: Body & Fit ───────────────────────────────────────────────────────

function BodyFitSection({
  bodyShape,
  heightCm,
  preferredFit,
  onSetBodyShape,
  onSetHeight,
  onSetFit,
}: {
  bodyShape: string | null
  heightCm: number | null
  preferredFit: string | null
  onSetBodyShape: (s: string | null) => void
  onSetHeight: (h: number | null) => void
  onSetFit: (f: string | null) => void
}) {
  const handleHeightChange = (e: React.ChangeEvent<HTMLInputElement>) => {
    const val = e.target.value === '' ? null : parseInt(e.target.value, 10)
    if (val === null || (val >= 100 && val <= 220)) {
      onSetHeight(val)
    }
  }

  return (
    <div style={{ display: 'grid', gap: '24px' }}>
      <div
        style={{
          background: '#f2f7f4',
          border: '1px solid #c2e0cf',
          borderRadius: '10px',
          padding: '10px 13px',
          fontSize: '0.75rem',
          color: '#1a5c32',
          display: 'flex',
          gap: '8px',
        }}
      >
        <Info size={14} style={{ flexShrink: 0, marginTop: '2px' }} />
        <span>
          Body shape, height, and fit preference are stored for future personalization. They do not currently affect
          recommendation scoring — garment-level fit metadata is not yet available in the catalog.
        </span>
      </div>

      <div>
        <strong style={{ display: 'block', fontSize: '0.8rem', color: S.burgundy, marginBottom: '12px' }}>
          Body Shape <span style={{ color: S.taupe, fontWeight: 400 }}>(optional)</span>
        </strong>
        <div style={{ display: 'flex', flexWrap: 'wrap', gap: '8px' }}>
          {BODY_SHAPES.map((shape) => (
            <Chip
              key={shape}
              label={shape}
              selected={bodyShape === shape}
              onClick={() => onSetBodyShape(bodyShape === shape ? null : shape)}
            />
          ))}
        </div>
      </div>

      <div style={{ display: 'grid', gridTemplateColumns: '1fr 1fr', gap: '20px' }}>
        <div>
          <strong style={{ display: 'block', fontSize: '0.8rem', color: S.burgundy, marginBottom: '10px' }}>
            Height <span style={{ color: S.taupe, fontWeight: 400 }}>(cm, optional)</span>
          </strong>
          <input
            type="number"
            min={100}
            max={220}
            placeholder="e.g. 165"
            value={heightCm ?? ''}
            onChange={handleHeightChange}
            style={{
              width: '100%',
              minHeight: '44px',
              border: `1px solid ${S.border}`,
              borderRadius: '11px',
              background: S.surface,
              padding: '0 12px',
              color: S.wine,
              fontSize: '0.88rem',
              outline: 'none',
            }}
          />
        </div>

        <div>
          <strong style={{ display: 'block', fontSize: '0.8rem', color: S.burgundy, marginBottom: '10px' }}>
            Preferred Fit <span style={{ color: S.taupe, fontWeight: 400 }}>(optional)</span>
          </strong>
          <div style={{ display: 'flex', gap: '6px', flexWrap: 'wrap' }}>
            {FITS.map((fit) => (
              <Chip
                key={fit}
                label={fit}
                selected={preferredFit === fit}
                onClick={() => onSetFit(preferredFit === fit ? null : fit)}
              />
            ))}
          </div>
        </div>
      </div>
    </div>
  )
}

// ── Section: Personal Details (Phase BO2 Redesign) ────────────────────────────

function StylistNotesDecoBO2() {
  return (
    <div className="dna-stylist-notes-deco-bo2" aria-hidden="true">
      <svg
        width="34"
        height="34"
        viewBox="0 0 34 34"
        fill="none"
        xmlns="http://www.w3.org/2000/svg"
        className="dna-notes-deco-svg-bo2"
      >
        {/* Top-left small 4-point sparkle */}
        <path
          d="M7 4C7 5.6 5.6 7 4 7C5.6 7 7 8.4 7 10C7 8.4 8.4 7 10 7C8.4 7 7 5.6 7 4Z"
          fill="#d48296"
        />
        {/* Bottom-right tiny 4-point sparkle */}
        <path
          d="M29 20C29 21.2 28 22.2 26.8 22.2C28 22.2 29 23.2 29 24.4C29 23.2 30 22.2 31.2 22.2C30 22.2 29 21.2 29 20Z"
          fill="#d48296"
        />
        {/* Stylist pencil tilted down-left */}
        <g transform="translate(17, 17) rotate(45) translate(-17, -17)">
          {/* Eraser */}
          <path
            d="M13.5 4C13.5 2.6 14.6 1.5 16 1.5H18C19.4 1.5 20.5 2.6 20.5 4V6.5H13.5V4Z"
            fill="#e29cae"
            stroke="#c46d84"
            strokeWidth="1.2"
          />
          {/* Ferrule / collar */}
          <rect x="13.5" y="6.5" width="7" height="3" fill="#eedfe2" stroke="#c46d84" strokeWidth="1.2" />
          {/* Body */}
          <rect x="13.5" y="9.5" width="7" height="15" rx="1" fill="#fcebed" stroke="#c46d84" strokeWidth="1.2" />
          {/* Sharpened tip */}
          <path d="M13.5 24.5L17 31.5L20.5 24.5H13.5Z" fill="#f4d2db" stroke="#c46d84" strokeWidth="1.2" />
          {/* Lead */}
          <path d="M15.8 29.1L17 31.5L18.2 29.1H15.8Z" fill="#790d35" />
        </g>
      </svg>
    </div>
  )
}

function PersonalSection({
  gender,
  notes,
  onSetGender,
  onSetNotes,
}: {
  gender: string
  notes: string
  onSetGender: (g: string) => void
  onSetNotes: (n: string) => void
  hairColor?: string | null
  onSetHairColor?: (h: string | null) => void
}) {
  return (
    <div className="dna-personal-layout-bo2">
      {/* Left Card: Gender Demographic */}
      <div className="dna-personal-card-bo2 dna-personal-card-gender-bo2">
        <div className="dna-section-header-bo2">
          <UsersRound size={17} className="dna-section-icon-bo2" />
          <h3>Gender Demographic</h3>
        </div>

        <div className="dna-gender-grid-bo2" role="radiogroup" aria-label="Gender Demographic">
          {GENDER_OPTIONS_BO2.map((opt) => {
            const isSelected = gender === opt.id
            return (
              <button
                key={opt.id}
                type="button"
                role="radio"
                aria-checked={isSelected}
                tabIndex={0}
                onClick={() => onSetGender(opt.id)}
                className={`dna-gender-card-bo2 ${isSelected ? 'is-selected' : ''}`}
              >
                <div className="dna-gender-indicator-bo2">
                  {isSelected ? (
                    <span className="dna-gender-check-badge-bo2">
                      <Check size={11} strokeWidth={3} />
                    </span>
                  ) : (
                    <span className="dna-gender-empty-circle-bo2" />
                  )}
                </div>

                <div className="dna-gender-image-box-bo2">
                  <img src={opt.image} alt={opt.label} loading="lazy" />
                </div>

                <span className="dna-gender-label-bo2">{opt.label}</span>
              </button>
            )
          })}
        </div>

        {/* Decorative soft blush wave at the bottom */}
        <div className="dna-gender-wave-bg-bo2" aria-hidden="true">
          <svg viewBox="0 0 400 28" preserveAspectRatio="none">
            <path
              d="M0,14 C90,26 180,6 270,16 C330,22 370,10 400,12 L400,28 L0,28 Z"
              fill="#fdf0f2"
              opacity="0.9"
            />
          </svg>
        </div>
      </div>

      {/* Right Card: Stylist Notes (optional) */}
      <div className="dna-personal-card-bo2 dna-personal-card-notes-bo2">
        <div className="dna-notes-header-row-bo2">
          <div className="dna-section-header-bo2" style={{ marginBottom: 0 }}>
            <SquarePen size={17} className="dna-section-icon-bo2" />
            <h3>
              Stylist Notes <span className="dna-notes-optional-bo2">(optional)</span>
            </h3>
          </div>
          <StylistNotesDecoBO2 />
        </div>

        <div className="dna-notes-body-bo2">
          <textarea
            value={notes}
            onChange={(e) => onSetNotes(e.target.value)}
            maxLength={500}
            placeholder="e.g. Prefers understated elegance, comfortable university fits, and balanced neutral palettes."
            className="dna-stylist-notes-textarea-bo2"
            aria-label="Stylist Notes (optional)"
          />

          <div className="dna-stylist-notes-footer-bo2">
            <span className="dna-stylist-notes-counter-bo2">
              {notes.length}/500 characters
            </span>
          </div>
        </div>
      </div>
    </div>
  )
}

// ── Main: StyleDna_bo2 ────────────────────────────────────────────────────────

interface StyleDnaProps {
  profile: UserProfileBO2 | null
  notify: (text: string) => void
  saveProfile: (payload: ProfileUpdatePayloadBO2) => Promise<boolean>
  savingProfile: boolean
  profileSaveError: string | null
}

const COLOR_HEX: Record<string, string> = Object.fromEntries(ALL_COLORS.map((c) => [c.name, c.hex]))

const EDITOR_SECTIONS = [
  { id: 'style', label: 'My Style', icon: Sparkles },
  { id: 'colors', label: 'Colors & Palette', icon: Palette },
  { id: 'patterns', label: 'Patterns & Prints', icon: Ruler },
  { id: 'lifestyle', label: 'Lifestyle', icon: Heart },
  { id: 'body', label: 'Body & Fit', icon: Shirt },
  { id: 'personal', label: 'Personal Details', icon: UserRound },
]

const DEFAULT_PROFILE: Required<ProfileUpdatePayloadBO2> = {
  name: 'Nour',
  gender: 'Women',
  style_dna: ['Minimal', 'Casual chic', 'Soft neutrals'],
  preferred_colors: ['Beige', 'White', 'Navy Blue', 'Black', 'Cream', 'Grey', 'Blue'],
  disliked_colors: ['Neon', 'Yellow', 'Orange', 'Magenta'],
  preferred_occasions: ['University', 'Work', 'Casual', 'Evening'],
  current_season: 'Fall',
  favorite_article_types: ['Shirts', 'Jeans', 'Trousers', 'Blazers', 'Casual Shoes', 'Handbags'],
  notes: 'Prefers understated elegance, comfortable university fits, and balanced neutral palettes.',
  lifestyle: 'University Student',
  body_shape: null,
  height_cm: null,
  preferred_fit: null,
  hair_color: null,
  pattern_preference: 'No preference',
  preferred_patterns: [],
}

function profileToEditorState(profile: UserProfileBO2 | null): Required<ProfileUpdatePayloadBO2> {
  if (!profile) return DEFAULT_PROFILE
  return {
    name: profile.name || DEFAULT_PROFILE.name,
    gender: profile.gender || DEFAULT_PROFILE.gender,
    style_dna: profile.style_dna?.length ? profile.style_dna : DEFAULT_PROFILE.style_dna,
    preferred_colors: profile.preferred_colors?.length ? profile.preferred_colors : DEFAULT_PROFILE.preferred_colors,
    disliked_colors: profile.disliked_colors?.length ? profile.disliked_colors : DEFAULT_PROFILE.disliked_colors,
    preferred_occasions: profile.preferred_occasions?.length ? profile.preferred_occasions : DEFAULT_PROFILE.preferred_occasions,
    current_season: profile.current_season || DEFAULT_PROFILE.current_season,
    favorite_article_types: profile.favorite_article_types?.length ? profile.favorite_article_types : DEFAULT_PROFILE.favorite_article_types,
    notes: profile.notes || DEFAULT_PROFILE.notes,
    lifestyle: profile.lifestyle || DEFAULT_PROFILE.lifestyle,
    body_shape: profile.body_shape ?? null,
    height_cm: profile.height_cm ?? null,
    preferred_fit: profile.preferred_fit ?? null,
    hair_color: profile.hair_color ?? null,
    pattern_preference: profile.pattern_preference || DEFAULT_PROFILE.pattern_preference,
    preferred_patterns: Array.isArray(profile.preferred_patterns) ? [...profile.preferred_patterns] : [],
  }
}

export function StyleDna_bo2({ profile, notify, saveProfile, savingProfile, profileSaveError }: StyleDnaProps) {
  const [showSummaryModal, setShowSummaryModal] = useState<boolean>(false)
  const [showEditorModal, setShowEditorModal] = useState<boolean>(false)
  const [activeSection, setActiveSection] = useState<string>('style')
  const [showResetConfirm, setShowResetConfirm] = useState<boolean>(false)
  const [draft, setDraft] = useState<Required<ProfileUpdatePayloadBO2>>(DEFAULT_PROFILE)

  const archetypes = profile?.style_dna || DEFAULT_PROFILE.style_dna
  const preferredColors = profile?.preferred_colors || DEFAULT_PROFILE.preferred_colors
  const dislikedColors = profile?.disliked_colors || DEFAULT_PROFILE.disliked_colors
  const season = profile?.current_season || DEFAULT_PROFILE.current_season

  const cardDetails = [
    {
      title: archetypes[0] || 'Minimal',
      subtitle: 'Clean lines, timeless wardrobe staples',
      image: photos.neutral,
    },
    {
      title: archetypes[1] || 'Soft neutrals',
      subtitle: preferredColors.slice(0, 3).join(' · '),
      image: photos.cozy,
    },
    {
      title: archetypes[2] || 'Casual chic',
      subtitle: `Curated for ${season}`,
      image: photos.discover,
    },
  ]

  const openEditor = useCallback(() => {
    setDraft(profileToEditorState(profile))
    setActiveSection('style')
    setShowResetConfirm(false)
    setShowEditorModal(true)
    setShowSummaryModal(false)
  }, [profile])

  const handleCancel = () => {
    setShowEditorModal(false)
    setShowResetConfirm(false)
  }

  const handleSave = async () => {
    const success = await saveProfile(draft)
    if (success) {
      setShowEditorModal(false)
      notify('Style DNA saved — recommendations refreshed ✓')
    }
  }

  const handleResetDefaults = async () => {
    if (!showResetConfirm) {
      setShowResetConfirm(true)
      return
    }
    setDraft({ ...DEFAULT_PROFILE })
    const success = await saveProfile(DEFAULT_PROFILE)
    if (success) {
      setShowEditorModal(false)
      setShowResetConfirm(false)
      notify('Style DNA reset to defaults')
    }
  }

  // Draft mutation helpers
  const toggleStyleDna = (id: string) => {
    setDraft((d) => ({
      ...d,
      style_dna: d.style_dna.includes(id) ? d.style_dna.filter((x) => x !== id) : [...d.style_dna, id],
    }))
  }

  const togglePreferredColor = (name: string) => {
    setDraft((d) => ({
      ...d,
      preferred_colors: d.preferred_colors.includes(name)
        ? d.preferred_colors.filter((x) => x !== name)
        : [...d.preferred_colors, name],
    }))
  }

  const toggleDislikedColor = (name: string) => {
    setDraft((d) => ({
      ...d,
      disliked_colors: d.disliked_colors.includes(name)
        ? d.disliked_colors.filter((x) => x !== name)
        : [...d.disliked_colors, name],
    }))
  }

  const toggleOccasion = (occ: string) => {
    setDraft((d) => ({
      ...d,
      preferred_occasions: d.preferred_occasions.includes(occ)
        ? d.preferred_occasions.filter((x) => x !== occ)
        : [...d.preferred_occasions, occ],
    }))
  }

  // Phase 6.2: Pattern mutation helpers
  const setPatternPreference = (mode: string) => {
    setDraft((d) => ({
      ...d,
      pattern_preference: mode,
    }))
  }

  const togglePattern = (patternId: string) => {
    setDraft((d) => {
      const list = d.preferred_patterns || []
      return {
        ...d,
        preferred_patterns: list.includes(patternId)
          ? list.filter((x) => x !== patternId)
          : [...list, patternId],
      }
    })
  }

  // Detect color conflicts in draft
  const conflictColors = draft.preferred_colors.filter((c) =>
    draft.disliked_colors.map((d) => d.toLowerCase()).includes(c.toLowerCase())
  )
  const hasConflict = conflictColors.length > 0
  const canSave = !hasConflict && !savingProfile

  return (
    <section className="dna">
      <div className="section-head">
        <div>
          <h2>Your Style DNA</h2>
          <p style={{ margin: '4px 0 0', fontSize: '0.78rem', color: 'var(--taupe)' }}>
            Personal style profile actively guiding the recommendation engine
          </p>
        </div>
        <div style={{ display: 'flex', gap: '8px', alignItems: 'center', flexWrap: 'wrap' }}>
          <button
            type="button"
            onClick={() => setShowSummaryModal(true)}
            style={{
              display: 'flex',
              alignItems: 'center',
              gap: '6px',
              border: '1px solid var(--border)',
              background: 'white',
              borderRadius: '999px',
              padding: '7px 14px',
              fontSize: '0.75rem',
              color: 'var(--burgundy)',
              fontWeight: 600,
              cursor: 'pointer',
            }}
          >
            <Sliders size={13} /> View Profile
          </button>
          <button
            type="button"
            onClick={openEditor}
            style={{
              display: 'flex',
              alignItems: 'center',
              gap: '6px',
              border: 'none',
              background: 'var(--burgundy)',
              borderRadius: '999px',
              padding: '7px 16px',
              fontSize: '0.75rem',
              color: 'white',
              fontWeight: 600,
              cursor: 'pointer',
              boxShadow: '0 4px 12px rgba(121,13,53,0.2)',
            }}
          >
            <Edit2 size={13} /> Edit My Style DNA
          </button>
        </div>
      </div>

      {/* Style DNA 3-Card Grid */}
      <div className="dna-grid">
        {cardDetails.map((card) => (
          <button
            type="button"
            key={card.title}
            onClick={() => notify(`${card.title} aesthetic is active in your recommendations`)}
          >
            <img src={card.image} alt={card.title} />
            <span>
              <strong>{card.title}</strong>
              <small>{card.subtitle}</small>
            </span>
          </button>
        ))}
      </div>

      {/* ── Summary Modal ─────────────────────────────────────────────────── */}
      {showSummaryModal && (
        <div
          className="modal-backdrop"
          role="presentation"
          onMouseDown={() => setShowSummaryModal(false)}
        >
          <section
            className="modal"
            role="dialog"
            aria-modal="true"
            aria-label="Style Profile Summary"
            onMouseDown={(e) => e.stopPropagation()}
            style={{ maxWidth: '520px' }}
          >
            <div className="modal-head">
              <div>
                <span className="eyebrow">Personalization Engine</span>
                <h2>{profile?.name || 'Nour'}'s Style Profile</h2>
              </div>
              <button
                type="button"
                className="icon-button"
                onClick={() => setShowSummaryModal(false)}
                aria-label="Close dialog"
              >
                <X size={16} />
              </button>
            </div>

            <div style={{ display: 'grid', gap: '16px', padding: '8px 0 16px' }}>
              {/* Style DNA Tags */}
              <div>
                <strong style={{ fontSize: '0.8rem', color: 'var(--burgundy)', display: 'block', marginBottom: '6px' }}>
                  Core Archetypes:
                </strong>
                <div style={{ display: 'flex', flexWrap: 'wrap', gap: '6px' }}>
                  {archetypes.map((a) => (
                    <span
                      key={a}
                      style={{
                        background: 'var(--blush)',
                        color: 'var(--burgundy)',
                        borderRadius: '999px',
                        padding: '4px 10px',
                        fontSize: '0.74rem',
                        fontWeight: 600,
                      }}
                    >
                      {a}
                    </span>
                  ))}
                </div>
              </div>

              {/* Preferred Colors */}
              <div>
                <strong style={{ fontSize: '0.8rem', color: 'var(--burgundy)', display: 'block', marginBottom: '6px' }}>
                  Preferred Palette:
                </strong>
                <div style={{ display: 'flex', flexWrap: 'wrap', gap: '8px' }}>
                  {preferredColors.map((color) => (
                    <div
                      key={color}
                      style={{
                        display: 'flex',
                        alignItems: 'center',
                        gap: '6px',
                        fontSize: '0.74rem',
                        background: '#faf6f3',
                        border: '1px solid var(--border)',
                        borderRadius: '8px',
                        padding: '3px 8px',
                      }}
                    >
                      <span
                        style={{
                          width: '11px',
                          height: '11px',
                          borderRadius: '50%',
                          background: COLOR_HEX[color] || '#AE9A85',
                          border: '1px solid rgba(0,0,0,0.15)',
                          flexShrink: 0,
                        }}
                      />
                      <span>{color}</span>
                    </div>
                  ))}
                </div>
              </div>

              {/* Disliked Colors */}
              <div>
                <strong style={{ fontSize: '0.8rem', color: '#8b1e1e', display: 'block', marginBottom: '6px' }}>
                  Filtered Dislikes (Never Recommended):
                </strong>
                <div style={{ display: 'flex', flexWrap: 'wrap', gap: '6px' }}>
                  {dislikedColors.map((color) => (
                    <span
                      key={color}
                      style={{
                        background: '#fff2f2',
                        border: '1px solid #f5c2c2',
                        color: '#8b1e1e',
                        borderRadius: '8px',
                        padding: '3px 8px',
                        fontSize: '0.72rem',
                      }}
                    >
                      ✕ {color}
                    </span>
                  ))}
                </div>
              </div>

              {/* Lifestyle + Season + Gender */}
              <div style={{ display: 'grid', gridTemplateColumns: '1fr 1fr 1fr', gap: '8px' }}>
                <div style={{ background: '#faf6f3', padding: '10px', borderRadius: '10px' }}>
                  <small style={{ color: 'var(--taupe)', display: 'block', fontSize: '0.65rem' }}>Season</small>
                  <strong style={{ fontSize: '0.82rem' }}>{season}</strong>
                </div>
                <div style={{ background: '#faf6f3', padding: '10px', borderRadius: '10px' }}>
                  <small style={{ color: 'var(--taupe)', display: 'block', fontSize: '0.65rem' }}>Gender</small>
                  <strong style={{ fontSize: '0.82rem' }}>{profile?.gender || 'Women'}</strong>
                </div>
                <div style={{ background: '#faf6f3', padding: '10px', borderRadius: '10px' }}>
                  <small style={{ color: 'var(--taupe)', display: 'block', fontSize: '0.65rem' }}>Lifestyle</small>
                  <strong style={{ fontSize: '0.82rem' }}>{profile?.lifestyle || 'University Student'}</strong>
                </div>
              </div>

              {/* Pattern Preference (Phase 6.2 / 6.2.1) */}
              <div>
                <strong style={{ fontSize: '0.8rem', color: 'var(--burgundy)', display: 'block', marginBottom: '6px' }}>
                  Patterns & Prints:
                </strong>
                <div
                  style={{
                    background: '#faf6f3',
                    border: '1px solid var(--border)',
                    borderRadius: '10px',
                    padding: '10px 12px',
                    fontSize: '0.74rem',
                    display: 'grid',
                    gap: '6px',
                  }}
                >
                  <div style={{ display: 'flex', alignItems: 'center', justifyContent: 'space-between', flexWrap: 'wrap', gap: '6px' }}>
                    <span style={{ fontWeight: 600, color: 'var(--wine)' }}>
                      {profile?.pattern_preference || 'No preference'}
                    </span>
                    {profile?.pattern_preference === 'I prefer no patterns' && (
                      <span style={{ fontSize: '0.68rem', color: 'var(--taupe)' }}>
                        Clean solids prioritized
                      </span>
                    )}
                  </div>
                  {profile?.pattern_preference === 'I like patterns' && profile?.preferred_patterns && profile.preferred_patterns.length > 0 ? (
                    <div style={{ display: 'flex', alignItems: 'center', gap: '6px', flexWrap: 'wrap', paddingTop: '6px', borderTop: '1px dashed var(--border)' }}>
                      <span style={{ fontSize: '0.7rem', color: 'var(--taupe)', fontWeight: 600 }}>
                        Favorite Pattern Types:
                      </span>
                      <div style={{ display: 'flex', flexWrap: 'wrap', gap: '4px' }}>
                        {profile.preferred_patterns.map((p) => (
                          <span
                            key={p}
                            style={{
                              background: 'var(--blush)',
                              color: 'var(--burgundy)',
                              borderRadius: '999px',
                              padding: '2px 8px',
                              fontSize: '0.68rem',
                              fontWeight: 600,
                            }}
                          >
                            {p}
                          </span>
                        ))}
                      </div>
                    </div>
                  ) : null}
                </div>
              </div>

              {/* Status */}
              <div
                style={{
                  background: '#f2f7f4',
                  border: '1px solid #c2e0cf',
                  borderRadius: '10px',
                  padding: '10px 12px',
                  fontSize: '0.72rem',
                  color: '#1a5c32',
                  display: 'flex',
                  gap: '8px',
                }}
              >
                <Check size={15} style={{ flexShrink: 0, marginTop: '1px' }} />
                <span>
                  Preferences are synced with the recommendation engine. Disliked colors are penalized in scoring.
                  Lifestyle maps to occasion relevance.
                </span>
              </div>
            </div>

            <div style={{ display: 'grid', gridTemplateColumns: '1fr 1fr', gap: '9px' }}>
              <button
                type="button"
                className="btn btn-outline full"
                onClick={() => { setShowSummaryModal(false); openEditor() }}
              >
                <Edit2 size={14} /> Edit Profile
              </button>
              <button
                type="button"
                className="btn btn-primary full"
                onClick={() => { setShowSummaryModal(false); notify('Profile confirmed active') }}
              >
                Done
              </button>
            </div>
          </section>
        </div>
      )}

      {/* ── Editor Modal ──────────────────────────────────────────────────── */}
      {showEditorModal && (
        <div
          className="modal-backdrop"
          role="presentation"
          onMouseDown={(e) => {
            // Don't close on backdrop click when there are unsaved changes
            // to prevent accidental data loss
            e.stopPropagation()
          }}
        >
          <section
            role="dialog"
            aria-modal="true"
            aria-label="Edit Style DNA"
            onMouseDown={(e) => e.stopPropagation()}
            style={{
              width: 'min(96vw, 1040px)',
              maxHeight: 'calc(100vh - 40px)',
              overflow: 'hidden',
              display: 'flex',
              flexDirection: 'column',
              border: `1px solid ${S.border}`,
              borderRadius: '24px',
              background: S.ivory,
              padding: 0,
              boxShadow: '0 30px 80px rgba(65,26,43,.22)',
            }}
          >
            {/* Header */}
            <div
              style={{
                display: 'flex',
                alignItems: 'center',
                justifyContent: 'space-between',
                padding: '20px 24px 16px',
                borderBottom: `1px solid ${S.border}`,
                flexShrink: 0,
              }}
            >
              <div>
                <span
                  style={{
                    display: 'block',
                    marginBottom: '4px',
                    color: S.burgundy,
                    fontSize: '0.68rem',
                    fontWeight: 600,
                    letterSpacing: '0.18em',
                    textTransform: 'uppercase',
                  }}
                >
                  Style Personalization
                </span>
                <h2
                  style={{
                    margin: 0,
                    fontFamily: 'Cormorant Garamond, serif',
                    fontSize: '1.75rem',
                    display: 'flex',
                    alignItems: 'center',
                    gap: '10px',
                    color: S.wine,
                  }}
                >
                  <Dna size={22} color={S.burgundy} style={{ flexShrink: 0 }} />
                  <span>Edit My Style DNA</span>
                </h2>
              </div>
              <button
                type="button"
                className="dna-close-btn-bo2"
                onClick={handleCancel}
                aria-label="Cancel editing"
              >
                <X size={16} />
              </button>
            </div>

            {/* Section Navigation */}
            <div style={{ padding: '0 24px', flexShrink: 0 }}>
              <SectionNav
                sections={EDITOR_SECTIONS}
                active={activeSection}
                onSelect={setActiveSection}
              />
            </div>

            {/* Section Content */}
            <div
              style={{
                flex: 1,
                overflowY: 'auto',
                padding: '0 24px 24px',
              }}
            >
              {activeSection === 'style' && (
                <MyStyleSection selected={draft.style_dna} onToggle={toggleStyleDna} />
              )}
              {activeSection === 'colors' && (
                <ColorsSection
                  preferredColors={draft.preferred_colors}
                  dislikedColors={draft.disliked_colors}
                  season={draft.current_season}
                  occasions={draft.preferred_occasions}
                  onTogglePreferred={togglePreferredColor}
                  onToggleDisliked={toggleDislikedColor}
                  onSetSeason={(s) => setDraft((d) => ({ ...d, current_season: s }))}
                  onToggleOccasion={toggleOccasion}
                  conflictColors={conflictColors}
                />
              )}
              {activeSection === 'patterns' && (
                <PatternsSection
                  preference={draft.pattern_preference || 'No preference'}
                  preferredPatterns={draft.preferred_patterns || []}
                  onSelectPreference={setPatternPreference}
                  onTogglePattern={togglePattern}
                />
              )}
              {activeSection === 'lifestyle' && (
                <LifestyleSection
                  lifestyle={draft.lifestyle || 'Other'}
                  onSelect={(l) => setDraft((d) => ({ ...d, lifestyle: l }))}
                />
              )}
              {activeSection === 'body' && (
                <BodyFitSection
                  bodyShape={draft.body_shape ?? null}
                  heightCm={draft.height_cm ?? null}
                  preferredFit={draft.preferred_fit ?? null}
                  onSetBodyShape={(s) => setDraft((d) => ({ ...d, body_shape: s }))}
                  onSetHeight={(h) => setDraft((d) => ({ ...d, height_cm: h }))}
                  onSetFit={(f) => setDraft((d) => ({ ...d, preferred_fit: f }))}
                />
              )}
              {activeSection === 'personal' && (
                <PersonalSection
                  hairColor={draft.hair_color ?? null}
                  gender={draft.gender}
                  notes={draft.notes}
                  onSetHairColor={(h) => setDraft((d) => ({ ...d, hair_color: h }))}
                  onSetGender={(g) => setDraft((d) => ({ ...d, gender: g }))}
                  onSetNotes={(n) => setDraft((d) => ({ ...d, notes: n }))}
                />
              )}
            </div>

            {/* Section Progress Indicators */}
            <div
              style={{
                display: 'flex',
                gap: '6px',
                justifyContent: 'center',
                padding: '8px 24px 0',
                flexShrink: 0,
              }}
            >
              {EDITOR_SECTIONS.map((s) => (
                <button
                  key={s.id}
                  type="button"
                  onClick={() => setActiveSection(s.id)}
                  style={{
                    width: activeSection === s.id ? '24px' : '8px',
                    height: '8px',
                    borderRadius: '4px',
                    border: 'none',
                    background: activeSection === s.id ? S.burgundy : S.border,
                    transition: 'all 0.2s ease',
                    cursor: 'pointer',
                    padding: 0,
                  }}
                  aria-label={`Go to ${s.label}`}
                />
              ))}
            </div>

            {/* Footer Actions */}
            <div
              style={{
                display: 'flex',
                alignItems: 'center',
                justifyContent: 'space-between',
                gap: '10px',
                padding: '16px 24px 20px',
                borderTop: `1px solid ${S.border}`,
                flexShrink: 0,
                flexWrap: 'wrap',
              }}
            >
              <button
                type="button"
                onClick={handleResetDefaults}
                style={{
                  display: 'flex',
                  alignItems: 'center',
                  gap: '6px',
                  border: 'none',
                  background: 'transparent',
                  color: showResetConfirm ? '#cc2222' : S.taupe,
                  fontSize: '0.75rem',
                  fontWeight: 500,
                  cursor: 'pointer',
                  padding: '8px 4px',
                }}
              >
                <RotateCcw size={13} />
                {showResetConfirm ? 'Confirm Reset?' : 'Reset to Defaults'}
              </button>

              <div style={{ display: 'flex', gap: '8px', alignItems: 'center', flexWrap: 'wrap' }}>
                {profileSaveError && (
                  <span style={{ fontSize: '0.72rem', color: '#cc2222' }}>
                    {profileSaveError}
                  </span>
                )}
                {hasConflict && (
                  <span style={{ fontSize: '0.72rem', color: '#cc2222' }}>
                    Color conflict — resolve before saving
                  </span>
                )}

                {/* Section navigation Back */}
                <button
                  type="button"
                  className="btn btn-soft"
                  style={{ minHeight: '40px', padding: '8px 14px', fontSize: '0.78rem' }}
                  onClick={() => {
                    const idx = EDITOR_SECTIONS.findIndex((s) => s.id === activeSection)
                    if (idx > 0) setActiveSection(EDITOR_SECTIONS[idx - 1].id)
                  }}
                  disabled={EDITOR_SECTIONS[0].id === activeSection}
                >
                  Back
                </button>

                {/* Section navigation Next */}
                {activeSection !== EDITOR_SECTIONS[EDITOR_SECTIONS.length - 1].id && (
                  <button
                    type="button"
                    className="btn btn-soft"
                    style={{ minHeight: '40px', padding: '8px 16px', fontSize: '0.78rem', display: 'flex', alignItems: 'center', gap: '6px' }}
                    onClick={() => {
                      const idx = EDITOR_SECTIONS.findIndex((s) => s.id === activeSection)
                      if (idx < EDITOR_SECTIONS.length - 1) setActiveSection(EDITOR_SECTIONS[idx + 1].id)
                    }}
                  >
                    Next <ChevronRight size={14} />
                  </button>
                )}

                {/* Save Style DNA - available on all sections */}
                <button
                  type="button"
                  className="btn btn-primary"
                  disabled={!canSave}
                  onClick={handleSave}
                  style={{
                    minHeight: '40px',
                    padding: '8px 20px',
                    fontSize: '0.78rem',
                    display: 'flex',
                    alignItems: 'center',
                    gap: '6px',
                    opacity: !canSave ? 0.6 : 1,
                  }}
                >
                  {savingProfile ? (
                    <>Saving…</>
                  ) : (
                    <><Save size={14} /> Save Style DNA</>
                  )}
                </button>
              </div>
            </div>
          </section>
        </div>
      )}
    </section>
  )
}
