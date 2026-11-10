/**
 * BO2 Personalized AI Stylist — TypeScript Type Definitions.
 * Phase 4: Extended with Style DNA editor fields.
 */

export interface GarmentItemBO2 {
  category: string
  article_type?: string
  name: string
  color?: string
  season?: string
  pattern?: string
  /** Cloudinary HTTPS URL returned by the backend — use directly, never construct client-side */
  image_url?: string
}

export interface OutfitScoreDetailsBO2 {
  visual_harmony?: number
  color_harmony?: number
  occasion_suitability?: number
  profile_alignment?: number
  season_suitability?: number
  final_score?: number
}

export type CatalogModeBO2 = 'production' | 'pilot_v2' | 'pilot_v3' | 'hybrid'

export type StylistTabBO2 = 'Casual' | 'Work' | 'University' | 'Evening' | 'AI Stylist Picks'

export interface OutfitItemBO2 {
  rank: number
  outfit_id: string
  title: string
  occasion: string
  style_match_percent: number
  scores?: OutfitScoreDetailsBO2
  garments: GarmentItemBO2[]
  explanation?: string
  style_chips: string[]
}

export interface RecommendationDataBO2 {
  occasion?: string
  catalog_mode?: CatalogModeBO2
  top_3_outfits?: OutfitItemBO2[]
  garments?: Array<{
    garment_id?: number | string
    name?: string
    category?: string
    article_type?: string
    color?: string
    season?: string
    usage?: string
    pattern?: string
    image_url?: string
  }>
}

export interface ChatResponseBO2 {
  response: string
  session_id: string
  catalog_mode?: CatalogModeBO2
  tools_called: string[]
  recommendations?: RecommendationDataBO2 | null
  turn_count: number
}

export interface ChatMessageBO2 {
  id: string
  from: 'user' | 'stylist'
  text: string
  timestamp: number
  tools_called?: string[]
  recommendations?: RecommendationDataBO2 | null
  isError?: boolean
}

export interface UserProfileBO2 {
  user_id: string
  name: string
  gender: string
  style_dna: string[]
  preferred_colors: string[]
  disliked_colors: string[]
  preferred_occasions: string[]
  current_season: string
  favorite_article_types: string[]
  notes?: string
  // Phase 4 fields
  lifestyle?: string
  body_shape?: string | null
  height_cm?: number | null
  preferred_fit?: string | null
  hair_color?: string | null
  // Phase 6.2 fields: Patterns & Prints
  pattern_preference?: string
  preferred_patterns?: string[]
}

/** Partial profile update payload for PUT /api/bo2/profile */
export interface ProfileUpdatePayloadBO2 {
  name?: string
  gender?: string
  style_dna?: string[]
  preferred_colors?: string[]
  disliked_colors?: string[]
  preferred_occasions?: string[]
  current_season?: string
  favorite_article_types?: string[]
  notes?: string
  lifestyle?: string
  body_shape?: string | null
  height_cm?: number | null
  preferred_fit?: string | null
  hair_color?: string | null
  // Phase 6.2 fields: Patterns & Prints
  pattern_preference?: string
  preferred_patterns?: string[]
}

export interface StylistHealthBO2 {
  status: string
  service: string
  agent_ready: boolean
  model: string
  catalog_modes?: string[]
  collections?: Record<string, any>
}

