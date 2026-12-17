/**
 * DressMe BO2 — Favorites TypeScript Type Definitions.
 * Phase 8: My Saved Looks (2D Outfit Favorites).
 */

import type { GarmentItemBO2, OutfitItemBO2, OutfitScoreDetailsBO2 } from './stylist_types_bo2'

export interface FavoriteGarmentBO2 extends GarmentItemBO2 {}

export interface FavoriteOutfitBO2 {
  id: string
  outfit_id: string
  title: string
  occasion: string
  style_match_percent: number
  garments: FavoriteGarmentBO2[]
  scores?: OutfitScoreDetailsBO2
  explanation?: string
  style_chips?: string[]
  created_at: string
}

export interface FavoriteCreatePayloadBO2 {
  outfit_id: string
  title: string
  occasion: string
  style_match_percent: number
  garments: FavoriteGarmentBO2[]
  scores?: OutfitScoreDetailsBO2
  explanation?: string
  style_chips?: string[]
}

export interface FavoriteListResponseBO2 {
  count: number
  favorites: FavoriteOutfitBO2[]
}

export interface FavoriteDeleteResponseBO2 {
  success: boolean
  deleted_id: string
}

